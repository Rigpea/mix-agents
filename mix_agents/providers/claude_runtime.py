"""Claude Code subscription runtime adapter (Technical CEO / Manager / Senior).

Invokes Claude Code through the Claude Agent SDK, which drives the locally
installed `claude` CLI and therefore uses the owner's Claude Code login. This
is a *subscription* resource, not a metered API:

- paid Anthropic API fallback is refused unless MIX_ALLOW_ANTHROPIC_API_FALLBACK
  is true; a stray ANTHROPIC_API_KEY in the environment is removed from the
  subprocess so the CLI cannot silently bill it
- usage limits arrive as structured RateLimitEvent messages with the
  service-supplied `resets_at`; we surface it verbatim and never estimate
- cost fields from the SDK are recorded as cost_source="subscription" and
  are NOT charged against the API budget guard
"""
from __future__ import annotations

import asyncio
import os
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROLE_MODELS = {
    "technical_ceo": "claude-fable-5-1",
    "technical_manager": "claude-opus-5-5",
    "senior_engineer": "claude-sonnet-5-5",
}

# query_fn(prompt, options) -> async iterator of SDK messages (injectable for tests)
QueryFn = Callable[[str, Any], AsyncIterator[Any]]


class RuntimeLimited(RuntimeError):
    """The subscription runtime refused work because of a usage limit."""

    def __init__(self, runtime: str, resets_at: float | None, limit_type: str | None, detail: str):
        super().__init__(f"{runtime} usage-limited ({limit_type or 'unknown type'}); resets_at={resets_at}")
        self.runtime, self.resets_at, self.limit_type, self.detail = runtime, resets_at, limit_type, detail


class RuntimeError_(RuntimeError):
    """Non-limit failure from the runtime (auth, CLI missing, tool error)."""


@dataclass
class RuntimeResult:
    role: str
    model: str
    text: str
    session_id: str | None
    num_turns: int
    duration_s: float
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    nominal_cost_usd: float | None = None   # what the API *would* have cost; informational only
    rate_limit: dict | None = None          # last RateLimitInfo seen (allowed/allowed_warning), if any
    structured_output: Any = None
    is_error: bool = False
    raw_result: dict = field(default_factory=dict)


def _rate_limit_from_event(ev: Any) -> dict | None:
    info = getattr(ev, "rate_limit_info", None)
    if info is None:
        return None
    return {
        "status": getattr(info, "status", None),
        "resets_at": getattr(info, "resets_at", None),
        "rate_limit_type": getattr(info, "rate_limit_type", None),
        "utilization": getattr(info, "utilization", None),
    }


class ClaudeRuntime:
    def __init__(self, role: str, *, model: str | None = None, cwd: Path | None = None,
                 query_fn: QueryFn | None = None, allow_api_fallback: bool = False,
                 permission_mode: str = "dontAsk", max_turns: int = 40, effort: str | None = None):
        if role not in ROLE_MODELS and model is None:
            raise ValueError(f"unknown role {role!r} and no model given")
        self.role = role
        self.model = model or ROLE_MODELS[role]
        self.cwd = Path(cwd) if cwd else None
        self.permission_mode = permission_mode
        self.max_turns = max_turns
        self.effort = effort
        self.allow_api_fallback = allow_api_fallback
        self._query = query_fn or self._sdk_query
        self.name = f"claude_code:{self.model}"

    # ---- SDK plumbing ---------------------------------------------------------
    def _options(self, system_prompt: str | None, allowed_tools: list[str] | None, add_dirs: list[Path] | None):
        from claude_agent_sdk import ClaudeAgentOptions
        env: dict[str, str] = {}
        if not self.allow_api_fallback and os.environ.get("ANTHROPIC_API_KEY"):
            # Do not let the CLI bill a metered key; subscription login only.
            env["ANTHROPIC_API_KEY"] = ""
        kw: dict[str, Any] = dict(model=self.model, permission_mode=self.permission_mode, max_turns=self.max_turns, env=env)
        if system_prompt:
            kw["system_prompt"] = system_prompt
        if allowed_tools is not None:
            kw["allowed_tools"] = allowed_tools
            if allowed_tools == []:
                kw["tools"] = []          # reasoning only: remove every built-in tool, not just the permission grant
                kw["disallowed_tools"] = ["Read", "Edit", "Write", "Bash", "Glob", "Grep", "WebFetch", "WebSearch", "Agent", "NotebookEdit"]
        if self.cwd:
            kw["cwd"] = str(self.cwd)
        if add_dirs:
            kw["add_dirs"] = [str(p) for p in add_dirs]
        if self.effort:
            kw["effort"] = self.effort
        return ClaudeAgentOptions(**kw)

    async def _sdk_query(self, prompt: str, options: Any) -> AsyncIterator[Any]:
        from claude_agent_sdk import query
        async for m in query(prompt=prompt, options=options):
            yield m

    # ---- public --------------------------------------------------------------------
    async def run_async(self, prompt: str, *, system_prompt: str | None = None,
                        allowed_tools: list[str] | None = None, add_dirs: list[Path] | None = None) -> RuntimeResult:
        if not self.allow_api_fallback and os.environ.get("ANTHROPIC_API_KEY"):
            os.environ.pop("ANTHROPIC_API_KEY", None)  # belt and braces for our own process
        options = self._options(system_prompt, allowed_tools, add_dirs)
        t0 = time.monotonic()
        texts: list[str] = []
        last_rl: dict | None = None
        result: Any = None
        async for msg in self._query(prompt, options):
            kind = type(msg).__name__
            if kind == "RateLimitEvent":
                rl = _rate_limit_from_event(msg)
                if rl and rl["status"] == "rejected":
                    raise RuntimeLimited(self.name, rl["resets_at"], rl["rate_limit_type"], str(rl))
                last_rl = rl
            elif kind == "AssistantMessage":
                err = getattr(msg, "error", None)
                if err == "rate_limit":
                    raise RuntimeLimited(self.name, None, None, "assistant error=rate_limit without reset timestamp")
                if err in ("authentication_failed", "billing_error"):
                    raise RuntimeError_(f"{self.name}: {err}")
                for block in getattr(msg, "content", []) or []:
                    if type(block).__name__ == "TextBlock":
                        texts.append(getattr(block, "text", ""))
            elif kind == "ResultMessage":
                result = msg
        if result is None:
            raise RuntimeError_(f"{self.name}: no ResultMessage received")
        if getattr(result, "api_error_status", None) == 429:
            raise RuntimeLimited(self.name, None, None, "result api_error_status=429 without reset timestamp")
        usage = getattr(result, "usage", None) or {}
        res = RuntimeResult(
            role=self.role, model=self.model,
            text=getattr(result, "result", None) or "\n".join(texts),
            session_id=getattr(result, "session_id", None), num_turns=int(getattr(result, "num_turns", 0) or 0),
            duration_s=time.monotonic() - t0,
            input_tokens=int(usage.get("input_tokens", 0) or 0),
            cached_tokens=int(usage.get("cache_read_input_tokens", 0) or 0),
            output_tokens=int(usage.get("output_tokens", 0) or 0),
            nominal_cost_usd=getattr(result, "total_cost_usd", None), rate_limit=last_rl,
            structured_output=getattr(result, "structured_output", None),
            is_error=bool(getattr(result, "is_error", False)),
            raw_result={"subtype": getattr(result, "subtype", None), "stop_reason": getattr(result, "stop_reason", None),
                        "errors": getattr(result, "errors", None), "model_usage": getattr(result, "model_usage", None)},
        )
        if res.is_error:
            raise RuntimeError_(f"{self.name}: result is_error subtype={res.raw_result['subtype']} errors={res.raw_result['errors']}")
        return res

    def run(self, prompt: str, **kw) -> RuntimeResult:
        return asyncio.run(self.run_async(prompt, **kw))


    async def probe_limits(self) -> dict | None:
        """Make the smallest possible call and return the service's RateLimitInfo for this model's tier.

        Used by the scheduler before resuming a limited runtime and when a limit arrived without a timestamp:
        the reset time is read from the service, never estimated. If the limit is still active the SDK answers
        with status=rejected and resets_at, which raises RuntimeLimited carrying that exact timestamp."""
        res = await self.run_async("Reply with exactly: OK", system_prompt="Reply with exactly: OK", allowed_tools=[])
        return res.rate_limit
