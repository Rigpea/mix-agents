import json

import pytest

from mix_agents.agents.manager import Policy
from mix_agents import settings
from mix_agents.entry import ChatSession
from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore
from mix_agents.reliability.fakes import ScriptedClient, ScriptedRuntime, result
from mix_agents.reliability.scenarios import PLAN2, verdict


def fd(kind, answer, objective=None, task_class="status"):
    return result(content=json.dumps({"kind": kind, "answer": answer, "objective": objective, "task_class": task_class}), model="desk/model", cost=0.0001)


@pytest.fixture
def chat(guard):
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={
        "front_desk": [Candidate("desk/model", "K")],
        "coding_worker": [Candidate("cheap/model", "K")], "debug_worker": [Candidate("cheap/model", "K")],
        "visual_worker": [Candidate("cheap/model", "K")], "eval_worker": [Candidate("cheap/model", "K")]})
    from mix_agents.budgets.guard import Price
    guard.prices._p["desk/model"] = Price(0.03, 0.13)
    ts = TelemetryStore()
    clients = {"desk/model": ScriptedClient([fd("answer", "It is 4."), fd("build", "On it.", "Create add.py with add(a,b) and tests")]),
               "cheap/model": ScriptedClient([result(content="t1 done", cost=0.002), result(content="t2 done", cost=0.002)])}
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    store = TaskStore()
    fleet = FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts,
                         runtimes={"technical_manager": ScriptedRuntime("technical_manager", [PLAN2, verdict("accept"), verdict("accept")])})
    from mix_agents.reliability.fakes import quiet_ceo
    policy = quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml"))
    logs = []
    return ChatSession(fleet, policy, director=build_fleet_director(fleet, policy=policy), log=logs.append), clients, logs


def test_question_is_answered_by_front_desk_only(chat):
    session, clients, logs = chat
    reply, rc = session.handle("what is 2+2?")
    assert reply == "It is 4." and rc.kind == "answer"
    assert rc.models_ran == ["desk/model"] and rc.api_cost_usd == pytest.approx(0.0001)
    assert session.fleet.runtimes["technical_manager"].prompts == []      # no frontier call for a question
    assert clients["cheap/model"].requests == []


def test_build_request_opens_objective_and_receipt_covers_every_llm(chat):
    session, clients, logs = chat
    session.handle("what is 2+2?")
    reply, rc = session.handle("please add an add(a,b) function with tests")
    assert rc.kind == "build" and rc.status == "succeeded"
    assert "Objective succeeded" in reply and "t1: succeeded by coding_worker" in reply
    kinds = {(l["runtime_kind"], l["role"]) for l in rc.lines}
    assert kinds == {("api", "front_desk"), ("api", "coding_worker"), ("subscription", "technical_manager")}
    sub = next(l for l in rc.lines if l["runtime_kind"] == "subscription")
    assert sub["calls"] == 3 and sub["nominal_usd"] == pytest.approx(0.03)          # decompose + 2 reviews, nominal only
    assert rc.api_cost_usd == pytest.approx(0.0001 + 0.004)
    assert set(rc.models_ran) == {"desk/model", "cheap/model", "claude-opus-5-5"}
    assert any("opening engineering objective" in l for l in logs) and any("[succeeded" in l for l in logs)
    rendered = rc.render()
    assert "sub (~$0.0300)" in rendered and "LLMs that ran:" in rendered


def test_explanation_gets_a_full_answer_call_then_verification(chat):
    session, clients, logs = chat
    clients["desk/model"].outcomes = [fd("answer", "draft", task_class="explanation"), result(content="full expert answer", model="desk/model", cost=0.0001)]
    reply, rc = session.handle("explain idempotency keys")
    assert reply == "full expert answer" and rc.kind == "answer"
    assert session.fleet.runtimes["technical_manager"].prompts == []      # still no frontier call



def test_design_build_without_brief_points_to_the_interview(chat):
    """A design build on a repo without DESIGN.md never opens an objective: the reply tells the user to run the interview."""
    session, clients, logs = chat
    clients["desk/model"].outcomes = [result(content=json.dumps({"kind": "build", "answer": "On it.", "objective": "Build the pricing page",
                                                                  "department": "design", "size": "small"}), model="desk/model", cost=0.0001)]
    reply, rc = session.handle("build the pricing page in the brand style")
    assert "fleet.py design" in reply and rc.kind == "answer"
    assert session.fleet.runtimes["technical_manager"].prompts == []


def test_design_build_with_brief_passes_department_to_the_manager(chat, monkeypatch, tmp_path):
    session, clients, logs = chat
    (tmp_path / "DESIGN.md").write_text("---\ncolors: {canvas: '#ffffff'}\n---\n## Overview\n")
    session.repo = tmp_path
    seen = {}

    async def fake_run(objective, needs_approval, profile=None, department=None):
        seen.update(objective=objective, department=department)
        return {"status": "succeeded", "tasks": {}}
    monkeypatch.setattr(session, "_run_objective", fake_run)
    clients["desk/model"].outcomes = [result(content=json.dumps({"kind": "build", "answer": "On it.", "objective": "Build the pricing page",
                                                                  "department": "design", "size": "small"}), model="desk/model", cost=0.0001)]
    reply, rc = session.handle("build the pricing page in the brand style")
    assert seen == {"objective": "Build the pricing page", "department": "design"} and rc.kind == "build"
