"""Composition root: wires settings, prices, guard, telemetry and router.

Everything else should obtain a Router from here rather than touching
secrets or files directly.
"""
from __future__ import annotations

from pathlib import Path

from mix_agents import settings
from mix_agents.budgets import BudgetGuard, PriceTable
from mix_agents.providers.openrouter import OpenRouterClient
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.telemetry import TelemetrySink

PRICES_PATH = settings.CONFIG_DIR / "prices_openrouter.json"
CAPS_PATH = settings.CONFIG_DIR / "capabilities.yaml"


def build_router(*, ledger_path: Path | None = None, telemetry_path: Path | None = None) -> Router:
    cmap = CapabilityMap.load(CAPS_PATH)
    prices = PriceTable.from_json(PRICES_PATH)
    guard = BudgetGuard(
        ledger_path or settings.LEDGER_PATH,
        hard_cap_usd=settings.number("MIX_BUDGET_HARD_CAP_USD", 5.0),
        per_task_cap_usd=settings.number("MIX_BUDGET_PER_TASK_CAP_USD", 0.25),
        prices=prices,
    )
    sink = TelemetrySink(telemetry_path or settings.TELEMETRY_PATH)
    routing = dict(cmap.defaults.get("routing", {}))

    def factory(c: Candidate) -> OpenRouterClient:
        if c.provider != "openrouter":
            raise ValueError(f"provider {c.provider!r} not wired yet")
        key = settings.secret(c.key_env)
        if not key:
            raise ValueError(f"{c.key_env} is not configured")
        return OpenRouterClient(key, base_url=settings.env().get("OPENROUTER_API_BASE", "https://openrouter.ai/api/v1"),
                                routing=routing)

    retry = RetryPolicy.load(settings.CONFIG_DIR / "policies.yaml")
    return Router(cmap, guard, sink, factory, has_key=lambda name: settings.secret(name) is not None, retry=retry)
