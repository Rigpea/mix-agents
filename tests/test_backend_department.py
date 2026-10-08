"""Backend department: pack, prompts with checklists, harness evidence (static scan, OpenAPI export + Spectral, ADR check, auditor)."""
import json
from pathlib import Path

import pytest

from mix_agents.departments import evidence_collector, extra_worker_tools, load_department
from mix_agents.departments.backend.audit import (adr_check, collect_backend_evidence, export_openapi, find_app_target, self_check,
                                                 static_scan)
from mix_agents.tools import Sandbox

APP = '''from fastapi import FastAPI
app = FastAPI(title="svc")

@app.get("/health")
def health():
    return {"status": "ok"}
'''
BAD = '''import subprocess, sqlite3
API_KEY = "sk-live-abcdefghijklmnop1234"
def q(conn, name):
    return conn.execute(f"SELECT * FROM users WHERE name = '{name}'")
def run(cmd):
    return subprocess.run(cmd, shell=True)
'''


def test_pack_roles_prompts_and_plan_rules():
    d = load_department("backend")
    assert d.name == "backend" and d.evidence == "backend" and d.lead_role == "technical_manager"
    assert set(d.worker_roles) == {"backend.api", "backend.data", "backend.auditor"} and d.default_worker_role == "codex_builder"
    assert d.plan_roles[0] == "codex_builder" and "backend.api" in d.plan_roles and "backend.auditor" not in d.plan_roles
    assert "DEFAULT implementer" in d.prompt_fns["decompose"]("x", None, 4) and "checklists" not in d.prompt("codex_builder")[:200]
    assert "check_backend" in d.prompt("backend.api") and "VERDICT: PASS" in d.prompt("backend.auditor")
    plan = d.prompt_fns["decompose"]("add an API", None, 6)
    assert "BACKEND objective" in plan and "docs/adr/" in plan and "idempotency/key-store" in plan and "Monolith first" in plan
    assert "backend" in __import__("mix_agents.departments", fromlist=["department_names"]).department_names()


def test_static_scan_finds_the_honest_rules(tmp_path):
    (tmp_path / "svc.py").write_text(BAD)
    (tmp_path / "ok.py").write_text("import os\nKEY = os.environ.get('API_KEY')\n")
    f = static_scan(tmp_path, ["svc.py", "ok.py"])
    rules = {x["rule"] for x in f}
    assert {"SEC-SECRET", "SEC-SQL-STR", "SEC-SHELL"} <= rules and all(x["file"] == "svc.py" for x in f)
    assert all(x["severity"] == "material" for x in f)


def test_openapi_export_from_the_workspace(tmp_path):
    (tmp_path / "app").mkdir(); (tmp_path / "app" / "__init__.py").write_text(""); (tmp_path / "app" / "main.py").write_text(APP)
    assert find_app_target(tmp_path) == "app.main:app"
    out = export_openapi(tmp_path, "app.main:app", tmp_path / "openapi.json")
    assert out["ok"] and out["paths"] == 1 and out["operations"] == 1
    spec = json.loads((tmp_path / "openapi.json").read_text()); assert "/health" in spec["paths"]
    assert find_app_target(tmp_path / "nothing-here") is None if not (tmp_path / "nothing-here").exists() else True


def test_adr_check_requires_madr_shape_only_for_architecture_tasks(tmp_path):
    (tmp_path / "docs" / "adr").mkdir(parents=True)
    (tmp_path / "docs" / "adr" / "0001-x.md").write_text("# X\n## Context and Problem Statement\n..\n## Decision Outcome\n..\n## Consequences\n..\n")
    assert adr_check(tmp_path, {"prompt": "add a new queue (decision/adr)"}, ["docs/adr/0001-x.md"])["ok"] is True
    assert adr_check(tmp_path, {"prompt": "add a new queue (decision/adr)"}, ["app/main.py"])["ok"] is False
    assert adr_check(tmp_path, {"prompt": "fix a typo"}, ["app/main.py"]) == {"required": False, "adrs": [], "madr_shape": [], "ok": True}


class _Res:
    def __init__(self, content): self.content = content


class _Router:
    def __init__(self, text): self.text, self.calls = text, []
    def complete(self, cap, msgs, **kw):
        self.calls.append((cap, kw.get("task_class")))
        return _Res(self.text), None


class _Fleet:
    def __init__(self, text): self.router = _Router(text)


def _git_sandbox(tmp_path: Path) -> Sandbox:
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitkeep").write_text("")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=tmp_path, check=True)
    return Sandbox(root=tmp_path)


def test_collect_backend_evidence_runs_tests_scan_openapi_and_auditor(tmp_path, monkeypatch):
    monkeypatch.setenv("MIX_STATE_DIR_FOR_TESTS", str(tmp_path))
    sb = _git_sandbox(tmp_path)
    (tmp_path / "app").mkdir(); (tmp_path / "app" / "__init__.py").write_text(""); (tmp_path / "app" / "main.py").write_text(APP)
    (tmp_path / "tests").mkdir(); (tmp_path / "tests" / "test_h.py").write_text(
        "from fastapi.testclient import TestClient\nfrom app.main import app\ndef test_h(): assert TestClient(app).get('/health').json()['status']=='ok'\n")
    (tmp_path / "pyproject.toml").write_text('[tool.pytest.ini_options]\npythonpath = ["."]\n')
    fleet = _Fleet("app/main.py:3 MINOR missing response_model\nVERDICT: PASS\nmaterial: 0, minor: 1")
    ev = collect_backend_evidence(sb, {"id": "task-1", "parent_id": "obj-1", "title": "health", "prompt": "add /health"}, fleet)
    assert ev["evidence_kind"] == "backend" and ev["tests_executed"] == 1 and ev["tests_failed"] == 0
    assert ev["audit_verdict"] == "PASS" and ev["audit_minor"] == 1 and ev["static_findings"] == []
    assert ev["openapi_summary"].startswith("1 paths, 1 operations") and ev["adr"]["required"] is False
    assert fleet.router.calls == [("backend.auditor", "backend_audit")] and Path(ev["audit_path"]).exists()
    assert "BACKEND AUDIT" in ev["test_output"] and "--- pytest ---" in ev["test_output"]


def test_mechanical_findings_override_a_pass_verdict(tmp_path):
    sb = _git_sandbox(tmp_path)
    (tmp_path / "svc.py").write_text(BAD)
    fleet = _Fleet("looks fine\nVERDICT: PASS\nmaterial: 0, minor: 0")
    ev = collect_backend_evidence(sb, {"id": "task-2", "title": "svc", "prompt": "add svc"}, fleet)
    assert ev["audit_verdict"] == "FAIL" and ev["audit_material"] >= 3 and len(ev["static_findings"]) >= 3
    assert "SEC-SQL-STR" in ev["test_output"]


def test_auditor_unavailable_falls_back_to_mechanical_only(tmp_path):
    sb = _git_sandbox(tmp_path)
    (tmp_path / "ok.py").write_text("X = 1\n")

    class Boom:
        class router:
            @staticmethod
            def complete(*a, **k): raise RuntimeError("no key")
    ev = collect_backend_evidence(sb, {"id": "task-3", "title": "ok", "prompt": "x"}, Boom())
    assert ev["audit_verdict"] == "PASS" and ev["tests_run_by"] == "mechanical-only"


def test_self_check_tool_and_registry_dispatch(tmp_path):
    sb = _git_sandbox(tmp_path)
    (tmp_path / "svc.py").write_text(BAD)
    tools = extra_worker_tools("backend", sb)
    assert set(tools) == {"check_backend"}
    spec, fn = tools["check_backend"]
    out = fn()
    assert spec["function"]["name"] == "check_backend" and "SEC-SHELL" in out and out.rstrip().endswith("FAIL (fix the material findings)")
    assert evidence_collector("backend") is collect_backend_evidence and evidence_collector("tests") is None
    assert "no FastAPI app found" in self_check(tmp_path)


def test_bench_tasks_for_backend_load_and_target_the_department():
    from mix_agents import settings
    from mix_agents.bench.harness import load_bench_tasks
    ts = load_bench_tasks(settings.CONFIG_DIR / "bench_tasks", categories={"backend"})
    assert len(ts) == 4 and all(t.department == "backend" and t.scoring == "hidden_tests" and t.capability == "backend.api" for t in ts)


# ---- the Codex builder: a subscription runtime that implements tasks in the sandbox; the board reviews its audited output ----
import asyncio
import time

from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents.orchestrator.agents import FleetContext, build_fleet_director, builder_roles
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore
from tests.test_orchestrator import FakeRuntime


class CodexBuilderFake(FakeRuntime):
    provider = "codex"
    builder = True

    def __init__(self, role, outcomes, model="gpt-6.1-sol"):
        from mix_agents.providers.claude_runtime import ClaudeRuntime
        ClaudeRuntime.__init__(self, role, model=model, query_fn=lambda p, o: None)
        self.outcomes, self.prompts, self.sandboxes, self.kws = list(outcomes), [], [], []
        self.name = f"codex:{model}"

    def for_sandbox(self, cwd):
        self.sandboxes.append(str(cwd)); return self

    async def run_async(self, prompt, **kw):
        self.kws.append(kw)
        # "implement": write a module and a test into the sandbox like the real builder would
        root = Path(self.sandboxes[-1])
        (root / "svc.py").write_text("def ok():\n    return 1\n")
        (root / "tests").mkdir(exist_ok=True); (root / "tests" / "test_svc.py").write_text("from svc import ok\ndef test_ok(): assert ok() == 1\n")
        return await super().run_async(prompt, **kw)


def test_codex_builder_is_dispatchable_and_audited(tmp_path):
    sb = _git_sandbox(tmp_path)
    store = TaskStore()
    codex = CodexBuilderFake("codex_builder", ["built svc.ok with a test"])
    fleet = FleetContext(router=type("R", (), {"cmap": type("C", (), {"capabilities": {}})(), "complete": lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no api"))})(),
                         store=store, availability=RuntimeAvailability(store), telemetry=TelemetryStore(), runtimes={"codex_builder": codex})
    assert builder_roles(fleet) == ["codex_builder"]
    director = build_fleet_director(fleet)
    task = {"id": "task-cb1", "title": "svc", "required_role": "codex_builder", "task_class": "backend_api", "prompt": "build svc.ok with a test",
            "sandbox": str(sb.root), "evidence_kind": "backend", "system": "you are the builder"}

    async def run():
        runner = InMemoryRunner(agent=director, app_name="t")
        s = await runner.session_service.create_session(app_name="t", user_id="u")
        msg = types.Content(role="user", parts=[types.Part(text=json.dumps(task))])
        async for _ in runner.run_async(user_id="u", session_id=s.id, new_message=msg):
            pass
        s = await runner.session_service.get_session(app_name="t", user_id="u", session_id=s.id)
        return s.state["task_result"]
    r = asyncio.run(run())
    assert r["status"] == "succeeded" and codex.sandboxes == [str(sb.root)] and codex.kws[0]["allowed_tools"] == ["workspace_write"]
    assert "test-first" in codex.prompts[0]                                   # backend builder guidance appended to the task prompt
    assert r["tests_executed"] == 1 and r["tests_failed"] == 0 and r["evidence_kind"] == "backend"   # harness evidence after the builder
    assert r["audit_verdict"] == "PASS" and r["tests_run_by"] in ("harness",)   # no API auditor here: mechanical-only, nothing flagged


def test_contract_run_accepts_a_documented_400_for_a_valid_but_unknown_cursor(tmp_path):
    """The opaque-cursor contract: a schema-valid string the service does not know MUST be a 400 (fleet rule). Schemathesis's
    positive_data_acceptance opinion flagged exactly that as a violation five times on a correct service; the harness now runs
    conformance checks only, and a documented 400 with problem details passes."""
    from mix_agents.departments.backend.audit import schemathesis_run
    (tmp_path / "app").mkdir(); (tmp_path / "app" / "__init__.py").write_text("")
    (tmp_path / "app" / "main.py").write_text(
        "from fastapi import FastAPI, Query\nfrom fastapi.responses import JSONResponse\n"
        "app = FastAPI()\nITEMS = list(range(1, 11))\n\n"
        "@app.get('/items', responses={400: {'description': 'unknown cursor', 'content': {'application/problem+json': {}}}})\n"
        "def items(cursor: str | None = Query(None), limit: int = Query(5, ge=1, le=10)):\n"
        "    start = 0\n"
        "    if cursor is not None:\n"
        "        if not cursor.isdigit() or int(cursor) not in ITEMS:\n"
        "            return JSONResponse({'type': 'about:blank', 'title': 'Bad Request', 'status': 400, 'detail': 'unknown cursor'}, status_code=400, media_type='application/problem+json')\n"
        "        start = ITEMS.index(int(cursor)) + 1\n"
        "    page = ITEMS[start:start + limit]\n"
        "    return {'items': page, 'next_cursor': str(page[-1]) if page and start + limit < len(ITEMS) else None}\n")
    r = schemathesis_run(tmp_path, "app.main:app", tmp_path / "spec.json", max_examples=15)
    assert r.get("skipped") is None and r["ok"] is True and r["failed"] == 0, r


def test_direct_build_sends_the_whole_objective_to_the_builder_and_the_review_is_the_sign_off(tmp_path):
    """Owner 2026-10-07: for backend the objective goes to codex_builder whole (no decomposition); the board judges the audited output."""
    from mix_agents.agents.manager import Policy
    from mix_agents.reliability.fakes import quiet_ceo
    from mix_agents import settings
    from tests.test_manager_loop import verdict
    store = TaskStore()
    codex = CodexBuilderFake("codex_builder", ["built the service with tests"])
    manager = FakeRuntime("technical_manager", [verdict("accept", 0.95, "audited result meets the objective")])
    from mix_agents.routing import NoEligibleCandidate
    def no_api(*a, **k):
        raise NoEligibleCandidate("no api workers in this test")        # the cheap screener and the auditor are unavailable: mechanical-only
    fleet = FleetContext(router=type("R", (), {"cmap": type("C", (), {"capabilities": {}})(), "complete": no_api,
                                               "guard": type("G", (), {"per_objective_cap": None, "per_task_cap": 0.25, "set_objective_cap": lambda *a, **k: None, "set_task_cap": lambda *a, **k: None})()})(),
                         store=store, availability=RuntimeAvailability(store), telemetry=TelemetryStore(),
                         runtimes={"codex_builder": codex, "technical_manager": manager})
    policy = quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml"))
    director = build_fleet_director(fleet, policy=policy)

    async def run():
        runner = InMemoryRunner(agent=director, app_name="t")
        s = await runner.session_service.create_session(app_name="t", user_id="u")
        req = {"objective": "Add GET /health returning {status: ok} with a test", "department": "backend", "sandbox_temp": True, "profile": "small"}
        msg = types.Content(role="user", parts=[types.Part(text=json.dumps(req))])
        events = [e async for e in runner.run_async(user_id="u", session_id=s.id, new_message=msg)]
        s = await runner.session_service.get_session(app_name="t", user_id="u", session_id=s.id)
        return [p.text for e in events for p in (e.content.parts if e.content else []) if p.text], s.state["objective_result"]
    texts, r = asyncio.run(run())
    assert r["status"] == "succeeded", r
    assert list(r["tasks"]) == ["build"] and r["tasks"]["build"]["role"] == "codex_builder" and r["tasks"]["build"]["attempts"] == 1
    assert any(t.startswith("DIRECT BUILD -> codex_builder") for t in texts) and not any(t.startswith("PLAN ") for t in texts)
    assert len(manager.prompts) == 1 and "Task:" in manager.prompts[0]          # one joint review (here single seat), no decompose, no sign-off call
    assert codex.kws[0]["allowed_tools"] == ["workspace_write"] and "Codex" not in (r.get("message") or "")


def test_adr_check_accepts_existing_adrs_when_the_brief_implements_them(tmp_path):
    from mix_agents.departments.backend.audit import adr_check
    (tmp_path / "docs" / "adr").mkdir(parents=True)
    (tmp_path / "docs" / "adr" / "0003-schema.md").write_text("# Schema\n\n## Context\nx\n\n## Decision\ny\n\n## Consequences\nz\n")
    task = {"prompt": "Implement the migration and schema exactly as specified in docs/adr/*.md", "title": "backend"}
    r = adr_check(tmp_path, task, changed=["tlpp/models.py"])
    assert r["required"] and r["ok"] and r["adrs"] == ["docs/adr/0003-schema.md"]
    r2 = adr_check(tmp_path, {"prompt": "Add a new database for events", "title": "t"}, changed=["tlpp/models.py"])
    assert r2["required"] and not r2["ok"]
