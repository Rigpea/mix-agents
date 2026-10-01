"""Command center backend (Phase 12).

GET /api/state returns only recorded facts: live activity rows written by the
agents, task store rows, the spend ledger, telemetry summaries, the adaptive
routing order with its measurements, and lessons. GET / serves the page.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from mix_agents import settings

STATIC = Path(__file__).parent / "static" / "index.html"
FLOORS = {
    "technical_ceo": "ceo", "technical_manager": "management",
    "senior_engineer": "workers", "coding_worker": "workers", "debug_worker": "workers",
    "visual_worker": "workers", "eval_worker": "workers",
}


def build_state(fleet, *, now: float | None = None) -> dict[str, Any]:
    now = now or time.time()
    ts = fleet.telemetry
    guard = fleet.router.guard.status()
    acts = ts.activities(since_s=24 * 3600) if hasattr(ts, "activities") else []
    for a in acts:
        a["floor"] = FLOORS.get(a["role"], "workers")
        a["elapsed_s"] = round((now if a["status"] == "running" else a["updated_at"]) - a["started_at"], 1)
    runtimes = [{"name": r.name, "status": r.status, "unavailable_until": r.unavailable_until, "message": r.human()}
                for r in fleet.store.runtimes()]
    tasks = fleet.store.list()[-50:]
    routing = []
    if getattr(fleet.router, "ranker", None) is not None:
        for cap, static in fleet.router.cmap.capabilities.items():
            eligible = [c for c in static if fleet.router._has_key(c.key_env)]
            if not eligible:
                continue
            ranked = fleet.router.ranker.explain(cap, None, eligible)
            routing.append({"capability": cap, "basis": ranked[0].basis if ranked else "static",
                            "order": [x.as_dict() for x in ranked]})
    lessons = ts._rows("SELECT capability, task_class, text, count, origin FROM lessons ORDER BY count DESC, updated_at DESC LIMIT 12") \
        if hasattr(ts, "_rows") else []
    summary = ts.summary() if hasattr(ts, "summary") else []
    objectives = ts.by_objective()[:10] if hasattr(ts, "by_objective") else []
    return {
        "generated_at": now,
        "budget": guard,
        "runtimes": runtimes,
        "activity": acts,
        "tasks": [{"id": t.id, "title": t.title, "status": t.status, "role": t.required_role, "task_class": t.task_class,
                   "attempts": t.attempts, "updated_at": t.updated_at, "parent_id": t.parent_id} for t in reversed(tasks)],
        "summary": summary,
        "objectives": objectives,
        "routing": routing,
        "lessons": lessons,
        "recent": ts.recent(25) if hasattr(ts, "recent") else [],
    }


def create_app(fleet=None) -> FastAPI:
    app = FastAPI(title="mix-agents command center")
    state = {"fleet": fleet}

    def get_fleet():
        if state["fleet"] is None:
            from mix_agents.orchestrator.app import build_fleet_context
            state["fleet"] = build_fleet_context()
        return state["fleet"]

    @app.get("/api/state")
    def api_state():
        return JSONResponse(build_state(get_fleet()))

    @app.get("/", response_class=HTMLResponse)
    def index():
        return STATIC.read_text()

    @app.get("/report", response_class=HTMLResponse)
    def report():
        return (STATIC.parent / "report.html").read_text()

    @app.get("/api/report")
    def api_report():
        import importlib.util, sys
        spec = importlib.util.spec_from_file_location("build_report", str(settings.ROOT / "scripts" / "build_report.py"))
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)   # type: ignore[union-attr]
        return JSONResponse(mod.report_data())

    return app
