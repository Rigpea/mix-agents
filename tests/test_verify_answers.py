"""verify_and_revise: a reviewer listing material errors triggers exactly one revision; a clean review returns the answer as is."""
import json

from mix_agents.budgets.guard import BudgetGuard, Price, PriceTable
from mix_agents.entry.verify import verify_and_revise
from mix_agents.providers.base import CompletionResult, Message
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.telemetry import TelemetryStore


class Scripted:
    def __init__(self, outputs): self.outputs = list(outputs); self.reqs = []
    def complete(self, req):
        self.reqs.append(req)
        return CompletionResult(model=req.model, provider="H", content=self.outputs.pop(0), input_tokens=5, cached_tokens=0, output_tokens=5, cost_usd=0.0001, latency_s=0.1)


def _router(tmp_path, reviewer_out, answer_out):
    prices = PriceTable({"r/m": Price(1.0, 1.0), "a/m": Price(1.0, 1.0)})
    guard = BudgetGuard(tmp_path / "ledger.jsonl", hard_cap_usd=5.0, per_task_cap_usd=1.0, per_objective_cap_usd=2.0, prices=prices)
    cmap = CapabilityMap(defaults={"max_tokens": 1000, "temperature": 0.0}, capabilities={"reviewer": [Candidate("r/m", "K")], "front_desk": [Candidate("a/m", "K")]})
    clients = {"r/m": Scripted(reviewer_out), "a/m": Scripted(answer_out)}
    return Router(cmap, guard, TelemetryStore(tmp_path / "t.sqlite3"), client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1)), clients


def test_revises_once_on_material_errors(tmp_path):
    r, clients = _router(tmp_path, [json.dumps({"errors": ["deletes key on any exception"], "missing": []})], ["corrected answer"])
    out, info = verify_and_revise(r, "explain idempotency keys", "draft answer", task_id="t", task_class="explanation")
    assert out == "corrected answer" and info["revised"] and info["errors"] == ["deletes key on any exception"]
    assert "deletes key on any exception" in clients["a/m"].reqs[0].messages[-1].content


def test_clean_review_returns_original_without_revision(tmp_path):
    r, clients = _router(tmp_path, [json.dumps({"errors": [], "missing": []})], ["should not be called"])
    out, info = verify_and_revise(r, "q", "draft", task_id="t", task_class="design")
    assert out == "draft" and not info["revised"] and clients["a/m"].reqs == []


def test_unparseable_review_keeps_original(tmp_path):
    r, clients = _router(tmp_path, ["not json at all"], ["should not be called"])
    out, info = verify_and_revise(r, "q", "draft", task_id="t", task_class="design")
    assert out == "draft" and not info["revised"]
