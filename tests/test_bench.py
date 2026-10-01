import json
import pytest

from mix_agents.bench.harness import _score_exact, _account
from mix_agents.bench.learn import learn_policy, summarize
from mix_agents.telemetry import ExecutionRecord, TelemetryStore


def test_exact_answer_scoring():
    assert _score_exact("reasoning...\nANSWER: 277050", "277050")[0] == 1.0
    assert _score_exact("ANSWER: 277,050.", "277050")[0] == 1.0
    assert _score_exact("ANSWER: 21/1", "21")[0] == 0.0 and _score_exact("no line", "1")[0] == 0.0


def test_account_counts_screener_rows_but_not_tool_loop_aggregates():
    ts = TelemetryStore()
    # worker tool loop: 2 rounds + 1 aggregate (same task id + role); screener row shares the task id
    for src, role, cost in (("round", "coding_worker", 0.001), ("round", "coding_worker", 0.001), ("fleet", "coding_worker", 0.002), ("fleet", "reviewer", 0.0005)):
        ts.write(ExecutionRecord(task_id="t1", agent_role=role, capability=role, model="m", provider="x", task_class="c", cost_usd=cost, source=src).finish("succeeded"))
    lines, api, nominal, tf, tc = _account(ts, 0)
    assert api == 0.0025 and {l["role"] for l in lines} == {"coding_worker", "reviewer"}


def test_learn_policy_overrides_only_with_evidence_and_margin(tmp_path):
    rp = tmp_path / "r.jsonl"
    rows = []
    def add(task_id, task_class, arm, passed, n=3):
        for i in range(n):
            rows.append({"suite": "s", "task_id": task_id, "category": "coding", "task_class": task_class, "arm": arm, "score": 1.0 if passed else 0.0,
                         "passed": passed, "status": "succeeded", "latency_s": 1, "api_cost_usd": 0.001, "nominal_subscription_usd": 0.1 if "direct" in arm else 0,
                         "tokens_frontier": 1000, "tokens_cheap": 500, "lines": []})
    add("a", "feature_coding", "fleet", True); add("a", "feature_coding", "fable_direct", True)       # no gap -> no override
    add("b", "hard_class", "fleet", False); add("b", "hard_class", "fable_direct", True)              # gap 1.0 -> senior
    add("c", "explanation", "fleet", False); add("c", "explanation", "opus_direct", True)             # Q&A gap -> frontier answers
    add("d", "sparse", "fleet", False, n=1); add("d", "sparse", "fable_direct", True, n=1)            # too little evidence
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    pol = learn_policy(rp, out_path=tmp_path / "learned.yaml", log=lambda *_: None)
    tc = pol["task_classes"]
    assert "prefer_role" not in tc["feature_coding"] and tc["hard_class"]["prefer_role"] == "senior_engineer"
    assert tc["explanation"]["answer_tier"] == "frontier" and "answer_tier" not in tc["sparse"] and "prefer_role" not in tc["sparse"]
    s = summarize(rp)
    assert s["by_category"]["coding|fleet"]["runs"] == 10


def test_rubric_score_penalises_material_errors_only_and_caps():
    from mix_agents.bench.harness import score_rubric
    assert score_rubric({"items": [1, 1, 1, 1, 1]}, 5)[0] == 1.0
    s, d = score_rubric({"items": [1, 1, 1, 1, 1], "errors": [{"text": "ADD COLUMN rewrites the table", "severity": "material"},
                                                             {"text": "GIL introduced in 1992", "severity": "minor"}]}, 5)
    assert s == 0.8 and "material=1" in d and "minor=1" in d
    assert score_rubric({"items": [1, 1, 1, 1, 1], "errors": ["a", "b", "c", "d"]}, 5)[0] == pytest.approx(0.6)   # capped at 0.4
    assert score_rubric({"items": [1, 0], "errors": [{"text": "x", "severity": "minor"}] * 3}, 2)[0] == 0.5          # minor costs nothing
    assert score_rubric({"items": [1]}, 3)[0] == pytest.approx(1 / 3)                                                # short lists padded


def test_set_score_targets_latest_row_of_role_and_feeds_ranking(tmp_path):
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    def rec(role, model, src="bench", status="succeeded"):
        return ExecutionRecord(task_id="bench-design_x", agent_role=role, capability=role, model=model, provider="openrouter/H",
                               task_class="design", source=src).finish(status)
    ts.write(rec("front_desk", "qwen/a")); ts.write(rec("reviewer", "ds/b")); ts.write(rec("front_desk", "qwen/a"))
    ts.set_score("bench-design_x", 0.4, role="front_desk")
    rows = ts.read_all()
    assert [r["score"] for r in rows] == [None, None, 0.4]                 # latest front_desk row only
    st = ts.model_stats("front_desk")
    assert st["qwen/a"]["n"] == 2 and st["qwen/a"]["successes"] == 1          # scored 0.4 counts as a failure; unscored as success


def test_excluded_runs_do_not_drive_policy(tmp_path, monkeypatch):
    from mix_agents.bench import learn as L
    notes = tmp_path / "notes.yaml"
    notes.write_text("notes:\n  - {suite: s, task_id: math_x, arm: fleet, exclude_from_learning: true, note: harness bug}\n")
    monkeypatch.setattr(L, "NOTES_PATH", notes)
    rp = tmp_path / "r.jsonl"
    base = {"suite": "s", "category": "maths", "task_class": "maths_reasoning", "score": 1.0, "passed": True, "status": "succeeded",
            "latency_s": 1.0, "api_cost_usd": 0.0, "nominal_subscription_usd": 0.0, "tokens_frontier": 0, "tokens_cheap": 0}
    rows = [dict(base, task_id="math_x", arm="fleet", score=0.0, passed=False), dict(base, task_id="math_y", arm="fleet"), dict(base, task_id="math_z", arm="fleet")]
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    s = L.summarize(rp)
    assert s["excluded_runs"] == 1 and s["by_task_class"]["maths_reasoning|fleet"]["pass_rate"] == 1.0
    assert L.summarize(rp, exclude_noted=False)["by_task_class"]["maths_reasoning|fleet"]["runs"] == 3


def test_learner_compares_only_same_scorer_rubric_runs(tmp_path):
    from mix_agents.bench import learn as L
    rp = tmp_path / "r.jsonl"
    base = {"suite": "s", "category": "design", "task_class": "design", "status": "succeeded", "latency_s": 1.0, "api_cost_usd": 0.0,
            "nominal_subscription_usd": 0.0, "tokens_frontier": 0, "tokens_cheap": 0}
    rows = [dict(base, task_id="d1", arm="fleet", score=1.0, passed=True),                                   # old coverage-only scorer
            dict(base, task_id="d2", arm="fleet", score=0.4, passed=False, scorer="coverage-errors-v2"),
            dict(base, task_id="d3", arm="fable_direct", score=1.0, passed=True, scorer="coverage-errors-v2")]
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    s = L.summarize(rp)
    assert s["by_category"]["design|fleet"]["runs"] == 1 and s["by_category"]["design|fleet"]["pass_rate"] == 0.0 and s["excluded_runs"] == 1
    assert L.summarize(rp, exclude_noted=False)["by_category"]["design|fleet"]["runs"] == 2   # tables still show everything


def test_answer_tier_is_learned_from_the_cheap_path_with_hysteresis(tmp_path):
    from mix_agents.bench import learn as L
    rp = tmp_path / "r.jsonl"; out = tmp_path / "policy.yaml"
    base = {"suite": "s", "category": "design", "task_class": "design", "status": "succeeded", "latency_s": 1.0, "api_cost_usd": 0.0,
            "nominal_subscription_usd": 0.0, "tokens_cheap": 0, "scorer": "coverage-material-v3"}
    rows = [dict(base, task_id=f"d{i}", arm="opus_direct", score=1.0, passed=True, tokens_frontier=5000) for i in range(4)]
    rows += [dict(base, task_id=f"d{i}", arm="fleet", score=0.4, passed=False, tokens_frontier=0, tier="cheap") for i in range(4)]
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    pol = L.learn_policy(rp, out, log=lambda *_: None)
    assert pol["task_classes"]["design"]["answer_tier"] == "frontier" and pol["task_classes"]["design"]["cheap_path_runs"] == 4
    # frontier-routed fleet passes must NOT count as cheap-path evidence (this is the oscillation that was observed)
    rows += [dict(base, task_id=f"f{i}", arm="fleet", score=1.0, passed=True, tokens_frontier=6000, nominal_subscription_usd=0.1, tier="frontier") for i in range(6)]
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    pol = L.learn_policy(rp, out, log=lambda *_: None)
    assert pol["task_classes"]["design"]["answer_tier"] == "frontier" and pol["task_classes"]["design"]["cheap_path_runs"] == 4
    # the cheap path improving to a 0.2 gap is not enough to flip back (hysteresis needs <= 0.15); 0.1 is
    rows += [dict(base, task_id=f"c{i}", arm="fleet", score=1.0, passed=True, tokens_frontier=0, tier="cheap") for i in range(12)]
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    pol = L.learn_policy(rp, out, log=lambda *_: None)            # cheap 12/16 = 0.75, gap 0.25 -> stays frontier
    assert pol["task_classes"]["design"]["answer_tier"] == "frontier"
    rows += [dict(base, task_id=f"e{i}", arm="fleet", score=1.0, passed=True, tokens_frontier=0, tier="cheap") for i in range(14)]
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    pol = L.learn_policy(rp, out, log=lambda *_: None)            # cheap 26/30 = 0.867, gap 0.133 -> flips back to cheap
    assert pol["task_classes"]["design"]["answer_tier"] == "cheap"


def test_exact_answer_ignores_markdown_emphasis():
    assert _score_exact("so **ANSWER: 49**", "49")[0] == 1.0
    assert _score_exact("ANSWER: `1,334,961`", "1334961")[0] == 1.0
    assert _score_exact("ANSWER: 50", "49")[0] == 0.0
