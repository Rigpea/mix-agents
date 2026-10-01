import pytest

from mix_agents.budgets import BudgetExceeded
from mix_agents.providers import Message, ProviderUnavailable
from mix_agents.providers.base import ProviderCreditExhausted
from mix_agents.routing import NoEligibleCandidate, Router
from tests.conftest import FakeClient, ok_result

MSG = [Message("user", "hello")]


def build(cmap, guard, sink, clients: dict[str, FakeClient], keys=("KEY_A", "KEY_B")) -> Router:
    from mix_agents.routing import RetryPolicy
    return Router(cmap, guard, sink, client_factory=lambda c: clients[c.model], has_key=lambda k: k in keys,
                  retry=RetryPolicy(max_attempts=1))  # retry behaviour is covered in test_scheduler_and_retry.py


def test_uses_first_candidate_and_records_everything(cmap, guard, sink):
    clients = {"cheap/model": FakeClient([ok_result()]), "pricey/model": FakeClient([])}
    res, rec = build(cmap, guard, sink, clients).complete("coding_worker", MSG, task_id="t1", task_class="feature")
    assert res.content == "OK" and rec.final_status == "succeeded"
    assert rec.provider == "openrouter/FakeHost" and rec.cost_source == "gateway"
    assert guard.status()["spent_usd"] == pytest.approx(0.001)
    assert guard.status()["reserved_usd"] == 0
    assert sink.read_all()[-1]["final_status"] == "succeeded"
    assert clients["cheap/model"].requests[0].max_tokens == 100  # defaults applied


def test_falls_through_on_provider_error(cmap, guard, sink):
    clients = {"cheap/model": FakeClient([ProviderUnavailable("down")]),
               "pricey/model": FakeClient([ok_result(model="pricey/model", cost=0.01)])}
    res, rec = build(cmap, guard, sink, clients).complete("coding_worker", MSG, task_id="t1", task_class="feature")
    assert res.model == "pricey/model" and rec.retries == 1
    statuses = [r["final_status"] for r in sink.read_all()]
    assert statuses == ["failed", "succeeded"]
    assert guard.status()["reserved_usd"] == 0  # failed attempt released its reservation


def test_skips_candidates_without_keys(cmap, guard, sink):
    clients = {"cheap/model": FakeClient([]), "pricey/model": FakeClient([ok_result(model="pricey/model", cost=0.01)])}
    res, _ = build(cmap, guard, sink, clients, keys=("KEY_B",)).complete("coding_worker", MSG, task_id="t1", task_class="x")
    assert res.model == "pricey/model"


def test_budget_block_is_final_not_fallthrough(cmap, guard, sink):
    clients = {"cheap/model": FakeClient([ok_result()]), "pricey/model": FakeClient([ok_result()])}
    big = [Message("user", "x" * 4_000_000)]  # ~1.1M tokens -> cheap est $0.11 ok, but per-task cap $0.25 blocks pricey? cheap passes
    router = build(cmap, guard, sink, clients)
    # make project cap tiny so the very first candidate is blocked
    guard.hard_cap = 0.0001
    with pytest.raises(BudgetExceeded):
        router.complete("coding_worker", big, task_id="t1", task_class="x")
    assert sink.read_all()[-1]["final_status"] == "budget_blocked"
    assert clients["cheap/model"].requests == []  # nothing was sent


def test_gateway_cap_402_is_final(cmap, guard, sink):
    clients = {"cheap/model": FakeClient([ProviderCreditExhausted("402")]), "pricey/model": FakeClient([ok_result()])}
    with pytest.raises(ProviderCreditExhausted):
        build(cmap, guard, sink, clients).complete("coding_worker", MSG, task_id="t1", task_class="x")
    assert clients["pricey/model"].requests == []


def test_unpriced_model_is_skipped_fail_closed(cmap, guard, sink):
    clients = {"mystery/model": FakeClient([ok_result()]), "cheap/model": FakeClient([ok_result()])}
    res, _ = build(cmap, guard, sink, clients).complete("unpriced_worker", MSG, task_id="t1", task_class="x")
    assert res.model == "cheap/model"
    assert clients["mystery/model"].requests == []


def test_unknown_capability(cmap, guard, sink):
    with pytest.raises(NoEligibleCandidate):
        build(cmap, guard, sink, {}).complete("nope", MSG, task_id="t", task_class="x")
