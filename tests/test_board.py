"""The board: Claude + Codex seats deciding together (plan, evaluate, sign-off, answers) and the degraded modes."""
import asyncio
import json
import time

import pytest

from mix_agents.agents.board import Agreement, Board, ConsensusPolicy, runtime_call
from mix_agents.agents.manager import Plan, Verdict
from mix_agents.departments import load_department
from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.providers.claude_runtime import RuntimeLimited
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore
from tests.test_manager_loop import PLAN, fleet_with, policy, run_objective, verdict  # noqa: F401  (policy: pytest fixture)
from tests.test_orchestrator import FakeRuntime


class CodexFake(FakeRuntime):
    provider = "codex"

    def __init__(self, role, outcomes, model="gpt-6.1-sol"):
        from mix_agents.providers.claude_runtime import ClaudeRuntime
        ClaudeRuntime.__init__(self, role, model=model, query_fn=lambda p, o: None)   # FakeRuntime's init has no model parameter
        self.outcomes, self.prompts = list(outcomes), []
        self.name = f"codex:{model}"


PLAN_B = json.dumps({"tasks": [
    {"key": "u1", "title": "write add with tests", "task_class": "feature_coding", "required_role": "coding_worker",
     "prompt": "write add(a,b) and a test", "acceptance_criteria": ["1+2==3"], "depends_on": []}]})


def agree(guidance=""):
    return json.dumps({"agree": True, "objections": [], "guidance": guidance})


def disagree(tasks, *objections):
    return json.dumps({"agree": False, "objections": list(objections), "tasks": json.loads(tasks)["tasks"]})


def board_with(manager, codex, ceo=(), chair=(), policy=None, store=None):
    store = store or TaskStore()
    runtimes = {"technical_manager": FakeRuntime("technical_manager", list(manager))}
    if codex is not None:
        runtimes["codex_manager"] = CodexFake("codex_manager", list(codex))
    if ceo:
        runtimes["technical_ceo"] = FakeRuntime("technical_ceo", list(ceo))
    if chair:
        runtimes["codex_chair"] = CodexFake("codex_chair", list(chair), model="gpt-6-astra")
    fleet = FleetContext(router=None, store=store, availability=RuntimeAvailability(store), telemetry=TelemetryStore(), runtimes=runtimes)
    dept = load_department("engineering")
    return Board(fleet, policy or ConsensusPolicy(), dept, runtime_call(fleet, dept)), fleet


def run(coro):
    return asyncio.run(coro)


# ---- plan ------------------------------------------------------------------------------------------------------------
def test_plan_unanimous_when_peer_agrees_first_round_and_guidance_is_applied():
    board, fleet = board_with([PLAN], [PLAN_B, agree("keep functions pure")])
    plan, ag = run(board.decide_plan("build add", None, 8, task_id="o1", obj_id="o1"))
    assert [t["key"] for t in plan.tasks] == ["t1", "t2"]                 # the lead's plan stood
    assert ag.outcome == "unanimous" and ag.rounds == 1 and ag.seats == ["technical_manager", "codex_manager"]
    assert all("Board guidance" in t["prompt"] and "keep functions pure" in t["prompt"] for t in plan.tasks)
    rows = fleet.telemetry._rows("SELECT * FROM executions WHERE runtime_kind='board'")
    assert len(rows) == 1 and rows[0]["manager_verdict"] == "unanimous" and rows[0]["task_class"] == "plan"
    assert board.codex_turns["o1"] == 2                                     # decompose + reconcile


def test_plan_alternates_then_lead_accepts_peer_revision():
    # round 1: peer disagrees with the lead's plan and proposes PLAN_B; round 2: the lead agrees to PLAN_B
    board, _ = board_with([PLAN, agree()], [PLAN_B, disagree(PLAN_B, "two tasks for one function is overhead")])
    plan, ag = run(board.decide_plan("build add", None, 8, task_id="o2", obj_id="o2"))
    assert [t["key"] for t in plan.tasks] == ["u1"] and ag.outcome == "unanimous" and ag.rounds == 2


def test_plan_arbitrated_by_chairs_when_managers_keep_disagreeing():
    board, _ = board_with([PLAN, disagree(PLAN, "tests must be separate")], [PLAN_B, disagree(PLAN_B, "overhead")],
                          ceo=[json.dumps({"choice": "B"})], chair=[json.dumps({"choice": "B"})])
    plan, ag = run(board.decide_plan("build add", None, 8, task_id="o3", obj_id="o3"))
    assert ag.outcome == "arbitrated" and ag.rounds == 2 and "chairs agreed" in ag.note
    assert [t["key"] for t in plan.tasks] == ["u1"]


def test_plan_chairs_split_tie_breaker_decides():
    board, _ = board_with([PLAN, disagree(PLAN, "x")], [PLAN_B, disagree(PLAN_B, "y")],
                          ceo=[json.dumps({"choice": "A"})], chair=[json.dumps({"choice": "B"})])
    plan, ag = run(board.decide_plan("build add", None, 8, task_id="o4", obj_id="o4"))
    assert ag.outcome == "arbitrated" and "technical_ceo decided" in ag.note and [t["key"] for t in plan.tasks] == ["t1", "t2"]


def test_plan_without_chairs_keeps_the_leads_plan():
    board, _ = board_with([PLAN, disagree(PLAN, "x")], [PLAN_B, disagree(PLAN_B, "y")])
    plan, ag = run(board.decide_plan("build add", None, 8, task_id="o5", obj_id="o5"))
    assert ag.outcome == "arbitrated" and "lead's plan stands" in ag.note and [t["key"] for t in plan.tasks] == ["t1", "t2"]


def test_plan_single_vendor_when_codex_is_limited_and_off_when_not_configured():
    board, fleet = board_with([PLAN], [PLAN_B])
    fleet.availability.mark_limited("codex:gpt-6.1-sol", resets_at=time.time() + 3600, limit_type="weekly", reason="limit")
    plan, ag = run(board.decide_plan("build add", None, 8, task_id="o6", obj_id="o6"))
    assert ag.outcome == "single_vendor" and "codex_manager" in ag.note and fleet.runtimes["codex_manager"].prompts == []
    board2, fleet2 = board_with([PLAN], None)
    _, ag2 = run(board2.decide_plan("build add", None, 8, task_id="o7", obj_id="o7"))
    assert ag2.outcome == "off" and fleet2.telemetry._rows("SELECT * FROM executions WHERE runtime_kind='board'") == []


def test_strict_mode_waits_for_the_limited_seat():
    board, fleet = board_with([PLAN], [PLAN_B], policy=ConsensusPolicy(strict=True))
    fleet.availability.mark_limited("codex:gpt-6.1-sol", resets_at=time.time() + 3600, limit_type="weekly", reason="limit")
    with pytest.raises(RuntimeLimited) as e:
        run(board.decide_plan("build add", None, 8, task_id="o8", obj_id="o8"))
    assert e.value.runtime == "codex:gpt-6.1-sol"


def test_codex_turn_cap_drops_the_seat_for_the_rest_of_the_objective():
    board, fleet = board_with([PLAN, PLAN], [PLAN_B, agree()], policy=ConsensusPolicy(codex_turns_per_objective=2))
    _, ag1 = run(board.decide_plan("build add", None, 8, task_id="o9", obj_id="o9"))
    assert ag1.outcome == "unanimous" and board.codex_turns["o9"] == 2
    _, ag2 = run(board.decide_plan("build add", None, 8, task_id="o9b", obj_id="o9"))
    assert ag2.outcome == "single_vendor" and "turn cap" in ag2.note


# ---- evaluate ----------------------------------------------------------------------------------------------------------
def test_evaluate_both_accept_is_unanimous_with_min_score():
    board, _ = board_with([verdict("accept", 0.9, "fine")], [verdict("accept", 0.8, "ok")])
    v, ag = run(board.evaluate("review this", task_id="t1", obj_id="o"))
    assert v.verdict == "accept" and v.score == 0.8 and ag.outcome == "unanimous" and ag.rounds == 0


def test_evaluate_both_reject_unions_the_feedback():
    board, _ = board_with([verdict("retry", 0.3, "no tests")], [verdict("retry", 0.4, "wrong edge case")])
    v, ag = run(board.evaluate("review this", task_id="t2", obj_id="o"))
    assert v.verdict == "retry" and "no tests" in v.feedback and "wrong edge case" in v.feedback and ag.outcome == "unanimous"


def test_evaluate_split_then_reconsidered_to_agreement():
    board, fleet = board_with([verdict("accept", 0.9, "fine"), verdict("retry", 0.4, "agreed, the edge case is real")],
                              [verdict("retry", 0.4, "edge case"), verdict("retry", 0.4, "edge case")])
    v, ag = run(board.evaluate("review this", task_id="t3", obj_id="o"))
    assert v.verdict == "retry" and ag.outcome == "unanimous" and ag.rounds == 1
    assert "reconsider" in fleet.runtimes["technical_manager"].prompts[1].lower()


def test_evaluate_persistent_split_goes_to_chairs():
    board, _ = board_with([verdict("accept", 0.9), verdict("accept", 0.9)], [verdict("retry", 0.2, "x"), verdict("retry", 0.2, "x")],
                          ceo=[verdict("accept", 0.85)], chair=[verdict("accept", 0.8)])
    v, ag = run(board.evaluate("review this", task_id="t4", obj_id="o"))
    assert v.verdict == "accept" and ag.outcome == "arbitrated" and "chairs agreed" in ag.note


# ---- sign-off / answers -----------------------------------------------------------------------------------------------
def test_sign_off_rejection_returns_concerns_and_single_seat_skips():
    board, _ = board_with([json.dumps({"approve": False, "concerns": ["README not updated"]}), json.dumps({"approve": False, "concerns": ["README not updated"]})],
                          [json.dumps({"approve": True, "concerns": []}), json.dumps({"approve": False, "concerns": ["README not updated"]})])
    ok, concerns, ag = run(board.sign_off("obj", [], {"t1": "done"}, None, task_id="s1", obj_id="o"))
    assert ok is False and concerns == ["README not updated"] and ag.outcome == "unanimous" and ag.rounds == 1
    board2, _ = board_with([], None)
    ok2, c2, ag2 = run(board2.sign_off("obj", [], {}, None, task_id="s2", obj_id="o"))
    assert ok2 is True and c2 == [] and ag2.outcome == "off"


def test_answer_check_unanimous_and_single_correction_confirmed():
    board, _ = board_with([json.dumps({"approve": True})], [json.dumps({"approve": True})])
    text, ag = run(board.check_answer("2+2?", "4", task_id="a1"))
    assert text == "4" and ag.outcome == "unanimous"
    board, _ = board_with([json.dumps({"approve": False, "issues": ["wrong"], "answer": "It is 4."})],
                          [json.dumps({"approve": True}), json.dumps({"approve": True})])      # codex approves the draft, then confirms the correction
    text, ag = run(board.check_answer("2+2?", "5", task_id="a2"))
    assert text == "It is 4." and ag.outcome == "unanimous" and ag.rounds == 1


def test_answer_check_needs_the_full_board_and_scope_all():
    board, _ = board_with([json.dumps({"approve": True})], None)
    assert run(board.check_answer("q", "d", task_id="a3")) == ("d", None)
    board, _ = board_with([json.dumps({"approve": True})], [json.dumps({"approve": True})], policy=ConsensusPolicy(scope="builds"))
    assert run(board.check_answer("q", "d", task_id="a4")) == ("d", None)


# ---- through the Manager loop ------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_objective_runs_with_two_seats_plan_reviews_and_sign_off(cmap, guard, sink, policy):
    approve = json.dumps({"approve": True, "concerns": []})
    fleet, clients = fleet_with(cmap, guard, sink, ["def add(a,b): return a+b", "def test_add(): assert add(1,2)==3"],
                                [PLAN, verdict("accept", 0.95), verdict("accept", 0.9), approve])
    fleet.runtimes["codex_manager"] = CodexFake("codex_manager", [PLAN_B, agree(), verdict("accept", 0.9), verdict("accept", 0.9), approve])
    texts, state = await run_objective(build_fleet_director(fleet, policy=policy))
    r = state["objective_result"]
    assert r["status"] == "succeeded", r
    assert r["board"][0] == "plan: unanimous (1 round)" and any(b.startswith("evaluate t1") and b.endswith("unanimous") for b in r["board"])
    assert r["board"][-1] == "sign_off: unanimous" and any("SIGN-OFF approved" in t for t in texts)
    assert any("REVIEW[board/unanimous]" in t for t in texts)
    assert fleet.runtimes["codex_manager"].outcomes == [] and fleet.runtimes["technical_manager"].outcomes == []   # every scripted answer used


def test_answer_check_two_corrections_chairs_pick_the_same_letter():
    corr_a = json.dumps({"approve": False, "issues": ["x"], "answer": "Answer A"})
    corr_b = json.dumps({"approve": False, "issues": ["y"], "answer": "Answer B"})
    board, fleet = board_with([corr_a], [corr_b], ceo=[json.dumps({"choice": "B"})], chair=[json.dumps({"choice": "B"})])
    text, ag = run(board.check_answer("q", "draft", task_id="a5"))
    assert text == "Answer B" and ag.outcome == "arbitrated" and "chairs agreed" in ag.note
    # chairs split on the letter: the tie-breaker's pick stands
    board, fleet = board_with([corr_a], [corr_b], ceo=[json.dumps({"choice": "A"})], chair=[json.dumps({"choice": "B"})])
    text, ag = run(board.check_answer("q", "draft", task_id="a6"))
    assert text == "Answer A" and "technical_ceo decided" in ag.note


def test_seat_failure_degrades_to_single_vendor_and_is_logged(tmp_path):
    """The Codex seat raises (e.g. RuntimeTimeout after diagnosis): the lead decides alone, the decision says why, nothing aborts."""
    from mix_agents.agents.decisions import DecisionLog
    from mix_agents.providers.guarded import RuntimeTimeout
    board, fleet = board_with([PLAN], [RuntimeTimeout("codex:gpt-6.1-sol: timed out twice (...)")])
    board.decisions = DecisionLog(tmp_path / "d.jsonl")
    plan, ag = run(board.decide_plan("build add", None, 8, task_id="o10", obj_id="o10"))
    assert [t["key"] for t in plan.tasks] == ["t1", "t2"] and ag.outcome == "single_vendor" and "RuntimeTimeout" in ag.note
    rows = board.decisions.read()
    assert len(rows) == 1 and rows[0]["stage"] == "plan" and rows[0]["subject"] == {"objective": "build add"} and rows[0]["final"] == ["t1", "t2"]


def test_decision_log_records_every_stage_with_subject_and_positions(tmp_path):
    from mix_agents.agents.decisions import DecisionLog, describe
    board, _ = board_with([verdict("accept", 0.9, "fine")], [verdict("accept", 0.8, "ok")])
    board.decisions = DecisionLog(tmp_path / "d.jsonl")
    run(board.evaluate("Task: write add\nRole that did it: coding_worker (attempt 1)\n...", task_id="t9", obj_id="o"))
    d = board.decisions.read()[0]
    assert d["subject"]["task"] == "write add" and d["seats"]["technical_manager"]["score"] == 0.9 and d["seats"]["codex_manager"]["verdict"] == "accept"
    assert d["final"]["score"] == 0.8 and "task: write add" in describe(d)
