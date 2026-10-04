"""A reasoning model that spends its whole budget thinking returns no content; the router retries with more budget,
then with reasoning off, on the same candidate, recording every attempt."""
from mix_agents.budgets.guard import BudgetGuard, Price, PriceTable
from mix_agents.providers.base import CompletionRequest, CompletionResult, Message
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.telemetry import TelemetryStore


class Client:
    def __init__(self): self.reqs = []
    def complete(self, req):
        self.reqs.append(req)
        if req.reasoning is not False and len(self.reqs) < 3:
            return CompletionResult(model=req.model, provider="H", content="", input_tokens=10, cached_tokens=0, output_tokens=req.max_tokens,
                                    cost_usd=0.001, latency_s=0.1, finish_reason="length")
        return CompletionResult(model=req.model, provider="H", content="ANSWER: 42", input_tokens=10, cached_tokens=0, output_tokens=20,
                                cost_usd=0.001, latency_s=0.1, finish_reason="stop")


def _router(tmp_path, reasoning):
    prices = PriceTable({"m/x": Price(1.0, 1.0)})
    guard = BudgetGuard(tmp_path / "ledger.jsonl", hard_cap_usd=5.0, per_task_cap_usd=1.0, per_objective_cap_usd=2.0, prices=prices)
    cmap = CapabilityMap(defaults={"max_tokens": 4096, "temperature": 0.0}, capabilities={"debug_worker": [Candidate("m/x", "K", reasoning=reasoning)]})
    ts = TelemetryStore(tmp_path / "t.sqlite3"); c = Client()
    return Router(cmap, guard, ts, client_factory=lambda cand: c, has_key=lambda k: True, retry=RetryPolicy(max_attempts=1)), c, ts


def test_empty_reasoning_output_is_retried_then_reasoning_disabled(tmp_path):
    r, c, ts = _router(tmp_path, reasoning=True)
    res, rec = r.complete("debug_worker", [Message("user", "q")], task_id="t", task_class="maths_reasoning")
    assert res.content == "ANSWER: 42"
    assert [(q.max_tokens, q.reasoning) for q in c.reqs] == [(4096, True), (8192, True), (4096, False)]
    rows = ts.read_all()
    assert [x["final_status"] for x in rows] == ["failed", "failed", "succeeded"] and "empty content" in rows[0]["error"]


def test_no_retry_when_reasoning_off(tmp_path):
    r, c, ts = _router(tmp_path, reasoning=False)
    res, _ = r.complete("debug_worker", [Message("user", "q")], task_id="t", task_class="x")
    assert res.content == "ANSWER: 42" and len(c.reqs) == 1


def test_provider_error_in_a_later_tool_round_ends_the_attempt_as_failed(tmp_path):
    """A 400 in round 2 of a tool loop must come back as a failed attempt (so the Manager retries/reassigns), not escape."""
    from mix_agents.providers.base import ProviderError

    class FlakyTools:
        def __init__(self): self.n = 0
        def complete(self, req):
            self.n += 1
            if self.n == 1:
                call = {"id": "c1", "type": "function", "function": {"name": "noop", "arguments": "{}"}}
                return CompletionResult(model=req.model, provider="H", content=None, input_tokens=5, cached_tokens=0, output_tokens=5,
                                        cost_usd=0.0001, latency_s=0.1, tool_calls=[call])
            raise ProviderError("openrouter error 400", 400)

    prices = PriceTable({"m/x": Price(1.0, 1.0)})
    guard = BudgetGuard(tmp_path / "ledger.jsonl", hard_cap_usd=5.0, per_task_cap_usd=1.0, per_objective_cap_usd=2.0, prices=prices)
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={"coding_worker": [Candidate("m/x", "K")]})
    ts = TelemetryStore(tmp_path / "t.sqlite3"); c = FlakyTools()
    r = Router(cmap, guard, ts, client_factory=lambda cand: c, has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    res, rec = r.complete_with_tools("coding_worker", [Message("user", "go")], tools=[{"type": "function", "function": {"name": "noop", "parameters": {}}}],
                                     tool_executor=lambda n, a: "ok", task_id="t", task_class="x", max_rounds=5)
    assert rec.final_status == "failed" and "provider error in round 1" in rec.error and c.n == 2
    assert guard.status()["spent_usd"] >= 0            # reservation for the failed call was released (no exception)


def test_truncated_tool_call_is_retried_with_a_bigger_budget(tmp_path, guard):
    """finish_reason=length while a tool call is in flight -> the same candidate is retried with 2x max_tokens."""
    from mix_agents.providers.base import CompletionResult
    from mix_agents.reliability.fakes import ScriptedClient
    from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
    from mix_agents.telemetry import TelemetryStore
    cut = CompletionResult(model="cheap/model", provider="h", content=None, input_tokens=10, cached_tokens=0, output_tokens=8192, cost_usd=0.001,
                           latency_s=0.1, finish_reason="length", tool_calls=[{"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": "{\"path\": \"a\", \"content\": \"trunc"}}])
    ok = CompletionResult(model="cheap/model", provider="h", content="done", input_tokens=10, cached_tokens=0, output_tokens=20, cost_usd=0.001, latency_s=0.1, finish_reason="stop")
    client = ScriptedClient([cut, ok])
    cmap = CapabilityMap(defaults={"max_tokens": 8192, "temperature": 0.0}, capabilities={"w": [Candidate("cheap/model", "K", reasoning=False)]})
    router = Router(cmap, guard, TelemetryStore(tmp_path / "t.sqlite3"), client_factory=lambda c: client, has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    res, rec = router.complete("w", [__import__("mix_agents.providers", fromlist=["Message"]).Message("user", "go")], task_id="t", task_class="x")
    assert res.content == "done" and len(client.requests) == 2
    assert client.requests[0].max_tokens == 8192 and client.requests[1].max_tokens == 16384
