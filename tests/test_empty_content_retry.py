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
