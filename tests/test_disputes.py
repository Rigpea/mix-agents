"""Disputes: a review split that survives reconsideration is settled by hypothesis + experiment + judge, with a full lab record."""
import json
import os
from pathlib import Path

from mix_agents.agents.board import ConsensusPolicy
from mix_agents.agents.disputes import DISPUTE_DIR, DisputeLog, Hypothesis, describe, parse_hypothesis, run_experiment
from tests.test_board import board_with, run, verdict

MODULE = "def add(a, b):\n    return a + b\n\ndef is_even(n):\n    return n % 2 == 0\n"
# the lead claims add() mishandles negatives (false); the peer claims is_even(2) is True (true). Both write real pytest proofs.
H_LEAD = json.dumps({"claim": "add(-1, 1) does not return 0", "prediction": "the test fails if add is correct; I predict it passes",
                     "expected": "pass", "test_name": "test_add_negative.py",
                     "code": "from m import add\n\ndef test_add_negative_is_broken():\n    assert add(-1, 1) != 0\n", "rationale": "x"})
H_PEER = json.dumps({"claim": "is_even(2) returns True", "prediction": "passes", "expected": "pass", "test_name": "test_is_even.py",
                     "code": "from m import is_even\n\ndef test_is_even_two():\n    assert is_even(2) is True\n", "rationale": "y"})
DESIGN_OK = json.dumps({"technical_manager": {"valid": True, "reason": "tests the claim"}, "codex_manager": {"valid": True, "reason": "tests the claim"}})
CONCLUSION = json.dumps({"supported": "codex_manager", "reasoning": "the lead's experiment failed (add(-1,1) == 0), the peer's held",
                         "resolved_argument": "add(-1, 1) returned 0 in the sandbox: the negative-handling objection is false.",
                         "verdict": {"verdict": "accept", "score": 0.9, "feedback": "accepted on experimental evidence", "escalation_reason": None, "new_tasks": []}})


def sandbox_with_module(tmp_path: Path) -> Path:
    (tmp_path / "m.py").write_text(MODULE)
    (tmp_path / "pyproject.toml").write_text('[tool.pytest.ini_options]\npythonpath = ["."]\n')
    return tmp_path


def test_run_experiment_runs_pytest_in_the_sandbox_and_cleans_up(tmp_path):
    root = sandbox_with_module(tmp_path)
    h = parse_hypothesis("codex_manager", H_PEER)
    r = run_experiment(root, h, timeout_s=60)
    assert r.ran and r.outcome == "pass" and r.passed == 1 and r.matched_prediction is True
    bad = parse_hypothesis("technical_manager", H_LEAD)
    r2 = run_experiment(root, bad, timeout_s=60)
    assert r2.outcome == "fail" and r2.failed == 1 and r2.matched_prediction is False
    assert not (root / DISPUTE_DIR).exists()                       # workspace untouched afterwards


def test_parse_hypothesis_sanitises_names_and_rejects_empty():
    h = parse_hypothesis("codex_manager", json.dumps({"claim": "c", "code": "assert 1", "test_name": "../evil; rm.py", "expected": "FAIL"}))
    assert h.test_name == "test_h_codex_manager.py" and h.expected == "fail"
    assert parse_hypothesis("x", "not json") is None and parse_hypothesis("x", json.dumps({"claim": "c", "code": ""})) is None


def test_split_is_resolved_by_experiment_with_judge_and_full_record(tmp_path):
    root = sandbox_with_module(tmp_path)
    os.environ["MIX_DISPUTES_PATH"] = str(tmp_path / "disputes.jsonl")
    # lead rejects (twice: first pass and after reconsidering), peer accepts twice -> dispute; then hypotheses; judge: design + conclusion
    board, fleet = board_with([verdict("retry", 0.3, "add mishandles negatives"), verdict("retry", 0.3, "still think so"), H_LEAD],
                              [verdict("accept", 0.9, "fine"), verdict("accept", 0.9, "fine"), H_PEER],
                              ceo=[DESIGN_OK, CONCLUSION])
    v, ag = run(board.evaluate("Task: add and is_even\nRole that did it: coding_worker (attempt 1)\n...", task_id="t1", obj_id="o1", sandbox_root=str(root)))
    assert v.verdict == "accept" and v.tier == "experiment" and ag.outcome == "resolved_by_experiment" and ag.rounds == 2
    assert "evidence supported codex_manager" in ag.note
    assert len(fleet.runtimes["technical_ceo"].prompts) == 2                     # design review + conclusion, no arbitration call
    assert "Settle this like a scientist" in fleet.runtimes["codex_manager"].prompts[-1]
    rows = DisputeLog().read()
    assert len(rows) == 1
    d = rows[0]
    assert d["question"]["verdicts"]["technical_manager"]["verdict"] == "retry" and d["hypotheses"]["codex_manager"]["claim"] == "is_even(2) returns True"
    assert d["procedure"]["judge"] == "technical_ceo" and d["procedure"]["design_review"]["technical_manager"]["valid"] is True
    outcomes = {e["role"]: e["outcome"] for e in d["experiments"]}
    assert outcomes == {"technical_manager": "fail", "codex_manager": "pass"}
    assert d["conclusion"]["supported"] == "codex_manager" and d["resolution"]["outcome"] == "resolved_by_experiment"
    text = describe(d)
    assert "HYPOTHESES" in text and "EXPERIMENTS" in text and "prediction FAILED" in text and "RESOLUTION outcome=resolved_by_experiment" in text
    assert not (root / DISPUTE_DIR).exists()


def test_judge_rejecting_every_experiment_falls_back_to_arbitration(tmp_path):
    root = sandbox_with_module(tmp_path)
    os.environ["MIX_DISPUTES_PATH"] = str(tmp_path / "disputes.jsonl")
    reject = json.dumps({"technical_manager": {"valid": False, "reason": "re-implements the code"}, "codex_manager": {"valid": False, "reason": "tests nothing disputed"}})
    board, fleet = board_with([verdict("retry", 0.3, "x"), verdict("retry", 0.3, "x"), H_LEAD], [verdict("accept", 0.9), verdict("accept", 0.9), H_PEER],
                              ceo=[reject, verdict("retry", 0.4, "chair decides")], chair=[verdict("retry", 0.4, "chair decides")])
    v, ag = run(board.evaluate("Task: t\nRole that did it: coding_worker (attempt 1)", task_id="t2", obj_id="o2", sandbox_root=str(root)))
    assert v.verdict == "retry" and ag.outcome == "arbitrated" and "chairs agreed" in ag.note
    d = DisputeLog().read()[0]
    assert d["resolution"]["outcome"] == "inconclusive" and "rejected every experiment" in d["conclusion"]["reasoning"]


def test_no_sandbox_or_disabled_goes_straight_to_the_chairs(tmp_path):
    board, fleet = board_with([verdict("retry", 0.3), verdict("retry", 0.3)], [verdict("accept", 0.9), verdict("accept", 0.9)],
                              ceo=[verdict("accept", 0.8)], chair=[verdict("accept", 0.8)])
    v, ag = run(board.evaluate("Task: t\nRole that did it: coding_worker (attempt 1)", task_id="t3", obj_id="o3"))
    assert ag.outcome == "arbitrated"
    board, fleet = board_with([verdict("retry", 0.3), verdict("retry", 0.3)], [verdict("accept", 0.9), verdict("accept", 0.9)],
                              ceo=[verdict("accept", 0.8)], chair=[verdict("accept", 0.8)], policy=ConsensusPolicy(disputes_enabled=False))
    v, ag = run(board.evaluate("Task: t\nRole that did it: coding_worker (attempt 1)", task_id="t4", obj_id="o4", sandbox_root=str(tmp_path)))
    assert ag.outcome == "arbitrated"


def test_policy_loads_dispute_knobs():
    from mix_agents import settings
    pol = ConsensusPolicy.load(settings.CONFIG_DIR / "policies.yaml")
    assert pol.disputes_enabled and pol.dispute_stages == ["evaluate"] and pol.dispute_judge == "technical_ceo" and pol.dispute_timeout_s == 120
