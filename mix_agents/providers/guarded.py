"""Guarded subscription-runtime calls: generous timeouts, a diagnosis when one fires, one repair attempt.

Owner's direction 2026-10-07: "implement timeout but be generous and when timeout check why timeout and try to fix".

    res = await guarded_run(rt, prompt, system_prompt=..., allowed_tools=..., timeout_s=policy.reasoning_s, log=print)

On timeout:
  1. diagnose(rt): Codex -> read account/rateLimits (free): capped / reached / server state; Claude -> probe_limits()
     (smallest call, 120 s cap). A limit found this way is raised as RuntimeLimited with the service's reset time, so the
     board drops the seat and the scheduler knows when it is back.
  2. repair: Codex -> drop the app-server client (a fresh subprocess); Claude -> nothing to reset (the SDK spawns a CLI per
     call). Retry ONCE with 1.5x the timeout.
  3. second timeout -> RuntimeTimeout (a RuntimeError_): the caller treats it as that seat failing; the board continues
     single-vendor for the decision and records why.
Every step is logged through `log` so a timeout is never silent.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from mix_agents.providers.claude_runtime import RuntimeError_, RuntimeLimited, RuntimeResult


class RuntimeTimeout(RuntimeError_):
    """The runtime did not answer within the (generous) timeout twice; the diagnosis is in the message."""


@dataclass
class TimeoutPolicy:
    reasoning_s: float = 1200.0        # tool-less board / manager / CEO calls (20 min)
    implementation_s: float = 3600.0   # Claude roles working inside a sandbox (60 min)
    probe_s: float = 120.0
    retry_factor: float = 1.5

    @classmethod
    def load(cls, path: Path) -> "TimeoutPolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("runtime_timeouts") or {}
        return cls(reasoning_s=float(d.get("reasoning_s", 1200)), implementation_s=float(d.get("implementation_s", 3600)),
                   probe_s=float(d.get("probe_s", 120)), retry_factor=float(d.get("retry_factor", 1.5)))


_POLICY: TimeoutPolicy | None = None


def timeout_policy() -> TimeoutPolicy:
    global _POLICY
    if _POLICY is None:
        from mix_agents import settings
        p = settings.CONFIG_DIR / "policies.yaml"
        _POLICY = TimeoutPolicy.load(p) if p.exists() else TimeoutPolicy()
    return _POLICY


async def diagnose(rt: Any, *, probe_s: float = 120.0) -> dict:
    """Why might this runtime be stuck? Returns {limited: bool, resets_at, limit_type, detail}. Never raises."""
    name = getattr(rt, "name", type(rt).__name__)
    try:
        if getattr(rt, "provider", "claude_code") == "codex" and hasattr(rt, "_read_limits"):
            loop = asyncio.get_running_loop()
            lim = await asyncio.wait_for(loop.run_in_executor(None, rt._read_limits), probe_s)
            windows = lim.get("windows") or []
            cap = float(getattr(rt, "window_cap_percent", 100.0))
            worst = max(windows, key=lambda w: w.get("used_percent", 0), default=None)
            reached = lim.get("rate_limit_reached_type") or lim.get("spend_control_reached")
            detail = (f"codex limits read ok: " + ", ".join(f"{w.get('kind')} {w.get('used_percent')}%" for w in windows)
                      + (f"; reached={reached}" if reached else "") + "; the service answered, so the hang was the turn itself")
            if reached or (worst and float(worst.get("used_percent", 0)) >= cap):
                return {"limited": True, "resets_at": (worst or {}).get("resets_at"), "limit_type": (worst or {}).get("kind"), "detail": detail}
            return {"limited": False, "resets_at": None, "limit_type": None, "detail": detail}
        if hasattr(rt, "probe_limits"):
            info = await asyncio.wait_for(rt.probe_limits(), probe_s)
            return {"limited": False, "resets_at": None, "limit_type": None,
                    "detail": f"{name} probe answered ({(info or {}).get('status')}, utilization {(info or {}).get('utilization')}); the hang was the call itself"}
        return {"limited": False, "resets_at": None, "limit_type": None, "detail": f"{name}: no diagnosis available"}
    except RuntimeLimited as e:
        return {"limited": True, "resets_at": e.resets_at, "limit_type": e.limit_type, "detail": f"{name} is usage-limited: {e.detail}"}
    except asyncio.TimeoutError:
        return {"limited": False, "resets_at": None, "limit_type": None, "detail": f"{name}: the diagnostic probe itself timed out after {probe_s:.0f}s (service or network unreachable)"}
    except Exception as e:  # noqa: BLE001
        return {"limited": False, "resets_at": None, "limit_type": None, "detail": f"{name}: diagnosis failed: {type(e).__name__}: {str(e)[:200]}"}


def repair(rt: Any) -> str:
    reset = getattr(rt, "_reset_client", None)
    if callable(reset):
        reset()
        return "codex app-server client dropped; a fresh subprocess will be started"
    return "nothing to reset for this runtime; retrying"


async def guarded_run(rt: Any, prompt: str, *, system_prompt: str | None = None, allowed_tools: list[str] | None = None,
                      add_dirs: list[Path] | None = None, timeout_s: float | None = None, log: Callable[[str], None] | None = None,
                      policy: TimeoutPolicy | None = None) -> RuntimeResult:
    pol = policy or timeout_policy()
    t_out = float(timeout_s or pol.reasoning_s)
    name = getattr(rt, "name", type(rt).__name__)
    kw: dict[str, Any] = {"system_prompt": system_prompt, "allowed_tools": allowed_tools}
    if add_dirs is not None:
        kw["add_dirs"] = add_dirs
    t0 = time.monotonic()
    try:
        return await asyncio.wait_for(rt.run_async(prompt, **kw), t_out)
    except asyncio.TimeoutError:
        pass
    if log:
        log(f"TIMEOUT {name} after {t_out:.0f}s; diagnosing")
    diag = await diagnose(rt, probe_s=pol.probe_s)
    if log:
        log(f"DIAGNOSIS {name}: {diag['detail']}")
    if diag["limited"]:
        raise RuntimeLimited(name, diag["resets_at"], diag["limit_type"], f"timed out after {t_out:.0f}s; {diag['detail']}")
    fix = repair(rt)
    retry_s = t_out * pol.retry_factor
    if log:
        log(f"REPAIR {name}: {fix}; retrying once with {retry_s:.0f}s")
    try:
        return await asyncio.wait_for(rt.run_async(prompt, **kw), retry_s)
    except asyncio.TimeoutError:
        total = time.monotonic() - t0
        raise RuntimeTimeout(f"{name}: timed out twice ({t_out:.0f}s, then {retry_s:.0f}s after repair: {fix}); total {total:.0f}s; "
                             f"diagnosis: {diag['detail']}")
