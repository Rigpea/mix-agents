"""Parallel waves: independent worker-tier tasks run concurrently in private forks, are merged in plan order and reviewed
one at a time; a merge conflict falls back to the sequential path; the default policy stays sequential."""
import json
import threading
import time

import pytest

from mix_agents import settings
from mix_agents.agents.manager import Policy
from mix_agents.budgets.guard import Price
from mix_agents.orchestrator.agents import FleetContext
from mix_agents.providers.base import CompletionResult
from mix_agents.reliability.fakes import ScriptedClient, ScriptedRuntime, result
from mix_agents.reliability.scenarios import submit, verdict
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore
from mix_agents.tools.sandbox import Sandbox


def tool_call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class MarkerClient:
    """Worker fake: the first call for a task whose prompt contains FILE_<X> writes <x>.py (and a passing test), then says done.
    Records wall-clock windows so overlap (true concurrency) can be asserted."""
    def __init__(self, same_file=False, delay=0.3):
        self.same_file, self.delay = same_file, delay
        self.windows = []                     # (marker, start, end)
        self.seen = {}
        self.lock = threading.Lock()

    def complete(self, req):
        text = "\n".join(m.content or "" for m in req.messages)
        marker = "A" if "FILE_A" in text else "B"
        with self.lock:
            n = self.seen[marker] = self.seen.get(marker, 0) + 1
        if n % 2 == 1:   # first call of an attempt: write files
            start = time.monotonic(); time.sleep(self.delay); end = time.monotonic()
            self.windows.append((marker, start, end))
            fname = "shared.py" if self.same_file else f"{marker.lower()}.py"
            content = "def f_a(): return 'A'\ndef f_b(): return 'B'\n" if self.same_file else f"def f_{marker.lower()}(): return '{marker}'\n"
            calls = [tool_call(f"c{marker}{n}", "write_file", {"path": fname, "content": content}),
                     tool_call(f"t{marker}{n}", "write_file", {"path": f"test_{marker.lower()}.py", "content": f"from {fname[:-3]} import f_{marker.lower()}\ndef test_{marker.lower()}(): assert f_{marker.lower()}() == '{marker}'\n"})]
            return CompletionResult(model=req.model, provider="H", content=None, input_tokens=5, cached_tokens=0, output_tokens=5, cost_usd=0.0001, latency_s=0.1, tool_calls=calls)
        return CompletionResult(model=req.model, provider="H", content=f"done {marker}", input_tokens=5, cached_tokens=0, output_tokens=5, cost_usd=0.0001, latency_s=0.1)


PLAN_AB = json.dumps({"tasks": [
    {"key": "a", "title": "A", "task_class": "feature_coding", "required_role": "coding_worker", "prompt": "write FILE_A", "acceptance_criteria": ["x"], "depends_on": []},
    {"key": "b", "title": "B", "task_class": "feature_coding", "required_role": "coding_worker", "prompt": "write FILE_B", "acceptance_criteria": ["x"], "depends_on": []},
]})


def make(tmp_path, guard, worker_client, screener_n=4):
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={
        "coding_worker": [Candidate("cheap/model", "K")], "debug_worker": [Candidate("cheap/model", "K")],
        "reviewer": [Candidate("screen/model", "K")]})
    guard.prices._p["screen/model"] = Price(0.02, 0.4)
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    clients = {"cheap/model": worker_client, "screen/model": ScriptedClient([result(content=verdict("accept", 0.9), model="screen/model")] * screener_n)}
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    store = TaskStore(tmp_path / "f.sqlite3")
    runtimes = {"technical_manager": ScriptedRuntime("technical_manager", [PLAN_AB, verdict("accept", 0.9), verdict("accept", 0.9)]),
                "senior_engineer": ScriptedRuntime("senior_engineer", []), "technical_ceo": ScriptedRuntime("technical_ceo", [])}
    fleet = FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts, runtimes=runtimes)
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    policy.review_auto_accept = "evidence"
    return fleet, policy


@pytest.mark.asyncio
async def test_independent_tasks_run_concurrently_and_merge(tmp_path, guard):
    wc = MarkerClient()
    fleet, policy = make(tmp_path, guard, wc)
    policy.parallel_tasks = 2
    sb = Sandbox.temp(prefix="mix-par-")
    try:
        state, _ = await submit(fleet, {"objective": "x", "sandbox_path": str(sb.root), "profile": "small"}, policy)
        r = state["objective_result"]
        assert r["status"] == "succeeded" and set(r["outputs"]) == {"a", "b"}
        assert (sb.root / "a.py").exists() and (sb.root / "b.py").exists() and (sb.root / "test_a.py").exists()
        (a_s, a_e), (b_s, b_e) = [(s, e) for m, s, e in wc.windows if m == "A"][0], [(s, e) for m, s, e in wc.windows if m == "B"][0]
        assert a_s < b_e and b_s < a_e, "the two first attempts must overlap in time"
        assert r["tasks"]["a"]["attempts"] == 1 and r["tasks"]["b"]["attempts"] == 1
        assert fleet.runtimes["technical_manager"].prompts and len(fleet.runtimes["technical_manager"].prompts) == 1   # plan only
    finally:
        sb.remove()


@pytest.mark.asyncio
async def test_merge_conflict_falls_back_to_sequential(tmp_path, guard):
    wc = MarkerClient(same_file=True)
    fleet, policy = make(tmp_path, guard, wc, screener_n=6)
    policy.parallel_tasks = 2
    sb = Sandbox.temp(prefix="mix-par-")
    try:
        state, _ = await submit(fleet, {"objective": "x", "sandbox_path": str(sb.root), "profile": "small"}, policy)
        r = state["objective_result"]
        assert r["status"] == "succeeded" and set(r["outputs"]) == {"a", "b"}
        # B's patch conflicted with A's (both create shared.py): B was re-run sequentially on the merged state
        assert wc.seen["B"] >= 4 and wc.seen["A"] == 2 and (sb.root / "shared.py").exists()
        rows = [t for t in fleet.store.list() if t.title == "B"]
        assert len(rows) == 1 and rows[0].status == "succeeded"           # the wave's task row is reused on fallback
    finally:
        sb.remove()


@pytest.mark.asyncio
async def test_default_policy_is_sequential(tmp_path, guard):
    wc = MarkerClient()
    fleet, policy = make(tmp_path, guard, wc)
    assert policy.parallel_tasks == 1
    sb = Sandbox.temp(prefix="mix-par-")
    try:
        state, _ = await submit(fleet, {"objective": "x", "sandbox_path": str(sb.root), "profile": "small"}, policy)
        assert state["objective_result"]["status"] == "succeeded"
        (a_s, a_e), (b_s, b_e) = [(s, e) for m, s, e in wc.windows if m == "A"][0], [(s, e) for m, s, e in wc.windows if m == "B"][0]
        assert a_e <= b_s or b_e <= a_s, "sequential by default"
    finally:
        sb.remove()
