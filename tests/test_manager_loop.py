import json
import time

import pytest
from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents import settings
from mix_agents.agents.manager import Plan, Policy, Verdict, parse_json_block
from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.providers.claude_runtime import RuntimeLimited
from mix_agents.routing import Router
from mix_agents.state import RuntimeAvailability, TaskStore
from tests.conftest import FakeClient, ok_result
from tests.test_orchestrator import FakeRuntime

PLAN = json.dumps({"tasks": [
    {"key": "t1", "title": "write add", "task_class": "feature_coding", "required_role": "coding_worker",
     "prompt": "write add(a,b)", "acceptance_criteria": ["returns a+b"], "depends_on": []},
    {"key": "t2", "title": "test add", "task_class": "test_writing", "required_role": "coding_worker",
     "prompt": "write a test for add", "acceptance_criteria": ["asserts 1+2==3"], "depends_on": ["t1"]},
], "notes": "simple"})


def verdict(v, score=0.9, feedback="", reason=None):
    return json.dumps({"verdict": v, "score": score, "feedback": feedback, "escalation_reason": reason})


def fleet_with(cmap, guard, sink, worker_outputs, manager_script, senior_script=(), ceo_script=()):
    clients = {"cheap/model": FakeClient([ok_result(content=o) for o in worker_outputs]), "pricey/model": FakeClient([])}
    router = Router(cmap, guard, sink, client_factory=lambda c: clients[c.model], has_key=lambda k: True)
    store = TaskStore()
    runtimes = {"technical_manager": FakeRuntime("technical_manager", manager_script),
                "senior_engineer": FakeRuntime("senior_engineer", list(senior_script)),
                "technical_ceo": FakeRuntime("technical_ceo", list(ceo_script))}
    return FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=sink, runtimes=runtimes), clients


@pytest.fixture
def policy():
    from mix_agents.reliability.fakes import quiet_ceo
    return quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml"))


async def run_objective(director, objective="build add()"):
    runner = InMemoryRunner(agent=director, app_name="t")
    s = await runner.session_service.create_session(app_name="t", user_id="u")
    msg = types.Content(role="user", parts=[types.Part(text=json.dumps({"objective": objective}))])
    events = [e async for e in runner.run_async(user_id="u", session_id=s.id, new_message=msg)]
    s = await runner.session_service.get_session(app_name="t", user_id="u", session_id=s.id)
    texts = [p.text for e in events for p in (e.content.parts if e.content else []) if p.text]
    return texts, s.state


def test_policy_loads_from_config(policy):
    assert policy.runtime_role == "technical_manager" and policy.max_retries == 2
    assert policy.reassign_chain["coding_worker"] == ["senior_engineer"]
    assert "security_sensitive" in policy.escalation_reasons


def test_plan_parse_orders_dependencies_and_rejects_cycles():
    p = Plan.parse("```json\n" + PLAN + "\n```", max_tasks=12)
    assert [t["key"] for t in p.ordered()] == ["t1", "t2"]
    bad = json.dumps({"tasks": [{"key": "a", "title": "x", "required_role": "coding_worker", "prompt": "p", "depends_on": ["b"]},
                                {"key": "b", "title": "y", "required_role": "coding_worker", "prompt": "p", "depends_on": ["a"]}]})
    with pytest.raises(ValueError):
        Plan.parse(bad, 12).ordered()
    with pytest.raises(ValueError):
        parse_json_block("no json here")
    assert Verdict.parse(verdict("accept", 0.8)).verdict == "accept"


@pytest.mark.asyncio
async def test_happy_path_accepts_all_tasks_and_chains_outputs(cmap, guard, sink, policy):
    fleet, clients = fleet_with(cmap, guard, sink, ["def add(a,b): return a+b", "def test_add(): assert add(1,2)==3"],
                                [PLAN, verdict("accept", 0.95), verdict("accept", 0.9)])
    texts, state = await run_objective(build_fleet_director(fleet, policy=policy))
    r = state["objective_result"]
    assert r["status"] == "succeeded" and set(r["outputs"]) == {"t1", "t2"}
    assert r["tasks"]["t1"]["attempts"] == 1
    # t2's prompt carried t1's output
    assert "def add" in clients["cheap/model"].requests[1].messages[-1].content
    assert [t.status for t in fleet.store.list(required_role="coding_worker")] == ["succeeded", "succeeded"]


@pytest.mark.asyncio
async def test_retry_with_feedback_then_accept(cmap, guard, sink, policy):
    fleet, clients = fleet_with(cmap, guard, sink, ["wrong", "right", "test"],
                                [PLAN, verdict("retry", 0.3, "returns a-b, must return a+b"), verdict("accept", 0.9), verdict("accept", 0.9)])
    _, state = await run_objective(build_fleet_director(fleet, policy=policy))
    assert state["objective_result"]["status"] == "succeeded"
    assert state["objective_result"]["tasks"]["t1"]["attempts"] == 2
    retry_prompt = clients["cheap/model"].requests[1].messages[-1].content
    assert "returns a-b" in retry_prompt and "wrong" in retry_prompt


@pytest.mark.asyncio
async def test_reassign_to_senior_after_retries_exhausted(cmap, guard, sink, policy):
    fleet, clients = fleet_with(cmap, guard, sink, ["bad1", "bad2", "bad3", "test"],
                                [PLAN, verdict("retry", 0.2, "no"), verdict("retry", 0.2, "no"), verdict("retry", 0.2, "no"),
                                 verdict("accept", 0.9), verdict("accept", 0.9)],
                                senior_script=["def add(a,b): return a+b  # senior"])
    _, state = await run_objective(build_fleet_director(fleet, policy=policy))
    r = state["objective_result"]
    assert r["status"] == "succeeded"
    assert r["tasks"]["t1"]["role"] == "senior_engineer" and r["tasks"]["t1"]["attempts"] == 4
    assert len(clients["cheap/model"].requests) == 4  # 3 failed coding attempts + t2


@pytest.mark.asyncio
async def test_escalation_to_ceo_for_allowed_reason(cmap, guard, sink, policy):
    fleet, clients = fleet_with(cmap, guard, sink, ["draft", "fixed per decision", "test"],
                                [PLAN, verdict("escalate", 0.5, "needs a security decision", "security_sensitive"),
                                 verdict("accept", 0.9), verdict("accept", 0.9)],
                                ceo_script=["Decision: use parameterised queries"])
    _, state = await run_objective(build_fleet_director(fleet, policy=policy))
    r = state["objective_result"]
    # the CEO advised once; the WORKER implemented the decision (the CEO is never the executor)
    assert r["tasks"]["t1"]["role"] == "coding_worker" and r["tasks"]["t1"]["attempts"] == 2 and r["tasks"]["t1"]["status"] == "succeeded"
    assert len(fleet.runtimes["technical_ceo"].prompts) == 1 and "security_sensitive" in fleet.runtimes["technical_ceo"].prompts[0]
    assert "Technical CEO decision" in clients["cheap/model"].requests[1].messages[-1].content
    assert "parameterised queries" in clients["cheap/model"].requests[1].messages[-1].content


@pytest.mark.asyncio
async def test_escalation_with_bad_reason_is_refused_and_retried(cmap, guard, sink, policy):
    fleet, _ = fleet_with(cmap, guard, sink, ["draft", "fixed", "test"],
                          [PLAN, verdict("escalate", 0.5, "just unsure", "lazy"), verdict("accept", 0.9), verdict("accept", 0.9)])
    _, state = await run_objective(build_fleet_director(fleet, policy=policy))
    assert state["objective_result"]["status"] == "succeeded"
    assert fleet.runtimes["technical_ceo"].prompts == []


@pytest.mark.asyncio
async def test_manager_usage_limit_stops_objective_with_reset(cmap, guard, sink, policy):
    fleet, _ = fleet_with(cmap, guard, sink, ["x"],
                          [RuntimeLimited("claude_code:claude-opus-5-5", time.time() + 7200, "five_hour", "rejected")])
    texts, state = await run_objective(build_fleet_director(fleet, policy=policy))
    r = state["objective_result"]
    assert r["status"] == "waiting_runtime" and "usage resets at" in r["message"]
    assert not fleet.availability.available("claude_code:claude-opus-5-5")


@pytest.mark.asyncio
async def test_budget_stop_ends_objective(cmap, guard, sink, policy):
    fleet, _ = fleet_with(cmap, guard, sink, ["x"], [PLAN])
    guard.hard_cap = 0.0000001
    _, state = await run_objective(build_fleet_director(fleet, policy=policy))
    assert state["objective_result"]["status"] == "budget_blocked"


def test_plan_never_assigns_frontier_roles():
    bad = json.dumps({"tasks": [{"key": "a", "title": "decide", "required_role": "technical_ceo", "prompt": "p"},
                                {"key": "b", "title": "plan", "required_role": "technical_manager", "prompt": "p"},
                                {"key": "c", "title": "impl", "required_role": "coding_worker", "prompt": "p"}]})
    p = Plan.parse(bad, 12)
    assert [t["required_role"] for t in p.tasks] == ["coding_worker", "coding_worker", "coding_worker"]
    assert p.coerced == ["a:technical_ceo->coding_worker", "b:technical_manager->coding_worker"]


@pytest.mark.asyncio
async def test_claude_role_without_sandbox_gets_no_tools(cmap, guard, sink):
    from mix_agents.orchestrator.agents import build_fleet_director
    from tests.test_orchestrator import run_request
    fleet, _ = fleet_with(cmap, guard, sink, [], [], ceo_script=["Decision"])
    captured = {}
    rt = fleet.runtimes["technical_ceo"]
    orig = rt.run_async

    async def spy(prompt, **kw):
        captured.update(kw); return await orig(prompt, **kw)
    rt.run_async = spy
    _, state = await run_request(build_fleet_director(fleet), {"title": "d", "required_role": "technical_ceo", "task_class": "architecture", "prompt": "decide"})
    assert state["task_result"]["status"] == "succeeded" and captured["allowed_tools"] == []


@pytest.mark.asyncio
async def test_first_attempt_escalation_for_non_security_reason_is_refused(cmap, guard, sink, policy):
    fleet, _ = fleet_with(cmap, guard, sink, ["draft", "fixed", "test"],
                          [PLAN, verdict("escalate", 0.5, "big design question", "architecture_decision"),
                           verdict("accept", 0.9), verdict("accept", 0.9)], ceo_script=["should not be used"])
    _, state = await run_objective(build_fleet_director(fleet, policy=policy))
    assert state["objective_result"]["status"] == "succeeded"
    assert fleet.runtimes["technical_ceo"].prompts == []          # refused on attempt 1 -> retry instead
    assert state["objective_result"]["tasks"]["t1"]["attempts"] == 2


@pytest.mark.asyncio
async def test_attempt_cap_stops_review_spiral(cmap, guard, sink, policy):
    policy.max_attempts = 3
    fleet, clients = fleet_with(cmap, guard, sink, ["v1", "v2", "v3", "v4", "v5"],
                                [PLAN] + [verdict("retry", 0.2, "no tests")] * 6, senior_script=["s1", "s2", "s3"])
    _, state = await run_objective(build_fleet_director(fleet, policy=policy))
    r = state["objective_result"]
    assert r["status"] == "failed" and r["tasks"]["t1"]["attempts"] == 3 and "attempt cap 3" in r["tasks"]["t1"]["feedback"]
    assert len(fleet.runtimes["technical_manager"].prompts) == 1 + 3      # decompose + exactly 3 reviews


def test_review_prompt_does_not_demand_tests_the_task_did_not_include():
    from mix_agents.agents.prompts import review_prompt
    task = {"title": "impl", "required_role": "coding_worker", "prompt": "write stack.py", "acceptance_criteria": ["LIFO"]}
    p = review_prompt(task, "done", 1, {"files_changed": ["stack.py"], "tests_executed": 0, "tests_passed": 0, "tests_failed": 0,
                                        "test_output": "", "diff": "+class Stack: ...", "tests_run_by": "none"})
    assert "executed=0 is expected" in p and "Never reject for missing evidence" in p and "You cannot read files" in p
    assert "run by none" in p
