import pytest

from mix_agents.budgets import BudgetExceeded, BudgetGuard
from mix_agents.budgets.openrouter_keys import KeyCredit
from mix_agents.providers import Message
from mix_agents.routing import RetryPolicy, Router
from mix_agents.telemetry import ExecutionRecord, TelemetryStore
from tests.conftest import FakeClient, ok_result


def test_per_objective_cap_accumulates_across_tasks(tmp_path, prices):
    g = BudgetGuard(tmp_path / "l.jsonl", hard_cap_usd=10, per_task_cap_usd=1, prices=prices, per_objective_cap_usd=0.5)
    # pricey: 100k in = $0.20 + 2k out = $0.02 -> $0.22 per task
    r1 = g.reserve(task_id="a", model="pricey/model", input_tokens=100_000, max_output_tokens=2_000, objective_id="obj")
    g.record(r1, task_id="a", model="pricey/model", provider="x", input_tokens=100_000, cached_tokens=0, output_tokens=2_000, cost_usd=0.22, latency_s=1)
    r2 = g.reserve(task_id="b", model="pricey/model", input_tokens=100_000, max_output_tokens=2_000, objective_id="obj")
    with pytest.raises(BudgetExceeded) as e:   # 0.22 spent + 0.22 reserved + 0.22 > 0.5
        g.reserve(task_id="c", model="pricey/model", input_tokens=100_000, max_output_tokens=2_000, objective_id="obj")
    assert "objective obj" in str(e.value)
    g.release(r2)
    assert g.spent_for_objective("obj") == pytest.approx(0.22)
    # a different objective is unaffected
    g.reserve(task_id="d", model="pricey/model", input_tokens=100_000, max_output_tokens=2_000, objective_id="other")


def test_router_refuses_when_gateway_key_credit_is_short(cmap, guard, sink):
    clients = {"cheap/model": FakeClient([ok_result()]), "pricey/model": FakeClient([ok_result(model="pricey/model")])}
    remaining = {"KEY_A": 0.0000001, "KEY_B": 5.0}
    r = Router(cmap, guard, sink, client_factory=lambda c: clients[c.model], has_key=lambda k: True,
               retry=RetryPolicy(max_attempts=1), key_remaining=lambda env: remaining.get(env))
    with pytest.raises(BudgetExceeded) as e:
        r.complete("coding_worker", [Message("user", "x")], task_id="t", task_class="x")
    assert "key KEY_A" in str(e.value) and clients["cheap/model"].requests == []


def test_key_credit_caches_and_tolerates_fetch_failure():
    calls = []

    def fetch(url, key):
        calls.append(url)
        if len(calls) > 1:
            raise RuntimeError("down")
        return {"limit": 10, "limit_remaining": 7.5, "usage": 2.5}

    kc = KeyCredit(secret=lambda env: "sk-or-v1-" + "k" * 40 if env == "K" else None, fetch=fetch, ttl_s=0)
    assert kc.remaining("K") == 7.5
    assert kc.remaining("K") == 7.5          # second call failed -> stale value served
    assert kc.remaining("MISSING") is None
    assert len(calls) == 2


def test_telemetry_store_summaries_and_verdicts(tmp_path):
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    for i, (model, status, cost, lat) in enumerate([("qwen/a", "succeeded", 0.001, 1.0), ("qwen/a", "failed", 0.002, 2.0),
                                                     ("deepseek/b", "succeeded", 0.0005, 0.5)]):
        rec = ExecutionRecord(task_id=f"t{i}", parent_task_id="obj1", agent_role="coding_worker", capability="coding_worker",
                              model=model, provider="openrouter/x", task_class="feature_coding", cost_usd=cost, tests_passed=i)
        rec.started_at -= lat
        ts.write(rec.finish(status))
    ts.write(ExecutionRecord(task_id="m", parent_task_id="obj1", agent_role="technical_manager", capability="technical_manager",
                             model="claude-opus-5-5", provider="claude_code", task_class="review", runtime_kind="subscription",
                             cost_source="subscription").finish("succeeded"))
    ts.set_verdict("t0", "accept", 0.9)
    rows = {(r["capability"], r["model"]): r for r in ts.summary()}
    a = rows[("coding_worker", "qwen/a")]
    assert a["runs"] == 2 and a["succeeded"] == 1 and a["success_rate"] == 0.5 and a["cost_usd"] == pytest.approx(0.003)
    assert a["avg_manager_score"] == pytest.approx(0.9)
    assert rows[("coding_worker", "deepseek/b")]["success_rate"] == 1.0
    obj = ts.by_objective()[0]
    assert obj["objective_id"] == "obj1" and obj["runs"] == 4 and obj["subscription_calls"] == 1
    assert obj["cost_usd"] == pytest.approx(0.0035)
    assert ts.read_all()[0]["files_changed"] == []
    assert len(ts.recent(2)) == 2


def test_verdict_attaches_to_executing_role_not_reviewer(tmp_path):
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    ts.write(ExecutionRecord(task_id="t1", agent_role="coding_worker", capability="coding_worker", model="qwen/x", provider="x",
                             task_class="feature_coding", cost_usd=0.001).finish("succeeded"))
    ts.write(ExecutionRecord(task_id="t1", agent_role="technical_manager", capability="technical_manager", model="claude-opus-5-5",
                             provider="claude_code", task_class="review", runtime_kind="subscription", cost_source="subscription").finish("succeeded"))
    ts.set_verdict("t1", "retry", 0.2, role="coding_worker")
    rows = {r["agent_role"]: r for r in ts.read_all()}
    assert rows["coding_worker"]["manager_verdict"] == "retry" and rows["technical_manager"]["manager_verdict"] is None
    assert ts.model_stats("coding_worker", "feature_coding")["qwen/x"]["successes"] == 0
