import time

from mix_agents.state import RuntimeAvailability, Task, TaskStore


def test_task_roundtrip_and_queue_order():
    s = TaskStore()
    a = s.add(Task(title="a", task_class="feature_coding", required_role="coding_worker", spec={"x": 1}))
    time.sleep(0.001)
    b = s.add(Task(title="b", task_class="bug", required_role="debug_worker"))
    assert s.get(a.id).spec == {"x": 1}
    assert [t.id for t in s.list(status="queued")] == [a.id, b.id]
    assert s.next_runnable({"debug_worker"}).id == b.id
    a.status, a.result = "succeeded", {"ok": True}
    s.update(a)
    assert s.get(a.id).status == "succeeded" and s.get(a.id).result == {"ok": True}
    assert s.next_runnable({"coding_worker"}) is None


def test_runtime_limit_with_reset_timestamp_reactivates_exactly():
    s = TaskStore()
    av = RuntimeAvailability(s)
    now = time.time()
    rs = av.mark_limited("claude_code:opus", resets_at=now + 100, limit_type="five_hour", reason="rate_limit rejected")
    assert not av.available("claude_code:opus", now=now + 99)
    assert av.seconds_until_available("claude_code:opus", now=now + 50) == 50
    assert "usage resets at" in rs.human()
    assert av.available("claude_code:opus", now=now + 100)
    assert s.runtime("claude_code:opus").status == "available"


def test_runtime_limit_without_reset_is_unknown_not_guessed():
    s = TaskStore()
    av = RuntimeAvailability(s)
    rs = av.mark_limited("claude_code:fable", resets_at=None, limit_type=None, reason="limit without timestamp")
    assert rs.status == "unknown_reset"
    assert not av.available("claude_code:fable")
    assert av.seconds_until_available("claude_code:fable") is None
    assert "could not be determined" in rs.human()


def test_waiting_runtime_tasks_become_runnable_when_role_returns():
    s = TaskStore()
    t = s.add(Task(title="arch", task_class="architecture", required_role="ceo"))
    t.status, t.blocked_on_runtime = "waiting_runtime", "claude_code:fable"
    s.update(t)
    assert s.next_runnable({"coding_worker"}) is None
    assert s.next_runnable({"ceo"}).id == t.id
