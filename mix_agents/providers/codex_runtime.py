"""Codex subscription runtime adapter (GPT seats on the board: codex_chair / codex_manager / codex_senior).

Drives OpenAI Codex through the `openai-codex` Python SDK (pinned 0.160.1), which bundles its own codex-cli
binary and reuses the owner's ChatGPT login (`~/.codex/auth.json`, auth_mode chatgpt). This is a *subscription*
resource, not a metered API (ARCHITECTURE §2, resource class 1):

- paid OpenAI API fallback is refused unless MIX_ALLOW_OPENAI_API_FALLBACK is true: OPENAI_API_KEY / CODEX_API_KEY are
  stripped from the subprocess environment (and from our own process) so the CLI cannot silently bill a key
- usage limits are read from the service, never estimated: `account/rateLimits/read` returns per-window
  `used_percent`, `window_duration_mins`, `resets_at` (verified 2026-10-07: one weekly window on the owner's plan,
  plan_type `prolite`); a failed turn with codex_error_info usageLimitExceeded / rateLimitExceeded becomes
  RuntimeLimited carrying that reset timestamp
- owner's decision 2026-10-07: Codex may use at most 80% of its window. The adapter enforces that cap locally
  (RuntimeLimited with limit_type "weekly_cap") because the only window on this plan is weekly, with no 5-hour buffer
- Codex reports no cost estimate: tokens are recorded, nominal_cost_usd stays None, nothing reaches the API budget guard

Reasoning seats run read-only in an empty cwd with approvals denied (no prompts, no edits, no commands).
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mix_agents.providers.claude_runtime import RuntimeError_, RuntimeLimited, RuntimeResult

ROLE_MODELS: dict[str, tuple[str, str]] = {
    "codex_chair": ("gpt-6-astra", "xhigh"),
    "codex_manager": ("gpt-6.1-sol", "high"),
    "codex_senior": ("gpt-6.1-sol", "medium"),
}
_SECRET_VARS = ("OPENAI_API_KEY", "CODEX_API_KEY")
WARN_PERCENT = 70.0
WEEKLY_MINUTES = 10080


def _code(info: Any) -> str:
    """codex_error_info is a pydantic RootModel wrapping an enum, a string or a typed object; reduce it to a lowercase code."""
    if info is None:
        return ""
    root = getattr(info, "root", info)
    root = getattr(root, "value", root)
    if hasattr(root, "type"):
        root = getattr(root, "type")
    return str(root).lower()


def _window(w: Any, kind_hint: str | None = None) -> dict | None:
    if w is None:
        return None
    minutes = getattr(w, "window_duration_mins", None)
    if minutes is None and isinstance(w, dict):
        minutes = w.get("window_duration_mins")
    get = (lambda k: w.get(k)) if isinstance(w, dict) else (lambda k: getattr(w, k, None))
    kind = "weekly" if (minutes or 0) >= WEEKLY_MINUTES else "five_hour"
    return {"kind": kind_hint or kind, "used_percent": float(get("used_percent") or 0.0), "window_minutes": minutes,
            "resets_at": get("resets_at")}


class CodexRuntime:
    provider = "codex"

    def __init__(self, role: str, *, model: str | None = None, effort: str | None = None, cwd: Path | None = None,
                 client_factory: Callable[[], Any] | None = None, allow_api_fallback: bool = False,
                 window_cap_percent: float = 80.0, max_turns: int = 6):
        if role not in ROLE_MODELS and model is None:
            raise ValueError(f"unknown role {role!r} and no model given")
        default_model, default_effort = ROLE_MODELS.get(role, (None, None))
        self.role = role
        self.model = model or default_model
        self.effort = effort or default_effort
        self.cwd = Path(cwd) if cwd else None
        self.allow_api_fallback = allow_api_fallback
        self.window_cap_percent = float(window_cap_percent)
        self.max_turns = max_turns
        self.name = f"codex:{self.model}"
        self.rate_limit: dict | None = None          # last snapshot, Claude-shaped {status, resets_at, rate_limit_type, utilization}
        self._limits: dict | None = None             # last raw snapshot (window_status)
        self._client_factory = client_factory or self._sdk_client
        self._client: Any = None

    # ---- environment / client ------------------------------------------------------------------------
    def _env(self) -> dict[str, str]:
        env = dict(os.environ)
        if not self.allow_api_fallback:
            for k in _SECRET_VARS:
                env.pop(k, None)
                os.environ.pop(k, None)   # belt and braces for our own process (same rule as the Claude adapter)
        return env

    def _sdk_client(self) -> Any:
        from openai_codex import Codex, CodexConfig
        return Codex(CodexConfig(cwd=str(self.cwd) if self.cwd else None, env=self._env()))

    def _get_client(self) -> Any:
        if self._client is None:
            self._env()   # strip secrets even when a factory is injected
            self._client = self._client_factory()
        return self._client

    def _reset_client(self) -> None:
        try:
            close = getattr(self._client, "close", None)
            if close:
                close()
        except Exception:  # noqa: BLE001
            pass
        self._client = None

    def _work_dir(self) -> Path:
        if self.cwd:
            self.cwd.mkdir(parents=True, exist_ok=True)
            return self.cwd
        from mix_agents import settings
        base = settings.STATE_DIR / "runtime_cwd"
        base.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix="codex-", dir=base))

    # ---- rate limits ----------------------------------------------------------------------------------------
    def _read_limits(self) -> dict:
        """account/rateLimits/read -> plain dict. Free: no model turn. Raises on transport/auth errors."""
        from openai_codex.generated.v2_all import GetAccountRateLimitsResponse
        client = self._get_client()
        resp = client._client.request("account/rateLimits/read", {}, response_model=GetAccountRateLimitsResponse)
        rl = resp.rate_limits
        windows = [w for w in (_window(getattr(rl, "primary", None)), _window(getattr(rl, "secondary", None))) if w]
        credits = getattr(resp, "rate_limit_reset_credits", None)
        plan = getattr(rl, "plan_type", None)
        reached = getattr(rl, "rate_limit_reached_type", None)
        return {"plan_type": getattr(plan, "value", plan), "windows": windows,
                "rate_limit_reached_type": getattr(reached, "value", reached),
                "spend_control_reached": bool(getattr(rl, "spend_control_reached", False) or False),
                "banked_resets": int(getattr(credits, "available_count", 0) or 0)}

    def _refresh_limits(self) -> dict | None:
        try:
            self._limits = self._read_limits()
        except Exception:  # noqa: BLE001 - limits are advisory; the turn's own error path is authoritative
            return self._limits
        self.rate_limit = self._claude_shaped(self._limits)
        return self._limits

    def _capped(self, limits: dict | None) -> dict | None:
        for w in (limits or {}).get("windows") or []:
            if w["used_percent"] >= self.window_cap_percent:
                return w
        return None

    def _claude_shaped(self, limits: dict | None) -> dict | None:
        if not limits:
            return None
        windows = limits.get("windows") or []
        worst = max(windows, key=lambda w: w["used_percent"], default=None)
        capped = self._capped(limits)
        status = "rejected" if (capped or limits.get("rate_limit_reached_type")) else \
            "allowed_warning" if worst and worst["used_percent"] >= WARN_PERCENT else "allowed"
        ref = capped or worst
        return {"status": status, "resets_at": ref["resets_at"] if ref else None,
                "rate_limit_type": (f"{ref['kind']}_cap" if capped else ref["kind"]) if ref else None,
                "utilization": (worst["used_percent"] / 100.0) if worst else None}

    def _raise_capped(self, w: dict) -> None:
        raise RuntimeLimited(self.name, w["resets_at"], f"{w['kind']}_cap",
                             f"local cap {self.window_cap_percent:g}% reached ({w['used_percent']:g}% of the {w['kind']} window used)")

    def _raise_service_limited(self, detail: str) -> None:
        limits = self._refresh_limits() or {}
        windows = limits.get("windows") or []
        hit = next((w for w in windows if w["used_percent"] >= 100), None)
        if hit is None:
            dated = [w for w in windows if w.get("resets_at")]
            hit = min(dated, key=lambda w: w["resets_at"]) if dated else None
        raise RuntimeLimited(self.name, hit["resets_at"] if hit else None, hit["kind"] if hit else None, detail)

    # ---- public ----------------------------------------------------------------------------------------------
    def window_status(self) -> dict | None:
        limits = self._refresh_limits()
        if not limits:
            return None
        return {**limits, "cap_percent": self.window_cap_percent, "capped": self._capped(limits) is not None}

    async def probe_limits(self) -> dict | None:
        """Free probe: the service's own window data, with the local cap applied. Raises RuntimeLimited when capped/reached."""
        loop = asyncio.get_running_loop()
        limits = await loop.run_in_executor(None, self._refresh_limits)
        if limits is None:
            raise RuntimeError_(f"{self.name}: could not read rate limits")
        capped = self._capped(limits)
        if capped:
            self._raise_capped(capped)
        if limits.get("rate_limit_reached_type"):
            self._raise_service_limited(f"service reports {limits['rate_limit_reached_type']}")
        return self.rate_limit

    def _turn(self, prompt: str, system_prompt: str | None, allowed_tools: list[str] | None) -> tuple[Any, str]:
        from openai_codex import ApprovalMode, Sandbox
        client = self._get_client()
        thread = client.thread_start(model=self.model, cwd=str(self._work_dir()),
                                     sandbox=Sandbox.workspace_write if allowed_tools else Sandbox.read_only,
                                     approval_mode=ApprovalMode.deny_all, ephemeral=True,
                                     developer_instructions=system_prompt)
        return thread.run(prompt, effort=self.effort), getattr(thread, "id", None)

    builder: bool = False      # set by the runtime registry for roles that implement tasks (capabilities.yaml builder: true)

    def for_sandbox(self, cwd: Path) -> "CodexRuntime":
        """A runtime of the same role/model/effort working inside a task sandbox (workspace_write when allowed_tools is non-empty)."""
        rt = CodexRuntime(self.role, model=self.model, effort=self.effort, cwd=Path(cwd), client_factory=self._client_factory,
                          allow_api_fallback=self.allow_api_fallback, window_cap_percent=self.window_cap_percent, max_turns=self.max_turns)
        rt.builder = self.builder
        rt.rate_limit = self.rate_limit
        return rt

    async def run_async(self, prompt: str, *, system_prompt: str | None = None,
                        allowed_tools: list[str] | None = None, add_dirs: list[Path] | None = None) -> RuntimeResult:
        loop = asyncio.get_running_loop()
        if self._limits is None or self._capped(self._limits):
            # first call, or a stale snapshot says capped: one free read before spending a turn
            await loop.run_in_executor(None, self._refresh_limits)
        capped = self._capped(self._limits)
        if capped:
            self._raise_capped(capped)
        t0 = time.monotonic()
        try:
            result, thread_id = await loop.run_in_executor(None, lambda: self._turn(prompt, system_prompt, allowed_tools))
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ != "TransportClosedError":
                raise RuntimeError_(f"{self.name}: {e}") from e
            self._reset_client()
            result, thread_id = await loop.run_in_executor(None, lambda: self._turn(prompt, system_prompt, allowed_tools))
        status = str(getattr(getattr(result, "status", None), "value", getattr(result, "status", "")))
        if status != "completed":
            err = getattr(result, "error", None)
            code = _code(getattr(err, "codex_error_info", None))
            message = getattr(err, "message", None) or status
            if code in ("usagelimitexceeded", "ratelimitexceeded"):
                await loop.run_in_executor(None, lambda: self._raise_service_limited(f"{code}: {message}"))
            if code == "serveroverloaded":
                raise RuntimeError_(f"{self.name}: server overloaded ({message})")
            if code == "unauthorized":
                raise RuntimeError_(f"{self.name}: unauthorized; run `codex login` ({message})")
            raise RuntimeError_(f"{self.name}: turn {status}" + (f" [{code}]" if code else "") + f": {message}")
        await loop.run_in_executor(None, self._refresh_limits)
        usage = getattr(result, "usage", None)
        total = getattr(usage, "total", None)
        g = lambda k: int(getattr(total, k, 0) or 0)  # noqa: E731
        return RuntimeResult(role=self.role, model=self.model, text=getattr(result, "final_response", None) or "",
                             session_id=thread_id, num_turns=1, duration_s=time.monotonic() - t0,
                             input_tokens=g("input_tokens"), cached_tokens=g("cached_input_tokens"),
                             output_tokens=g("output_tokens") + g("reasoning_output_tokens"),
                             nominal_cost_usd=None, rate_limit=self.rate_limit,
                             raw_result={"status": status, "items": len(getattr(result, "items", None) or []), "error": None})

    def run(self, prompt: str, **kw) -> RuntimeResult:
        return asyncio.run(self.run_async(prompt, **kw))
