import json
import random
from pathlib import Path

import pytest

from mix_agents.agents.lessons import lessons_block, record_rejection
from mix_agents.eval import EvalTask, run_task
from mix_agents.providers import Message
from mix_agents.routing import Candidate, RetryPolicy, Router
from mix_agents.routing.adaptive import AdaptivePolicy, AdaptiveRanker
from mix_agents.telemetry import ExecutionRecord, TelemetryStore
from tests.conftest import FakeClient, ok_result

CHEAP, PRICEY, NEW = Candidate("cheap/model", "K"), Candidate("pricey/model", "K"), Candidate("new/model", "K")


def seed(ts, model, n_ok, n_bad, cost, task_class="feature_coding", source="eval"):
    for i in range(n_ok + n_bad):
        ok = i < n_ok
        rec = ExecutionRecord(task_id=f"{model}-{i}", agent_role="coding_worker", capability="coding_worker", model=model,
                              provider="x", task_class=task_class, cost_usd=cost, source=source, score=1.0 if ok else 0.0)
        ts.write(rec.finish("succeeded" if ok else "failed"))


def test_ranker_prefers_cheapest_qualified_model():
    ts = TelemetryStore()
    seed(ts, "pricey/model", 10, 0, 0.01)   # reliable but expensive
    seed(ts, "cheap/model", 9, 1, 0.001)    # reliable and cheap -> first
    seed(ts, "new/model", 1, 2, 0.0005)     # cheap but unproven -> last
    rk = AdaptiveRanker(ts, AdaptivePolicy(min_samples=5, threshold=0.8, explore_rate=0.0))
    order = [c.model for c in rk.rank("coding_worker", "feature_coding", [PRICEY, CHEAP, NEW])]
    assert order == ["cheap/model", "pricey/model", "new/model"]
    ex = {x.candidate.model: x for x in rk.explain("coding_worker", "feature_coding", [PRICEY, CHEAP, NEW])}
    assert ex["cheap/model"].qualified and ex["new/model"].n == 3 and not ex["new/model"].qualified


def test_ranker_demotes_model_that_fails_evals_and_reviews():
    ts = TelemetryStore()
    seed(ts, "cheap/model", 3, 5, 0.001)    # p = 4/10 -> not qualified
    seed(ts, "pricey/model", 8, 0, 0.01)
    # a fleet run rejected by the Manager counts as a failure too
    rec = ExecutionRecord(task_id="f1", agent_role="coding_worker", capability="coding_worker", model="cheap/model", provider="x",
                          task_class="feature_coding", cost_usd=0.001)
    ts.write(rec.finish("succeeded")); ts.set_verdict("f1", "retry", 0.3)
    rk = AdaptiveRanker(ts, AdaptivePolicy(min_samples=5, threshold=0.8, explore_rate=0.0))
    assert [c.model for c in rk.rank("coding_worker", "feature_coding", [CHEAP, PRICEY])] == ["pricey/model", "cheap/model"]
    assert ts.model_stats("coding_worker", "feature_coding")["cheap/model"]["successes"] == 3


def test_ranker_falls_back_to_static_without_data_and_explores_deterministically():
    ts = TelemetryStore()
    rk = AdaptiveRanker(ts, AdaptivePolicy(explore_rate=1.0, explore_rate_when_qualified=1.0), rng=random.Random(1))
    assert [c.model for c in rk.rank("coding_worker", "feature_coding", [PRICEY, CHEAP])] == ["pricey/model", "cheap/model"]
    seed(ts, "pricey/model", 6, 0, 0.01)
    order = [c.model for c in rk.rank("coding_worker", "feature_coding", [PRICEY, CHEAP])]
    assert order[0] == "cheap/model"   # explore_rate=1.0: the under-sampled model goes first
    rk0 = AdaptiveRanker(ts, AdaptivePolicy(explore_rate=0.0))
    assert [c.model for c in rk0.rank("coding_worker", "feature_coding", [PRICEY, CHEAP])][0] == "pricey/model"


def test_ranker_uses_capability_stats_when_task_class_is_sparse():
    ts = TelemetryStore()
    seed(ts, "cheap/model", 8, 0, 0.001, task_class="refactor")
    rk = AdaptiveRanker(ts, AdaptivePolicy(min_samples=5, explore_rate=0.0, min_class_samples=3))
    ex = rk.explain("coding_worker", "feature_coding", [PRICEY, CHEAP])
    assert ex[0].candidate.model == "cheap/model" and ex[0].basis == "capability"


def test_router_uses_ranker_order(cmap, guard, sink):
    ts = TelemetryStore()
    seed(ts, "pricey/model", 8, 0, 0.01)
    seed(ts, "cheap/model", 2, 6, 0.001)
    clients = {"cheap/model": FakeClient([ok_result()]), "pricey/model": FakeClient([ok_result(model="pricey/model")])}
    r = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1),
               ranker=AdaptiveRanker(ts, AdaptivePolicy(min_samples=5, explore_rate=0.0)))
    res, _ = r.complete("coding_worker", [Message("user", "x")], task_id="t", task_class="feature_coding")
    assert res.model == "pricey/model" and clients["cheap/model"].requests == []


def test_lessons_from_rejections_reach_the_prompt():
    ts = TelemetryStore()
    assert lessons_block(ts, "coding_worker", "feature_coding") == ""
    for _ in range(3):
        record_rejection(ts, "coding_worker", "feature_coding", "You returned a-b; the spec requires a+b. Run the tests.")
    record_rejection(ts, "coding_worker", "feature_coding", "Missing type hints.")
    block = lessons_block(ts, "coding_worker", "feature_coding", k=1)
    assert "(3x) You returned a-b" in block and "Missing type hints" not in block
    assert lessons_block(ts, "debug_worker", "feature_coding") == ""


def tool_call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def test_eval_harness_scores_hidden_tests_and_records_lessons(cmap, guard):
    ts = TelemetryStore()
    task = EvalTask(id="t_add", capability="coding_worker", task_class="feature_coding", prompt="create add.py with add(a,b)",
                    hidden_tests="from add import add\ndef test_ok(): assert add(1,2)==3\ndef test_neg(): assert add(-1,1)==0\n")
    good = ok_result(content=None, cost=0.001); good.tool_calls = [tool_call("c1", "write_file", {"path": "add.py", "content": "def add(a,b): return a+b\n"})]
    bad = ok_result(content=None, cost=0.001); bad.tool_calls = [tool_call("c1", "write_file", {"path": "add.py", "content": "def add(a,b): return a-b\n"})]
    done = ok_result(content="done", cost=0.001)
    clients = {"cheap/model": FakeClient([good, done, bad, done]), "pricey/model": FakeClient([])}
    r = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    r1 = run_task(r, task, CHEAP, ts)
    assert r1.status == "succeeded" and r1.score == 1.0 and r1.passed == 2
    r2 = run_task(r, task, CHEAP, ts)
    assert r2.status == "failed" and r2.score == 0.0 and r2.failing_tests == ["test_ok", "test_neg"]
    stats = ts.model_stats("coding_worker", "feature_coding")["cheap/model"]
    assert (stats["n"], stats["successes"]) == (2, 1)                  # per-round rows excluded, eval rows counted
    assert "[t_add] hidden tests failed" in lessons_block(ts, "coding_worker", "feature_coding")


def test_eval_harness_treats_hung_tests_as_failure(cmap, guard):
    ts = TelemetryStore()
    task = EvalTask(id="t_hang", capability="coding_worker", task_class="feature_coding", prompt="x",
                    hidden_tests="import time\nwhile True: time.sleep(0.05)\n", test_timeout_s=2)
    done = ok_result(content="done", cost=0.001)
    clients = {"cheap/model": FakeClient([done]), "pricey/model": FakeClient([])}
    r = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    res = run_task(r, task, CHEAP, ts)
    assert res.status == "failed" and res.score == 0.0 and res.failing_tests == ["timeout"]
    assert ts.model_stats("coding_worker", "feature_coding")["cheap/model"]["successes"] == 0


def test_measured_failures_sink_below_unproven_candidates():
    ts = TelemetryStore()
    seed(ts, "pricey/model", 3, 0, 0.01)    # promising, under-sampled
    seed(ts, "cheap/model", 0, 3, 0.001)    # measured failures
    rk = AdaptiveRanker(ts, AdaptivePolicy(min_samples=5, explore_rate=0.0))
    assert [c.model for c in rk.rank("coding_worker", "feature_coding", [CHEAP, PRICEY, NEW])] == ["pricey/model", "new/model", "cheap/model"]


def test_summary_counts_one_run_per_task_not_per_round():
    ts = TelemetryStore()
    for src in ("round", "round", "fleet"):
        ts.write(ExecutionRecord(task_id="t", agent_role="coding_worker", capability="coding_worker", model="m", provider="x",
                                 task_class="c", cost_usd=0.001, source=src).finish("succeeded"))
    assert ts.summary()[0]["runs"] == 1
    assert ts.summary(include_rounds=True)[0]["runs"] == 3


def test_model_skill_on_a_task_class_transfers_across_capability_labels(tmp_path):
    import time
    from mix_agents.routing import Candidate
    from mix_agents.routing.adaptive import AdaptivePolicy, AdaptiveRanker
    from mix_agents.telemetry import ExecutionRecord, TelemetryStore
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    def rec(cap, model, score):
        return ExecutionRecord(task_id="t", agent_id="a", agent_role=cap, capability=cap, model=model, provider="openrouter/H",
                               task_class="design", source="bench", score=score, started_at=time.time(), ended_at=time.time()).finish("succeeded")
    for _ in range(6):
        ts.write(rec("front_desk", "qwen/flash", 0.5))        # measured poor under front_desk
        ts.write(rec("debug_worker", "ds/flash", 1.0))        # measured good on design, but under another capability
    ts.write(rec("front_desk", "ds/flash", 0.0))             # one thin exploratory failure under front_desk must not hide 6 class-level successes
    static = [Candidate("qwen/flash", "K"), Candidate("ds/flash", "K"), Candidate("new/model", "K")]
    ranker = AdaptiveRanker(ts, AdaptivePolicy(min_samples=5, threshold=0.8, explore_rate=0.0, min_class_samples=3))
    ex = ranker.explain("front_desk", "design", static)
    assert [r.candidate.model for r in ex] == ["ds/flash", "new/model", "qwen/flash"]
    assert ex[0].basis == "model_class" and ex[0].n == 7 and ex[0].p_success > 0.7 and ex[2].basis == "task_class" and not ex[2].qualified


def test_exploration_is_rare_when_a_qualified_leader_exists(tmp_path):
    import random, time
    from mix_agents.routing import Candidate
    from mix_agents.routing.adaptive import AdaptivePolicy, AdaptiveRanker
    from mix_agents.telemetry import ExecutionRecord, TelemetryStore
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    for _ in range(8):
        ts.write(ExecutionRecord(task_id="t", agent_id="a", agent_role="front_desk", capability="front_desk", model="ds/flash", provider="o/H",
                                 task_class="explanation", source="bench", score=1.0, started_at=time.time(), ended_at=time.time()).finish("succeeded"))
    static = [Candidate("ds/flash", "K"), Candidate("new/model", "K")]
    pol = AdaptivePolicy(min_samples=5, threshold=0.8, explore_rate=1.0, explore_rate_when_qualified=0.0)
    r = AdaptiveRanker(ts, pol, rng=random.Random(1))
    assert all(r.rank("front_desk", "explanation", static)[0].model == "ds/flash" for _ in range(20))   # never explores past a qualified leader
    for _ in range(3):   # some design evidence, but nobody qualified yet -> full exploration rate applies
        ts.write(ExecutionRecord(task_id="t", agent_id="a", agent_role="front_desk", capability="front_desk", model="ds/flash", provider="o/H",
                                 task_class="design", source="bench", score=1.0, started_at=time.time(), ended_at=time.time()).finish("succeeded"))
    pol2 = AdaptivePolicy(min_samples=5, threshold=0.8, explore_rate=1.0, explore_rate_when_qualified=0.0)
    assert AdaptiveRanker(ts, pol2, rng=random.Random(1)).explain("front_desk", "design", static)[0].explored   # no qualified leader: explores
