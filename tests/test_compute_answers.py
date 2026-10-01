"""Quantitative questions are computed in a scratch sandbox; the sandbox is removed afterwards."""
import json
from pathlib import Path

from mix_agents.budgets.guard import BudgetGuard, Price, PriceTable
from mix_agents.providers.base import CompletionResult, Message
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.telemetry import TelemetryStore
from mix_agents.tools import answer_with_compute


class Client:
    def __init__(self): self.n = 0; self.roots = []
    def complete(self, req):
        self.n += 1
        if self.n == 1:
            call = {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "python3 -c print(sum(range(1,101)))"})}}
            return CompletionResult(model=req.model, provider="H", content=None, input_tokens=10, cached_tokens=0, output_tokens=5, cost_usd=0.0001, latency_s=0.1, tool_calls=[call])
        out = req.messages[-1].content.strip().splitlines()[-1]
        return CompletionResult(model=req.model, provider="H", content=f"Computed. ANSWER: {out.strip()}", input_tokens=10, cached_tokens=0, output_tokens=5, cost_usd=0.0001, latency_s=0.1)


def test_answer_with_compute_runs_python_and_cleans_up(tmp_path):
    prices = PriceTable({"m/x": Price(1.0, 1.0)})
    guard = BudgetGuard(tmp_path / "ledger.jsonl", hard_cap_usd=5.0, per_task_cap_usd=1.0, per_objective_cap_usd=2.0, prices=prices)
    cmap = CapabilityMap(defaults={"max_tokens": 4096, "temperature": 0.0}, capabilities={"debug_worker": [Candidate("m/x", "K")]})
    c = Client()
    r = Router(cmap, guard, TelemetryStore(tmp_path / "t.sqlite3"), client_factory=lambda cand: c, has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    import glob, tempfile
    before = set(glob.glob(str(Path(tempfile.gettempdir()) / "mix-compute-*")))
    text, rec = answer_with_compute(r, "What is the sum of 1..100?", task_id="t1")
    assert text.endswith("ANSWER: 5050") and rec.tool_calls == 1 and rec.final_status == "succeeded"
    assert set(glob.glob(str(Path(tempfile.gettempdir()) / "mix-compute-*"))) == before   # scratch sandbox removed
