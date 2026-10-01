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


def build_fleet_context(*, workspace: Path | None = None) -> FleetContext:
    store = TaskStore(STATE_DB)
    turns = {"technical_ceo": 8, "technical_manager": 6, "senior_engineer": 40}   # CEO/Manager decide, they do not implement
    # Reasoning roles never run inside our own repository: an empty scratch dir is their cwd. The senior gets the
    # task sandbox at dispatch time (ClaudeRoleAgent re-targets cwd when the task carries one).
    neutral = settings.STATE_DIR / "runtime_cwd"
    neutral.mkdir(parents=True, exist_ok=True)
    runtimes = {
        role: ClaudeRuntime(role, cwd=workspace or neutral, max_turns=turns[role],
                            allow_api_fallback=settings.flag("MIX_ALLOW_ANTHROPIC_API_FALLBACK", False))
        for role in CLAUDE_ROLES
    }
    router = build_router()
    return FleetContext(router=router, store=store, availability=RuntimeAvailability(store),
                        telemetry=router.sink, runtimes=runtimes)  # one store for API and subscription executions


def build_app(name: str = "mix_agents") -> App:
    from mix_agents.agents.manager import Policy
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    return App(name=name, root_agent=build_fleet_director(build_fleet_context(), policy=policy))
