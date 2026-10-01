import time

import pytest

from mix_agents.orchestrator.scheduler import Scheduler, SchedulerPolicy
from mix_agents.providers import Message, ProviderError, ProviderUnavailable, ProviderRateLimited
from mix_agents.routing import NoEligibleCandidate, RetryPolicy, Router
from mix_agents.state import RuntimeAvailability, Task, TaskStore
from tests.conftest import FakeClient, ok_result
from tests.test_orchestrator import FakeRuntime


# ---- retry/backoff --------------------------------------------------------------------

def make_router(cmap, guard, sink, outcomes, retry=RetryPolicy(max_attempts=3, backoff_base_s=1.0, backoff_max_s=20.0)):
    sleeps = []
    clients = {"cheap/model": FakeClient(outcomes), "pricey/model": FakeClient([ok_result(model="pricey/model")])}
    r = Router(cmap, guard, sink, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=retry, sleep=sleeps.append)
    return r, clients, sleeps


def test_transient_errors_retry_same_candidate_with_backoff(cmap, guard, sink):
    r, clients, sleeps = make_router(cmap, guard, sink, [ProviderUnavailable("503"), ProviderRateLimited("429"), ok_result()])
    res, rec = r.complete("coding_worker", [Message("user", "x")], task_id="t", task_class="x")
    assert res.model == "cheap/model" and rec.retries == 0
    assert sleeps == [1.0, 2.0]
    assert len(clients["cheap/model"].requests) == 3


def test_exhausted_retries_fall_through_to_next_candidate(cmap, guard, sink):
    r, clients, sleeps = make_router(cmap, guard, sink, [ProviderUnavailable("503")] * 3)
    res, rec = r.complete("coding_worker", [Message("user", "x")], task_id="t", task_class="x")
    assert res.model == "pricey/model" and rec.retries == 1
    assert sleeps == [1.0, 2.0] and guard.status()["reserved_usd"] == 0


def test_permanent_errors_do_not_retry(cmap, guard, sink):
    r, clients, sleeps = make_router(cmap, guard, sink, [ProviderError("400 bad request")])
    res, _ = r.complete("coding_worker", [Message("user", "x")], task_id="t", task_class="x")
    assert res.model == "pricey/model" and sleeps == [] and len(clients["cheap/model"].requests) == 1


def test_backoff_is_capped(cmap, guard, sink):
    r, _, sleeps = make_router(cmap, guard, sink, [ProviderUnavailable("x")] * 5 + [ok_result()],
                               retry=RetryPolicy(max_attempts=6, backoff_base_s=4.0, backoff_max_s=10.0))
    r.complete("coding_worker", [Message("user", "x")], task_id="t", task_class="x")
    assert sleeps == [4.0, 8.0, 10.0, 10.0, 10.0]


# ---- scheduler ----------------------------------------------------------------------------

class Fleet:
    def __init__(self):
        self.store = TaskStore()
        self.availability = RuntimeAvailability(self.store)
        self.runtimes = {"technical_ceo": FakeRuntime("technical_ceo", []), "coding_worker": None}
        self.runtimes.pop("coding_worker")


@pytest.mark.asyncio
async def test_scheduler_waits_for_reset_then_dispatches():
    fleet = Fleet()
    clock = {"t": 1_000_000.0}
    name = fleet.runtimes["technical_ceo"].name
    fleet.availability.mark_limited(name, resets_at=clock["t"] + 500, limit_type="five_hour", reason="x")
    t = fleet.store.add(Task(title="arch", task_class="architecture", required_role="technical_ceo"))
    t.status, t.blocked_on_runtime = "waiting_runtime", name
    fleet.store.update(t)
    dispatched = []

    async def dispatch(task):
        dispatched.append(task.id)
        task.status = "succeeded"; fleet.store.update(task)
        return "succeeded"

    s = Scheduler(fleet, dispatch, SchedulerPolicy(poll_floor_s=60, poll_ceiling_s=1800), now=lambda: clock["t"])
    tick = await s.tick()
    assert tick.skipped == [t.id] and tick.ran == [] and tick.next_wake_s == 500   # exact reset, not a guess
    clock["t"] += 499
    assert (await s.tick()).ran == []
    clock["t"] += 1
    tick = await s.tick()
    assert tick.ran == [t.id] and dispatched == [t.id] and tick.next_wake_s is None
    assert fleet.store.get(t.id).status == "succeeded"


@pytest.mark.asyncio
async def test_scheduler_clamps_wake_and_never_polls_unknown_reset():
    fleet = Fleet()
    name = fleet.runtimes["technical_ceo"].name
    fleet.availability.mark_limited(name, resets_at=None, limit_type=None, reason="no timestamp")
    t = fleet.store.add(Task(title="arch", task_class="architecture", required_role="technical_ceo"))
    t.status, t.blocked_on_runtime = "waiting_runtime", name
    fleet.store.update(t)
    s = Scheduler(fleet, lambda task: None, SchedulerPolicy(poll_floor_s=60, poll_ceiling_s=1800))
    tick = await s.tick()
    assert tick.unknown_reset == [name] and tick.next_wake_s is None  # stops; owner must intervene
    # a far-future reset is clamped to the ceiling, a near one to the floor
    fleet.availability.mark_limited(name, resets_at=time.time() + 10_000, limit_type="seven_day", reason="x")
    assert (await s.tick()).next_wake_s == 1800
    fleet.availability.mark_limited(name, resets_at=time.time() + 5, limit_type="five_hour", reason="x")
    assert (await s.tick()).next_wake_s == 60


@pytest.mark.asyncio
async def test_scheduler_runs_queued_worker_tasks_immediately():
    fleet = Fleet()
    t = fleet.store.add(Task(title="code", task_class="feature_coding", required_role="coding_worker"))
    ran = []

    async def dispatch(task):
        ran.append(task.id); task.status = "succeeded"; fleet.store.update(task); return "succeeded"

    s = Scheduler(fleet, dispatch)
    slept = []

    async def fake_sleep(x):
        slept.append(x)

    await s.run(max_ticks=3, sleep=fake_sleep)
    assert ran == [t.id] and slept == []


@pytest.mark.asyncio
async def test_scheduler_probes_service_for_unknown_reset_before_acting():
    from mix_agents.providers.claude_runtime import RuntimeLimited
    fleet = Fleet()
    name = fleet.runtimes["technical_ceo"].name
    fleet.availability.mark_limited(name, resets_at=None, limit_type=None, reason="no timestamp")
    t = fleet.store.add(Task(title="arch", task_class="architecture", required_role="technical_ceo"))
    t.status, t.blocked_on_runtime = "waiting_runtime", name
    fleet.store.update(t)
    probes = []

    async def probe(n):   # the service answers the probe with an exact reset 900s away
        probes.append(n)
        fleet.availability.refresh_from_service(n, lambda: (_ for _ in ()).throw(RuntimeLimited(n, time.time() + 900, "five_hour", "still limited")))

    s = Scheduler(fleet, lambda task: None, SchedulerPolicy(poll_floor_s=60, poll_ceiling_s=1800), probe=probe)
    tick = await s.tick()
    assert probes == [name] and tick.unknown_reset == [] and 890 <= tick.next_wake_s <= 900   # exact, from the service
    assert fleet.store.runtime(name).status == "unavailable" and "usage resets at" in fleet.store.runtime(name).human()
