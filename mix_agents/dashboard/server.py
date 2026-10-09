"""Command center backend (Phase 12).

GET /api/state returns only recorded facts: live activity rows written by the
agents, task store rows, the spend ledger, telemetry summaries, the adaptive
routing order with its measurements, and lessons. GET / serves the page.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from mix_agents import settings

STATIC = Path(__file__).parent / "static" / "index.html"
FLOORS = {
    "technical_ceo": "ceo", "technical_manager": "management", "codex_chair": "ceo", "codex_manager": "management", "board": "management",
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
    board = {"by_stage": [], "recent": []}
    if hasattr(ts, "_rows"):
        # the board's own rows: one per joint decision (runtime_kind=board, task_class=stage, manager_verdict=outcome, retries=rounds)
        board["by_stage"] = ts._rows("""SELECT task_class AS stage, manager_verdict AS outcome, COUNT(*) AS n, AVG(retries) AS avg_rounds
                                       FROM executions WHERE runtime_kind='board' GROUP BY task_class, manager_verdict ORDER BY task_class, n DESC""")
        board["recent"] = ts._rows("""SELECT task_id, parent_task_id, task_class AS stage, manager_verdict AS outcome, retries AS rounds, error AS note, started_at
                                     FROM executions WHERE runtime_kind='board' ORDER BY id DESC LIMIT 12""")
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
        "board": board,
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

    # ---- design department: the interview page and its API -------------------------------------------------------
    from mix_agents.departments.design.interview import InterviewSession

    def _session(sid: str) -> InterviewSession:
        try:
            return InterviewSession.load(sid, fleet=get_fleet())
        except FileNotFoundError:
            raise HTTPException(404, f"no design session {sid}")

    @app.get("/api/design/ping")
    def design_ping():
        return {"ok": True, "sessions": InterviewSession.list()}

    @app.post("/api/design/new")
    async def design_new(request: Request):
        body = await request.json() if int(request.headers.get("content-length") or 0) else {}
        s = InterviewSession.create(body.get("repo"), fleet=None, product=body.get("product"))
        return {"id": s.brief.id, "url": f"/design/{s.brief.id}"}

    @app.get("/design", response_class=HTMLResponse)
    @app.get("/design/{sid}", response_class=HTMLResponse)
    def design_page(sid: str | None = None):
        if sid == "evidence":          # /design/evidence is the evidence browser, not an interview session
            return (STATIC.parent / "design_evidence.html").read_text()
        return (STATIC.parent / "design.html").read_text()

    @app.get("/api/design/{sid}/state")
    def design_state(sid: str):
        return JSONResponse(_session(sid).state())

    @app.post("/api/design/{sid}/answer")
    async def design_answer(sid: str, request: Request):
        body = await request.json()
        try:
            return JSONResponse(_session(sid).answer(body.get("step", ""), body.get("value") or {}))
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)

    @app.put("/api/design/{sid}/upload")
    async def design_upload(sid: str, request: Request, name: str = "image.png"):
        data = await request.body()
        try:
            if name.lower().endswith((".mp4", ".webm", ".mov", ".m4v")):
                import asyncio
                res = await asyncio.get_running_loop().run_in_executor(None, _session(sid).add_video, name, data)
                return {"name": name, "video": res}
            return {"name": _session(sid).add_image(name, data)}
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)

    @app.post("/api/design/{sid}/video-url")
    async def design_video_url(sid: str, request: Request):
        body = await request.json()
        try:
            import asyncio
            res = await asyncio.get_running_loop().run_in_executor(None, _session(sid).add_video_from_url, str(body.get("url") or ""))
            return {"ok": True, "video": res}
        except ValueError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": f"could not fetch the video: {str(e)[:160]}"}, status_code=400)

    @app.post("/api/design/{sid}/extract")
    async def design_extract(sid: str, request: Request):
        body = await request.json()
        s = _session(sid)
        try:
            # blocking work (Chrome + a vision call) off the event loop so the page stays responsive
            import asyncio
            res = await asyncio.get_running_loop().run_in_executor(None, s.extract, body.get("kind", "url"), body.get("ref", ""))
            return JSONResponse({"ok": True, "summary": res.get("summary"), "tokens": res.get("tokens"), "cost_usd": res.get("cost_usd"), "model": res.get("model")})
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": str(e)[:300]}, status_code=400)

    @app.get("/api/design/{sid}/preview", response_class=HTMLResponse)
    def design_preview(sid: str, slug: str | None = None, theme: str | None = None, variance: int | None = None,
                       density: int | None = None, motion: int | None = None, kind: str | None = None):
        return _session(sid).preview_html(slug=slug, theme=theme, variance=variance, density=density, motion=motion, kind=kind)

    @app.get("/api/design/{sid}/design_md")
    def design_md(sid: str):
        s = _session(sid)
        return {"text": s.compose(), "problems": validate_design_md_safe(s)}

    @app.post("/api/design/{sid}/approve")
    async def design_approve(sid: str):
        s = _session(sid)
        import asyncio
        out = await asyncio.get_running_loop().run_in_executor(None, s.approve)
        return JSONResponse(out)

    def validate_design_md_safe(s: InterviewSession) -> list[str]:
        from mix_agents.departments.design.brief import validate_design_md
        from mix_agents.departments.design.tokens import DesignTokens
        return validate_design_md(s.compose(), palette=s.current_tokens().palette())

    # ---- design evidence browser ------------------------------------------------------------------------------
    from fastapi.responses import FileResponse, PlainTextResponse
    from mix_agents.departments.design.evidence import list_evidence, resolve_file

    @app.get("/design/evidence", response_class=HTMLResponse)
    def design_evidence_page():
        return (STATIC.parent / "design_evidence.html").read_text()

    @app.get("/api/design/evidence")
    def design_evidence():
        return {"objectives": list_evidence()}

    @app.get("/api/design/evidence/file")
    def design_evidence_file(path: str):
        p = resolve_file(path)
        if p is None:
            raise HTTPException(404, "no such evidence file")
        if p.suffix == ".md":
            return PlainTextResponse(p.read_text(encoding="utf-8", errors="replace"))
        return FileResponse(str(p), media_type="image/png")

    @app.get("/api/report")
    def api_report():
        import importlib.util, sys
        spec = importlib.util.spec_from_file_location("build_report", str(settings.ROOT / "scripts" / "build_report.py"))
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)   # type: ignore[union-attr]
        return JSONResponse(mod.report_data())

    return app
