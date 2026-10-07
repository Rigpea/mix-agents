"""Two-tier review, follow-up tasks, integration replanning, checkpoints/resume, budget profiles."""
import json
from pathlib import Path

import pytest

from mix_agents import settings
from mix_agents.agents.manager import Policy
from mix_agents.budgets.guard import Price
from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.reliability.fakes import ScriptedClient, ScriptedRuntime, result
from mix_agents.reliability.scenarios import PLAN2, submit, verdict
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore


def tool_call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def make(tmp_path, guard, *, worker, screener=None, manager, senior=(), ceo=(), policy=None):
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={
        "coding_worker": [Candidate("cheap/model", "K")], "debug_worker": [Candidate("cheap/model", "K")],
        "visual_worker": [Candidate("cheap/model", "K")], "eval_worker": [Candidate("cheap/model", "K")],
        **({"reviewer": [Candidate("screen/model", "K")]} if screener is not None else {})})
    guard.prices._p["screen/model"] = Price(0.02, 0.4)
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    clients = {"cheap/model": ScriptedClient(worker), "screen/model": ScriptedClient(screener or [])}
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=RetryPolicy(max_attempts=1))
    store = TaskStore(tmp_path / "f.sqlite3")
    runtimes = {"technical_manager": ScriptedRuntime("technical_manager", manager),
                "senior_engineer": ScriptedRuntime("senior_engineer", list(senior)),
                "technical_ceo": ScriptedRuntime("technical_ceo", list(ceo))}
    fleet = FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts, runtimes=runtimes)
    from mix_agents.reliability.fakes import quiet_ceo
    return fleet, clients, (policy or quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml")))


def test_policy_loads_profiles_and_review_tiers():
    p = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    assert p.profiles["small"].objective_cap_usd == 0.5 and p.profiles["large"].max_tasks == 16
    assert p.profile(None).name == "medium" and p.profile("bogus").name == "medium"
    assert p.review_first_pass == "cheap" and p.review_final == "opus"


@pytest.mark.asyncio
async def test_screener_rejections_never_reach_opus(tmp_path, guard):
    fleet, clients, policy = make(tmp_path, guard,
                                  worker=[result(content="bad"), result(content="good"), result(content="t2")],
                                  screener=[result(content=verdict("retry", 0.2, "missing edge case"), model="screen/model"),
                                            result(content=verdict("accept", 0.9), model="screen/model"),
                                            result(content=verdict("accept", 0.9), model="screen/model")],
                                  manager=[PLAN2, verdict("accept", 0.95), verdict("accept", 0.95)])
    state, _ = await submit(fleet, {"objective": "x"}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded" and r["tasks"]["t1"]["attempts"] == 2
    assert len(fleet.runtimes["technical_manager"].prompts) == 3           # decompose + 2 final reviews, not 3
    assert "missing edge case" in clients["cheap/model"].requests[1].messages[-1].content
    tiers = [r["task_class"] for r in fleet.telemetry.read_all() if r["task_class"] in ("screen", "review")]
    assert tiers.count("screen") == 3 and tiers.count("review") == 2


@pytest.mark.asyncio
async def test_cheap_final_mode_uses_no_frontier_review(tmp_path, guard):
    fleet, clients, policy = make(tmp_path, guard, worker=[result(content="a"), result(content="b")],
                                  screener=[result(content=verdict("accept", 0.9), model="screen/model")] * 2,
                                  manager=[PLAN2])
    policy.review_final = "cheap"
    state, _ = await submit(fleet, {"objective": "x"}, policy)
    assert state["objective_result"]["status"] == "succeeded"
    assert len(fleet.runtimes["technical_manager"].prompts) == 1          # decompose only


@pytest.mark.asyncio
async def test_review_can_add_follow_up_tasks(tmp_path, guard):
    follow = {"key": "t3", "title": "add docs", "task_class": "docs", "required_role": "coding_worker", "prompt": "write README", "acceptance_criteria": ["exists"]}
    v_with = json.dumps({"verdict": "accept", "score": 0.9, "feedback": "", "escalation_reason": None, "new_tasks": [follow]})
    fleet, clients, policy = make(tmp_path, guard, worker=[result(content="a"), result(content="b"), result(content="docs")],
                                  manager=[PLAN2, v_with, verdict("accept"), verdict("accept")])
    state, _ = await submit(fleet, {"objective": "x"}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded" and set(r["outputs"]) == {"t1", "t2", "t3"}
    assert "t1" in next(t for t in state["plan"] if t["key"] == "t3")["depends_on"]


@pytest.mark.asyncio
async def test_integration_failure_triggers_replan_then_succeeds(tmp_path, guard):
    # worker 1 writes a module with a bug + a test that fails; replan adds a fix task; worker 2 fixes it
    w1 = result(content=None); w1.tool_calls = [tool_call("c1", "write_file", {"path": "m.py", "content": "def f(): return 1\n"}),
                                               tool_call("c2", "write_file", {"path": "test_m.py", "content": "from m import f\ndef test_f(): assert f() == 2\n"})]
    w1_done = result(content="wrote m.py and test")
    w2 = result(content=None); w2.tool_calls = [tool_call("c3", "edit_file", {"path": "m.py", "old_text": "return 1", "new_text": "return 2"})]
    w2_done = result(content="fixed")
    plan1 = json.dumps({"tasks": [{"key": "t1", "title": "impl", "task_class": "feature_coding", "required_role": "coding_worker",
                                   "prompt": "write m.py and test_m.py", "acceptance_criteria": ["x"], "depends_on": []}]})
    replan = json.dumps({"tasks": [{"key": "fix1", "title": "fix f", "task_class": "bug_diagnosis", "required_role": "coding_worker",
                                    "prompt": "make f return 2", "acceptance_criteria": ["tests pass"], "depends_on": ["t1"]}]})
    fleet, clients, policy = make(tmp_path, guard, worker=[w1, w1_done, w2, w2_done],
                                  manager=[plan1, verdict("accept", 0.9), replan, verdict("accept", 0.9)])
    state, _ = await submit(fleet, {"objective": "x", "sandbox_temp": True}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded" and set(r["outputs"]) == {"t1", "fix1"}
    assert r["integration"]["tests_failed"] == 0 and r["integration"]["tests_passed"] == 1
    assert [p for p in fleet.runtimes["technical_manager"].prompts if "Integration check" in p]   # replan prompt was used


@pytest.mark.asyncio
async def test_checkpoint_resume_skips_accepted_tasks(tmp_path, guard):
    # first run: t1 accepted, then the worker's second task hits the budget -> objective stops with a checkpoint
    fleet, clients, policy = make(tmp_path, guard, worker=[result(content="t1 done", cost=0.2), result(content="t2 done", cost=0.001)],
                                  manager=[PLAN2, verdict("accept", 0.9), verdict("accept", 0.9)])
    guard.per_objective_cap = 0.2 + 1e-5   # t1's cost fills the objective cap; t2 cannot be reserved
    state, _ = await submit(fleet, {"objective": "x", "id": "obj-resume"}, policy)
    r = state["objective_result"]
    assert r["status"] == "budget_blocked" and fleet.store.get_objective("obj-resume")["done"] == {"t1": "t1 done"}
    assert len(clients["cheap/model"].requests) == 1
    # second run with the same id: raise the cap, resume; t1 is not re-run, no new decompose
    guard.per_objective_cap = 5.0
    state2, _ = await submit(fleet, {"objective": "x", "id": "obj-resume"}, policy)
    r2 = state2["objective_result"]
    assert r2["status"] == "succeeded" and r2["outputs"] == {"t1": "t1 done", "t2": "t2 done"}
    assert len(clients["cheap/model"].requests) == 2
    assert fleet.runtimes["technical_manager"].prompts.count(fleet.runtimes["technical_manager"].prompts[0]) == 1  # one decompose
    assert fleet.store.get_objective("obj-resume")["status"] == "succeeded"


@pytest.mark.asyncio
async def test_profile_caps_tasks_and_objective_spend(tmp_path, guard):
    big_plan = json.dumps({"tasks": [{"key": f"t{i}", "title": f"t{i}", "task_class": "x", "required_role": "coding_worker", "prompt": "p"} for i in range(6)]})
    fleet, clients, policy = make(tmp_path, guard, worker=[result(content="x")] * 6, manager=[big_plan] + [verdict("accept")] * 6)
    state, _ = await submit(fleet, {"objective": "x", "profile": "small"}, policy)     # small: max_tasks 4
    assert state["objective_result"]["status"] == "failed" and "6 tasks > max 4" in state["objective_result"]["message"]
    assert guard.objective_cap("anything") == guard.per_objective_cap                    # cap override released after the run


@pytest.mark.asyncio
async def test_evidence_auto_accept_skips_opus_only_with_passing_harness_tests(tmp_path, guard):
    from mix_agents.agents.manager import evidence_backed, evidence_green
    assert evidence_green({"files_changed": [], "tests_executed": 2, "tests_failed": 0}) and not evidence_green({"files_changed": [], "tests_executed": 0, "tests_failed": 0})
    assert not evidence_green({"files_changed": ["m.py"], "tests_executed": 3, "tests_failed": 1})
    assert evidence_backed({"files_changed": ["m.py"], "tests_executed": 2, "tests_failed": 0, "tests_run_by": "harness"})
    assert not evidence_backed({"files_changed": ["m.py"], "tests_executed": 0, "tests_failed": 0})          # no tests: Opus judges
    assert not evidence_backed({"files_changed": ["m.py"], "tests_executed": 2, "tests_failed": 1})
    assert not evidence_backed({"files_changed": [], "tests_executed": 2, "tests_failed": 0})
    assert not evidence_backed({"files_changed": ["m.py"], "tests_executed": 2, "tests_failed": 0, "tests_run_by": "worker"})
    assert not evidence_backed(None)
    # end to end: one task writes a module and a passing test; screener accepts; with auto_accept=evidence the Manager is
    # only called once (decompose). With auto_accept=off it is called twice.
    for mode, expected_calls in (("evidence", 1), ("off", 2)):
        w1 = result(content=None); w1.tool_calls = [tool_call("c1", "write_file", {"path": "m.py", "content": "def f(): return 2\n"}),
                                                   tool_call("c2", "write_file", {"path": "test_m.py", "content": "from m import f\ndef test_f(): assert f() == 2\n"})]
        plan1 = json.dumps({"tasks": [{"key": "t1", "title": "impl", "task_class": "feature_coding", "required_role": "coding_worker",
                                       "prompt": "write m.py and test_m.py", "acceptance_criteria": ["x"], "depends_on": []}]})
        fleet, clients, policy = make(tmp_path / mode, guard, worker=[w1, result(content="done")],
                                      screener=[result(content=verdict("accept", 0.9), model="screen/model")],
                                      manager=[plan1, verdict("accept", 0.9)])
        policy.review_auto_accept = mode
        state, _ = await submit(fleet, {"objective": "x", "sandbox_temp": True}, policy)
        assert state["objective_result"]["status"] == "succeeded", mode
        assert len(fleet.runtimes["technical_manager"].prompts) == expected_calls, mode


@pytest.mark.asyncio
async def test_round_exhaustion_with_passing_evidence_is_reviewed_not_retried(tmp_path, guard):
    # worker writes a module + passing test, then keeps calling tools until the round cap; harness evidence is green
    w1 = result(content=None); w1.tool_calls = [tool_call("c1", "write_file", {"path": "m.py", "content": "def f(): return 2\n"}),
                                               tool_call("c2", "write_file", {"path": "test_m.py", "content": "from m import f\ndef test_f(): assert f() == 2\n"})]
    spin = []
    for i in range(30):
        r = result(content=None); r.tool_calls = [tool_call(f"s{i}", "list_files", {"path": "."})]; spin.append(r)
    plan1 = json.dumps({"tasks": [{"key": "t1", "title": "impl", "task_class": "feature_coding", "required_role": "coding_worker",
                                   "prompt": "write m.py and test_m.py", "acceptance_criteria": ["x"], "depends_on": []}]})
    fleet, clients, policy = make(tmp_path, guard, worker=[w1] + spin,
                                  screener=[result(content=verdict("accept", 0.9), model="screen/model")],
                                  manager=[plan1, verdict("accept", 0.9)])
    policy.review_auto_accept = "evidence"
    state, _ = await submit(fleet, {"objective": "x", "sandbox_temp": True, "profile": "small"}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded" and r["tasks"]["t1"]["attempts"] == 1
    assert len(fleet.runtimes["technical_manager"].prompts) == 1       # decompose only: reviewed on evidence, no blind retry


@pytest.mark.asyncio
async def test_test_writing_task_cannot_change_code_under_test(tmp_path, guard):
    # the worker writes a test AND rewrites m.py; the harness reverts m.py, the test then fails against the original code,
    # the screener accepts the tests with a follow-up fix task (review rule), the fix task makes it pass
    w1 = result(content=None); w1.tool_calls = [tool_call("c1", "write_file", {"path": "test_m.py", "content": "from m import f\ndef test_f(): assert f() == 2\n"}),
                                               tool_call("c2", "write_file", {"path": "m.py", "content": "def f(): return 2\n"})]
    w2 = result(content=None); w2.tool_calls = [tool_call("c3", "edit_file", {"path": "m.py", "old_text": "return 1", "new_text": "return 2"})]
    plan1 = json.dumps({"tasks": [{"key": "t1", "title": "tests", "task_class": "test_writing", "required_role": "coding_worker",
                                   "prompt": "write tests for m.py", "acceptance_criteria": ["tests cover f"], "depends_on": []}]})
    fix = {"key": "fix1", "title": "fix f", "task_class": "bug_diagnosis", "required_role": "coding_worker", "prompt": "make f return 2", "acceptance_criteria": ["tests pass"]}
    accept_with_fix = json.dumps({"verdict": "accept", "score": 0.9, "feedback": "tests expose a real bug", "escalation_reason": None, "new_tasks": [fix]})
    fleet, clients, policy = make(tmp_path, guard, worker=[w1, result(content="wrote tests"), w2, result(content="fixed")],
                                  screener=[result(content=accept_with_fix, model="screen/model"), result(content=verdict("accept", 0.9), model="screen/model")],
                                  manager=[plan1, accept_with_fix, verdict("accept", 0.9)])
    from mix_agents.tools.sandbox import Sandbox
    sb = Sandbox.temp(prefix="mix-test-"); (sb.root / "m.py").write_text("def f(): return 1\n"); sb.commit_baseline("setup")
    try:
        state, _ = await submit(fleet, {"objective": "x", "sandbox_path": str(sb.root)}, policy)
        r = state["objective_result"]
        assert r["status"] == "succeeded" and set(r["outputs"]) == {"t1", "fix1"}
        t1 = next(x for x in fleet.telemetry.read_all() if x["task_id"] and x["agent_role"] == "coding_worker" and x["task_class"] == "test_writing" and x["source"] == "fleet")
        assert t1["tests_failed"] == 1 and t1["files_changed"] == ["test_m.py"]     # m.py edit discarded; test fails against original
        assert (sb.root / "m.py").read_text() == "def f(): return 2\n"               # fixed by the follow-up task
    finally:
        sb.remove()


# ---- CTO oversight (owner's decision 2026-10-01): plan review, guidance on struggling tasks, integration diagnosis ----
def _cto_policy(policy):
    policy.plan_review_profiles = {"medium", "large", "small"}
    policy.consult_after_failed_attempts = 2
    policy.integration_advice = True
    policy.max_consults_per_objective = 10
    return policy


@pytest.mark.asyncio
async def test_ceo_reviews_plan_and_can_replace_it(tmp_path, guard):
    revised = json.dumps({"approve": False, "guidance": "split the CLI from the core",
                          "tasks": [{"key": "core", "title": "core", "task_class": "feature_coding", "required_role": "coding_worker", "prompt": "write core", "acceptance_criteria": ["x"], "depends_on": []},
                                    {"key": "cli", "title": "cli", "task_class": "feature_coding", "required_role": "coding_worker", "prompt": "write cli", "acceptance_criteria": ["x"], "depends_on": ["core"]}]})
    fleet, clients, policy = make(tmp_path, guard, worker=[result(content="a"), result(content="b")],
                                  manager=[PLAN2, verdict("accept", 0.9), verdict("accept", 0.9)], ceo=[revised])
    _cto_policy(policy)
    state, _ = await submit(fleet, {"objective": "x", "profile": "small"}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded" and set(r["outputs"]) == {"core", "cli"} and r["ceo_consults"] == 1
    assert "split the CLI from the core" in clients["cheap/model"].requests[0].messages[-1].content     # guidance reaches workers
    assert len(fleet.runtimes["technical_ceo"].prompts) == 1 and "Review this plan" in fleet.runtimes["technical_ceo"].prompts[0]


@pytest.mark.asyncio
async def test_ceo_approves_plan_with_guidance(tmp_path, guard):
    fleet, clients, policy = make(tmp_path, guard, worker=[result(content="a"), result(content="b")],
                                  manager=[PLAN2, verdict("accept", 0.9), verdict("accept", 0.9)],
                                  ceo=[json.dumps({"approve": True, "guidance": "keep functions pure"})])
    _cto_policy(policy)
    state, _ = await submit(fleet, {"objective": "x", "profile": "small"}, policy)
    assert state["objective_result"]["status"] == "succeeded" and set(state["objective_result"]["outputs"]) == {"t1", "t2"}
    assert "keep functions pure" in clients["cheap/model"].requests[0].messages[-1].content


@pytest.mark.asyncio
async def test_ceo_guides_every_struggling_attempt_and_resets_retries(tmp_path, guard):
    # t1 is rejected 3 times then accepted: the CTO is consulted at attempts 2 and 3 (not once), each resetting retries
    fleet, clients, policy = make(tmp_path, guard,
                                  worker=[result(content="v1"), result(content="v2"), result(content="v3"), result(content="v4"), result(content="t2")],
                                  manager=[PLAN2, verdict("retry", 0.2, "wrong edge case"), verdict("retry", 0.3, "still wrong"),
                                           verdict("retry", 0.4, "closer"), verdict("accept", 0.9), verdict("accept", 0.9)],
                                  ceo=["Decision: handle the empty input first.", "Decision: the loop bound is off by one."])
    _cto_policy(policy); policy.plan_review_profiles = set(); policy.max_retries = 1
    state, _ = await submit(fleet, {"objective": "x", "profile": "small"}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded" and r["tasks"]["t1"]["attempts"] == 4 and r["tasks"]["t1"]["role"] == "coding_worker"
    assert len(fleet.runtimes["technical_ceo"].prompts) == 2 and r["ceo_consults"] == 2
    assert "handle the empty input first" in clients["cheap/model"].requests[2].messages[-1].content   # attempt 3 carried the guidance


@pytest.mark.asyncio
async def test_ceo_diagnosis_feeds_the_replan(tmp_path, guard):
    w1 = result(content=None); w1.tool_calls = [tool_call("c1", "write_file", {"path": "m.py", "content": "def f(): return 1\n"}),
                                               tool_call("c2", "write_file", {"path": "test_m.py", "content": "from m import f\ndef test_f(): assert f() == 2\n"})]
    w2 = result(content=None); w2.tool_calls = [tool_call("c3", "edit_file", {"path": "m.py", "old_text": "return 1", "new_text": "return 2"})]
    plan1 = json.dumps({"tasks": [{"key": "t1", "title": "impl", "task_class": "feature_coding", "required_role": "coding_worker",
                                   "prompt": "write m.py and test_m.py", "acceptance_criteria": ["x"], "depends_on": []}]})
    replan = json.dumps({"tasks": [{"key": "fix1", "title": "fix f", "task_class": "bug_diagnosis", "required_role": "coding_worker",
                                    "prompt": "make f return 2", "acceptance_criteria": ["tests pass"], "depends_on": ["t1"]}]})
    fleet, clients, policy = make(tmp_path, guard, worker=[w1, result(content="wrote"), w2, result(content="fixed")],
                                  manager=[plan1, verdict("accept", 0.9), replan, verdict("accept", 0.9)],
                                  ceo=["Root cause: f returns 1; the test expects 2. Fix m.py only."])
    _cto_policy(policy); policy.plan_review_profiles = set()
    state, _ = await submit(fleet, {"objective": "x", "sandbox_temp": True, "profile": "small"}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded" and "fix1" in r["outputs"]
    assert "Root cause: f returns 1" in fleet.runtimes["technical_manager"].prompts[2]            # the replan prompt carries the diagnosis
    assert len(fleet.runtimes["technical_ceo"].prompts) == 1


@pytest.mark.asyncio
async def test_consult_cap_is_a_safety_stop(tmp_path, guard):
    fleet, clients, policy = make(tmp_path, guard,
                                  worker=[result(content=f"v{i}") for i in range(10)],
                                  manager=[PLAN2] + [verdict("retry", 0.1, "no")] * 9,
                                  ceo=["guidance"] * 9)
    _cto_policy(policy); policy.plan_review_profiles = set(); policy.max_consults_per_objective = 1; policy.max_attempts = 4; policy.max_retries = 1
    state, _ = await submit(fleet, {"objective": "x", "profile": "small"}, policy)
    r = state["objective_result"]
    assert r["status"] == "failed" and len(fleet.runtimes["technical_ceo"].prompts) == 1


@pytest.mark.asyncio
async def test_ceo_can_add_a_prerequisite_task_and_the_stuck_task_is_deferred(tmp_path, guard):
    """t1 is rejected twice; the CTO's guidance says the task itself is wrong and adds prerequisite t0; t1 is deferred, t0 runs,
    then t1 is retried as written and accepted (measured 2026-10-07: without this, a mis-scoped task burned 8 attempts)."""
    pre = json.dumps({"new_tasks": [{"key": "t0", "title": "export", "task_class": "feature_coding", "required_role": "coding_worker",
                                     "prompt": "add the export", "acceptance_criteria": ["exported"], "depends_on": []}]})
    fleet, clients, policy = make(tmp_path, guard,
                                  worker=[result(content="v1"), result(content="v2"), result(content="t0 done"), result(content="v3"), result(content="t2")],
                                  manager=[PLAN2, verdict("retry", 0.2, "import fails"), verdict("retry", 0.2, "import still fails"),
                                           verdict("accept", 0.9), verdict("accept", 0.9), verdict("accept", 0.9)],
                                  ceo=["Root cause: the task depends on an export no task produces. Add it first.\n" + pre])
    _cto_policy(policy); policy.plan_review_profiles = set(); policy.max_retries = 1
    state, _ = await submit(fleet, {"objective": "x", "profile": "small"}, policy)
    r = state["objective_result"]
    assert r["status"] == "succeeded", r
    assert set(r["outputs"]) == {"t0", "t1", "t2"} and r["tasks"]["t0"]["attempts"] == 1
    assert r["tasks"]["t1"]["status"] == "succeeded" and r["tasks"]["t1"]["attempts"] == 1       # fresh attempt after the prerequisite
    assert len(fleet.runtimes["technical_ceo"].prompts) == 1 and r["ceo_consults"] == 1
    assert [m.content for m in clients["cheap/model"].requests[2].messages if m.role == "user"][-1].startswith("") and \
        "add the export" in clients["cheap/model"].requests[2].messages[-1].content                 # t0 ran third, before t1's retry


def test_unchanged_attempt_attaches_the_files_the_task_names(tmp_path):
    from mix_agents.agents.manager import _named_files
    from mix_agents.departments.engineering.prompts import review_prompt
    from mix_agents.tools import Sandbox
    sb = Sandbox(root=tmp_path)
    (tmp_path / "tests").mkdir(); (tmp_path / "tests" / "test_x.py").write_text("def test_a(): assert 1\n")
    (tmp_path / "pkg").mkdir(); (tmp_path / "pkg" / "mod.py").write_text("X = 1\n")
    spec = {"title": "tests for pkg/mod.py", "prompt": "Write tests/test_x.py covering pkg/mod.py; do not touch ../../etc/passwd or missing.py",
            "acceptance_criteria": ["tests/test_x.py has a test"]}
    files = _named_files(sb, spec)
    assert set(files) == {"tests/test_x.py", "pkg/mod.py"} and files["pkg/mod.py"] == "X = 1\n"
    ev = {"files_changed": [], "tests_executed": 1, "tests_passed": 1, "tests_failed": 0, "context_files": files}
    text = review_prompt({"title": "t", "required_role": "coding_worker", "prompt": "p", "acceptance_criteria": ["a"]}, "no changes needed", 1, ev)
    assert "Current contents of tests/test_x.py" in text and "def test_a" in text and "do not demand a diff" in text
