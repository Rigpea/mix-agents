import pytest

from mix_agents.budgets import BudgetExceeded, UnknownPrice


def test_estimate_is_worst_case(prices):
    # 1000 in @ $0.10/M + 100 out @ $0.50/M
    assert prices.estimate("cheap/model", 1000, 100) == pytest.approx((1000 * 0.10 + 100 * 0.50) / 1e6)


def test_unknown_model_fails_closed(prices):
    with pytest.raises(UnknownPrice):
        prices.estimate("nope/model", 1, 1)


def test_reserve_record_updates_ledger(guard):
    rid = guard.reserve(task_id="t1", model="cheap/model", input_tokens=1000, max_output_tokens=100)
    assert guard.status()["reserved_usd"] > 0
    guard.record(rid, task_id="t1", model="cheap/model", provider="fake", input_tokens=900, cached_tokens=0,
                 output_tokens=50, cost_usd=0.0004, latency_s=0.1)
    s = guard.status()
    assert s["spent_usd"] == pytest.approx(0.0004)
    assert s["reserved_usd"] == 0
    assert guard.spent_for_task("t1") == pytest.approx(0.0004)


def test_per_task_cap_blocks(guard):
    # pricey: 100k in = $0.20, 10k out = $0.10 -> $0.30 > per-task $0.25
    with pytest.raises(BudgetExceeded) as e:
        guard.reserve(task_id="t1", model="pricey/model", input_tokens=100_000, max_output_tokens=10_000)
    assert "task t1" in str(e.value)


def test_project_cap_counts_spent_plus_reserved(guard):
    # four tasks each reserving $0.24 -> $0.96 reserved; a fifth $0.24 exceeds the $1.00 project cap
    rids = [guard.reserve(task_id=f"t{i}", model="pricey/model", input_tokens=100_000, max_output_tokens=4_000)
            for i in range(4)]
    with pytest.raises(BudgetExceeded) as e:
        guard.reserve(task_id="t9", model="pricey/model", input_tokens=100_000, max_output_tokens=4_000)
    assert "project" in str(e.value)
    for r in rids:
        guard.release(r)
    assert guard.status()["reserved_usd"] == 0


def test_record_without_gateway_cost_uses_estimate(guard):
    rid = guard.reserve(task_id="t1", model="cheap/model", input_tokens=1000, max_output_tokens=100)
    guard.record(rid, task_id="t1", model="cheap/model", provider="fake", input_tokens=1000, cached_tokens=0,
                 output_tokens=100, cost_usd=None, latency_s=0.1)
    rows = guard._read_ledger()
    assert rows[-1]["cost_source"] == "estimate"
    assert rows[-1]["cost_usd"] == pytest.approx(prices_est := (1000 * 0.10 + 100 * 0.50) / 1e6)


def test_per_task_cap_override_raises_one_task_only(guard):
    """A department floor raises the per-task cap for that task id; other tasks keep the global cap."""
    guard.per_task_cap = 0.10
    guard.set_task_cap("design-1", 1.00)
    assert guard.task_cap("design-1") == 1.00 and guard.task_cap("other") == 0.10
    big_in = int(0.5e6)   # ~$0.50 of input at $1/M
    guard.prices._p["m"] = type(guard.prices.get(next(iter(guard.prices._p))))(1.0, 1.0)
    rid = guard.reserve(task_id="design-1", model="m", input_tokens=big_in, max_output_tokens=10)
    guard.release(rid)
    import pytest as _pt
    from mix_agents.budgets import BudgetExceeded
    with _pt.raises(BudgetExceeded):
        guard.reserve(task_id="other", model="m", input_tokens=big_in, max_output_tokens=10)
    guard.set_task_cap("design-1", None)
    assert guard.task_cap("design-1") == 0.10
