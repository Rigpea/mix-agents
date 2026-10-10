"""Manager integration step: failures that are not the objective's pass through with a note; a regression on a direct build
goes back to the builder in the same worktree instead of being replanned into worker tasks (2026-10-10 docs pass)."""
import asyncio
import json

from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents import settings
from mix_agents.agents.manager import ManagerAgent, Policy
from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.reliability.fakes import quiet_ceo
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore
from tests.test_backend_department import CodexBuilderFake
from tests.test_orchestrator import FakeRuntime
from tests.test_manager_loop import verdict


def _run(codex, manager_verdicts):
    from mix_agents.routing import NoEligibleCandidate
    store = TaskStore()
    manager = FakeRuntime("technical_manager", manager_verdicts)

    def no_api(*a, **k):
        raise NoEligibleCandidate("no api workers in this test")
    fleet = FleetContext(router=type("R", (), {"cmap": type("C", (), {"capabilities": {}})(), "complete": no_api,
                                               "guard": type("G", (), {"per_objective_cap": None, "per_task_cap": 0.25, "set_objective_cap": lambda *a, **k: None,
                                                                       "set_task_cap": lambda *a, **k: None})()})(),
                         store=store, availability=RuntimeAvailability(store), telemetry=TelemetryStore(),
                         runtimes={"codex_builder": codex, "technical_manager": manager})
    director = build_fleet_director(fleet, policy=quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml")))

    async def go():
        runner = InMemoryRunner(agent=director, app_name="t")
        s = await runner.session_service.create_session(app_name="t", user_id="u")
        req = {"objective": "Add GET /health returning {status: ok} with a test", "department": "backend", "sandbox_temp": True, "profile": "small"}
        msg = types.Content(role="user", parts=[types.Part(text=json.dumps(req))])
        events = [e async for e in runner.run_async(user_id="u", session_id=s.id, new_message=msg)]
        s = await runner.session_service.get_session(app_name="t", user_id="u", session_id=s.id)
        return [p.text for e in events for p in (e.content.parts if e.content else []) if p.text], s.state["objective_result"]
    return asyncio.run(go())


def _failing_integration(monkeypatch, classes, times=1):
    """The first `times` whole-suite integration runs report one failing test; the task's own evidence stays clean."""
    original = ManagerAgent._collect
    calls = {"integration": 0}

    def collect(self, sandbox, task_id, *, all_pages=False):
        ev = original(self, sandbox, task_id, all_pages=all_pages)
        if all_pages:
            calls["integration"] += 1
            if calls["integration"] <= times:
                ev = dict(ev, tests_failed=1, failed_tests=["tests/test_schema.py::test_metadata[sqlite]"], test_output="FAILED tests/test_schema.py::test_metadata[sqlite]")
        return ev
    monkeypatch.setattr(ManagerAgent, "_collect", collect)
    import mix_agents.tools.worker_tools as wt
    monkeypatch.setattr(wt, "classify_failures", lambda sb, failed, base_rev, timeout_s=900: classes)
    return calls


def test_pre_existing_failure_is_recorded_and_the_objective_succeeds(tmp_path, monkeypatch):
    calls = _failing_integration(monkeypatch, {"flaky": [], "pre_existing": ["tests/test_schema.py::test_metadata[sqlite]"], "regressions": []})
    codex = CodexBuilderFake("codex_builder", ["built the service with tests"])
    texts, r = _run(codex, [verdict("accept", 0.95, "audited result meets the objective")])
    assert r["status"] == "succeeded", r
    assert r["integration"]["pre_existing"] == ["tests/test_schema.py::test_metadata[sqlite]"] and r["integration"]["tests_failed"] == 0
    assert any(t.startswith("INTEGRATION: 1 failing test(s) are not this objective's") for t in texts)
    assert not any(t.startswith("REPLAN") or t.startswith("REBUILD") for t in texts)
    assert len(codex.kws) == 1 and calls["integration"] == 1


def test_regression_on_a_direct_build_goes_back_to_the_builder(tmp_path, monkeypatch):
    calls = _failing_integration(monkeypatch, {"flaky": [], "pre_existing": [], "regressions": ["tests/test_schema.py::test_metadata[sqlite]"]})
    codex = CodexBuilderFake("codex_builder", ["built the service with tests", "fixed the failing test"])
    texts, r = _run(codex, [verdict("accept", 0.9, "ok"), verdict("accept", 0.95, "fixed")])
    assert r["status"] == "succeeded", r
    assert any(t.startswith("REBUILD 1: 1 regression(s) -> the builder fixes them") for t in texts)
    assert not any(t.startswith("REPLAN") or t.startswith("PLAN ") for t in texts)
    assert len(codex.kws) == 2 and calls["integration"] == 2
    assert "integration run after your build fails these tests" in codex.prompts[1]
