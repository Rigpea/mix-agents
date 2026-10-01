import json
import time

import pytest
from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.providers.claude_runtime import ClaudeRuntime, RuntimeLimited
from mix_agents.routing import Router
from mix_agents.state import RuntimeAvailability, TaskStore
from tests.conftest import FakeClient, ok_result


class FakeRuntime(ClaudeRuntime):
    """Scripted subscription runtime: `outcomes` are RuntimeResult-like dicts or exceptions."""

    def __init__(self, role, outcomes):
        super().__init__(role, query_fn=lambda p, o: None)
        self.outcomes = list(outcomes)
        self.prompts = []

    async def run_async(self, prompt, **kw):
        self.prompts.append(prompt)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        from mix_agents.providers.claude_runtime import RuntimeResult
        return RuntimeResult(role=self.role, model=self.model, text=out, session_id="s", num_turns=1, duration_s=0.1)


@pytest.fixture
def fleet(cmap, guard, sink):
    clients = {"cheap/model": FakeClient([ok_result(content="def add(a,b): return a+b")]), "pricey/model": FakeClient([])}
    router = Router(cmap, guard, sink, client_factory=lambda c: clients[c.model], has_key=lambda k: True)
    store = TaskStore()
    runtimes = {"technical_ceo": FakeRuntime("technical_ceo", [RuntimeLimited("claude_code:claude-fable-5-1", time.time() + 3600, "five_hour", "x")]),
                "technical_manager": FakeRuntime("technical_manager", ["Plan: 1) write tests 2) implement"])}
    return FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=sink, runtimes=runtimes)


async def run_request(director, req: dict | str, state: dict | None = None):
    runner = InMemoryRunner(agent=director, app_name="t")
    session = await runner.session_service.create_session(app_name="t", user_id="u", state=state or {})
    msg = types.Content(role="user", parts=[types.Part(text=req if isinstance(req, str) else json.dumps(req))])
    events = [e async for e in runner.run_async(user_id="u", session_id=session.id, new_message=msg)]
    session = await runner.session_service.get_session(app_name="t", user_id="u", session_id=session.id)
    return events, session.state


@pytest.mark.asyncio
async def test_worker_dispatch_records_result_and_task(fleet):
    director = build_fleet_director(fleet)
    events, state = await run_request(director, {"title": "add fn", "required_role": "coding_worker",
                                                 "task_class": "feature_coding", "prompt": "write add()"})
    texts = [p.text for e in events for p in (e.content.parts if e.content else [])]
    assert any(t.startswith("DISPATCH") for t in texts)
    assert state["task_result"]["status"] == "succeeded" and "def add" in state["task_result"]["content"]
    assert state["task_result"]["cost_usd"] == pytest.approx(0.001)
    task = fleet.store.get(state["last_task_id"])
    assert task.status == "succeeded" and task.attempts == 1 and task.required_role == "coding_worker"


@pytest.mark.asyncio
async def test_approval_gate_blocks_until_approved(fleet):
    director = build_fleet_director(fleet)
    req = {"id": "task-gate1", "title": "risky", "required_role": "coding_worker", "task_class": "refactor",
           "prompt": "drop table", "requires_approval": True}
    events, state = await run_request(director, req)
    assert state["task_result"]["status"] == "needs_approval"
    assert fleet.store.get("task-gate1").status == "needs_approval"
    events, state = await run_request(director, req, state={"approvals": {"task-gate1": True}})
    assert state["task_result"]["status"] == "succeeded"


@pytest.mark.asyncio
async def test_claude_role_runs_on_subscription_runtime(fleet):
    director = build_fleet_director(fleet)
    _, state = await run_request(director, {"title": "plan", "required_role": "technical_manager",
                                            "task_class": "planning", "prompt": "plan the feature"})
    assert state["task_result"]["status"] == "succeeded"
    assert state["task_result"]["content"].startswith("Plan:")
    assert fleet.runtimes["technical_manager"].prompts == ["plan the feature"]
    rec = fleet.telemetry.read_all()[-1]
    assert rec["runtime_kind"] == "subscription" and rec["cost_usd"] is None


@pytest.mark.asyncio
async def test_usage_limit_marks_runtime_and_queues_task(fleet):
    director = build_fleet_director(fleet)
    _, state = await run_request(director, {"title": "arch", "required_role": "technical_ceo",
                                            "task_class": "architecture", "prompt": "decide"})
    r = state["task_result"]
    assert r["status"] == "waiting_runtime" and r["runtime"] == "claude_code:claude-fable-5-1"
    assert "usage resets at" in r["message"]
    task = fleet.store.get(state["last_task_id"])
    assert task.status == "waiting_runtime" and task.blocked_on_runtime == "claude_code:claude-fable-5-1"
    assert not fleet.availability.available("claude_code:claude-fable-5-1")
    # second request while limited: not even attempted, same clear status
    _, state2 = await run_request(director, {"title": "arch2", "required_role": "technical_ceo",
                                             "task_class": "architecture", "prompt": "decide again"})
    assert state2["task_result"]["status"] == "waiting_runtime"
    assert fleet.runtimes["technical_ceo"].outcomes == []  # only the first call reached the runtime


@pytest.mark.asyncio
async def test_plain_text_defaults_to_coding_worker(fleet):
    director = build_fleet_director(fleet)
    _, state = await run_request(director, "write add()")
    assert state["task"]["required_role"] == "coding_worker"
