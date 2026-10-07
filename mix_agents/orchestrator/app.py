"""Composition for the ADK app: `adk web mix_agents/orchestrator` or programmatic use."""
from __future__ import annotations

from pathlib import Path

from google.adk.apps import App

from mix_agents import settings
from mix_agents.fleet import build_router
from mix_agents.orchestrator.agents import CLAUDE_ROLES, FleetContext, build_fleet_director
from mix_agents.providers.claude_runtime import ClaudeRuntime
from mix_agents.state import RuntimeAvailability, TaskStore

STATE_DB = settings.STATE_DIR / "fleet.sqlite3"


def build_runtimes(*, cwd: Path, turns: dict[str, int] | None = None) -> dict:
    """Subscription runtimes by role from config/capabilities.yaml `runtimes:` (claude_code | codex). Claude roles always exist
    (the fleet must run with Fable as sole CEO); Codex seats exist when configured and the SDK imports. Codex seats are
    skipped, never fatal, when the SDK or login is missing: the board then runs single-vendor and says so."""
    import yaml
    turns = turns or {}
    cfg = (yaml.safe_load((settings.CONFIG_DIR / "capabilities.yaml").read_text()) or {}).get("runtimes") or {}
    out: dict = {}
    for role in CLAUDE_ROLES:
        spec = cfg.get(role) or {}
        out[role] = ClaudeRuntime(role, model=spec.get("model"), cwd=cwd, max_turns=turns.get(role, 8),
                                  allow_api_fallback=settings.flag("MIX_ALLOW_ANTHROPIC_API_FALLBACK", False))
    for role, spec in cfg.items():
        if role in out or (spec or {}).get("runtime") != "codex":
            continue
        try:
            from mix_agents.providers.codex_runtime import CodexRuntime
            out[role] = CodexRuntime(role, model=spec.get("model"), effort=spec.get("effort"), cwd=cwd,
                                     allow_api_fallback=settings.flag("MIX_ALLOW_OPENAI_API_FALLBACK", False),
                                     window_cap_percent=float(spec.get("window_cap_percent", 80.0)))
            out[role].builder = bool(spec.get("builder", False))     # implements tasks in a sandbox (dispatchable), not only a board seat
        except Exception as e:  # noqa: BLE001 - a missing Codex seat degrades the board, it does not stop the fleet
            print(f"[runtimes] codex seat {role} not available: {e}")
    return out


def build_fleet_context(*, workspace: Path | None = None) -> FleetContext:
    store = TaskStore(STATE_DB)
    turns = {"technical_ceo": 8, "technical_manager": 6, "senior_engineer": 40}   # CEO/Manager decide, they do not implement
    # Reasoning roles never run inside our own repository: an empty scratch dir is their cwd. The senior gets the
    # task sandbox at dispatch time (ClaudeRoleAgent re-targets cwd when the task carries one).
    neutral = settings.STATE_DIR / "runtime_cwd"
    neutral.mkdir(parents=True, exist_ok=True)
    runtimes = build_runtimes(cwd=workspace or neutral, turns=turns)
    router = build_router()
    return FleetContext(router=router, store=store, availability=RuntimeAvailability(store),
                        telemetry=router.sink, runtimes=runtimes)  # one store for API and subscription executions


def build_app(name: str = "mix_agents") -> App:
    from mix_agents.agents.manager import Policy
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    return App(name=name, root_agent=build_fleet_director(build_fleet_context(), policy=policy))
