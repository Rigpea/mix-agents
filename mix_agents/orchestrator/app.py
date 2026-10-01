"""Composition for the ADK app: `adk web mix_agents/orchestrator` or programmatic use."""
from __future__ import annotations

from pathlib import Path

from google.adk.apps import App

from mix_agents import settings
from mix_agents.fleet import build_router
from mix_agents.orchestrator.agents import CLAUDE_ROLES, FleetContext, build_fleet_director
from mix_agents.providers.claude_runtime import ClaudeRuntime
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetrySink

STATE_DB = settings.STATE_DIR / "fleet.sqlite3"


def build_fleet_context(*, workspace: Path | None = None) -> FleetContext:
    store = TaskStore(STATE_DB)
    runtimes = {
        role: ClaudeRuntime(role, cwd=workspace or settings.ROOT,
                            allow_api_fallback=settings.flag("MIX_ALLOW_ANTHROPIC_API_FALLBACK", False))
        for role in CLAUDE_ROLES
    }
    return FleetContext(router=build_router(), store=store, availability=RuntimeAvailability(store),
                        telemetry=TelemetrySink(settings.TELEMETRY_PATH), runtimes=runtimes)


def build_app(name: str = "mix_agents") -> App:
    from mix_agents.agents.manager import Policy
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    return App(name=name, root_agent=build_fleet_director(build_fleet_context(), policy=policy))
