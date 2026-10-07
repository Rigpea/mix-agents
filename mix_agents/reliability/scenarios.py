"""Offline reliability scenarios: the real control plane (FleetDirector, Manager,
Router, guard, stores, scheduler) driven through failure paths with injected
faults and scripted LLMs. Deterministic, no network, no spend.

Each scenario returns a ScenarioResult with pass/fail, a short evidence
string, and any invariant violations. `run_all()` is what `fleet.py
reliability` and the test suite execute.
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents import settings
from mix_agents.agents.manager import Policy
from mix_agents.budgets import BudgetGuard, PriceTable
from mix_agents.budgets.guard import Price
from mix_agents.orchestrator.agents import FleetContext, build_fleet_director
from mix_agents.orchestrator.scheduler import Scheduler, SchedulerPolicy, runner_dispatch
from mix_agents.providers import ProviderUnavailable
from mix_agents.providers.base import ProviderCreditExhausted
from mix_agents.routing import Candidate, CapabilityMap, RetryPolicy, Router
from mix_agents.state import RuntimeAvailability, TaskStore
from mix_agents.telemetry import TelemetryStore

from .fakes import FaultInjector, ScriptedClient, ScriptedRuntime, limited, result
from .invariants import check_invariants


@dataclass
class ScenarioResult:
    name: str
    passed: bool
    evidence: str
    violations: list = field(default_factory=list)
    duration_s: float = 0.0


PLAN2 = json.dumps({"tasks": [
    {"key": "t1", "title": "impl", "task_class": "feature_coding", "required_role": "coding_worker", "prompt": "do t1", "acceptance_criteria": ["x"], "depends_on": []},
    {"key": "t2", "title": "test", "task_class": "test_writing", "required_role": "coding_worker", "prompt": "do t2", "acceptance_criteria": ["y"], "depends_on": ["t1"]},
]})


def verdict(v, score=0.9, feedback="", reason=None):
    return json.dumps({"verdict": v, "score": score, "feedback": feedback, "escalation_reason": reason})


def make_fleet(tmp: Path, *, clients: dict, manager: list, senior: list = (), ceo: list = (), hard_cap=1.0, per_task=0.25,
               per_objective=0.5, retry=RetryPolicy(max_attempts=3, backoff_base_s=0.0, backoff_max_s=0.0)) -> FleetContext:
    cmap = CapabilityMap(defaults={"max_tokens": 100, "temperature": 0.0}, capabilities={
        "coding_worker": [Candidate("cheap/model", "K"), Candidate("pricey/model", "K")],
        "debug_worker": [Candidate("cheap/model", "K")],
        "visual_worker": [Candidate("cheap/model", "K")], "eval_worker": [Candidate("cheap/model", "K")]})
    prices = PriceTable({"cheap/model": Price(0.10, 0.50), "pricey/model": Price(2.0, 10.0)})
    guard = BudgetGuard(tmp / "ledger.jsonl", hard_cap_usd=hard_cap, per_task_cap_usd=per_task, prices=prices, per_objective_cap_usd=per_objective)
    ts = TelemetryStore(tmp / "telemetry.sqlite3")
    router = Router(cmap, guard, ts, client_factory=lambda c: clients[c.model], has_key=lambda k: True, retry=retry, sleep=lambda s: None)
    store = TaskStore(tmp / "fleet.sqlite3")
    runtimes = {"technical_manager": ScriptedRuntime("technical_manager", manager),
                "senior_engineer": ScriptedRuntime("senior_engineer", list(senior)),
                "technical_ceo": ScriptedRuntime("technical_ceo", list(ceo))}
    return FleetContext(router=router, store=store, availability=RuntimeAvailability(store), telemetry=ts, runtimes=runtimes)


async def submit(fleet: FleetContext, req: dict, policy: Policy | None = None, state: dict | None = None) -> tuple[dict, InMemoryRunner]:
    director = build_fleet_director(fleet, policy=policy)
    runner = InMemoryRunner(agent=director, app_name="rel")
    s = await runner.session_service.create_session(app_name="rel", user_id="u", state=state or {})
    msg = types.Content(role="user", parts=[types.Part(text=json.dumps(req))])
    async for _ in runner.run_async(user_id="u", session_id=s.id, new_message=msg):
        pass
    s = await runner.session_service.get_session(app_name="rel", user_id="u", session_id=s.id)
    return s.state, runner


def _policy() -> Policy:
    from .fakes import quiet_ceo
    return quiet_ceo(Policy.load(settings.CONFIG_DIR / "policies.yaml"))


# ---- scenarios ------------------------------------------------------------------------------------------------

def scenario_provider_outage(tmp: Path) -> ScenarioResult:
    """Primary model returns 503 twice then recovers: retries absorb it, no fall-through, no leaks."""
    inner = ScriptedClient([result(content="t1 done"), result(content="t2 done")])
    clients = {"cheap/model": FaultInjector(inner, ProviderUnavailable("503"), count=2), "pricey/model": ScriptedClient([])}
    fleet = make_fleet(tmp, clients=clients, manager=[PLAN2, verdict("accept"), verdict("accept")])
    state, _ = asyncio.run(submit(fleet, {"objective": "x"}, _policy()))
    r = state["objective_result"]
    ok = r["status"] == "succeeded" and clients["cheap/model"].injected == 2 and clients["pricey/model"].requests == []
    return ScenarioResult("provider_outage_retry", ok, f"status={r['status']} injected={clients['cheap/model'].injected} fallthrough={len(clients['pricey/model'].requests)}",
                          check_invariants(fleet))


def scenario_provider_down_fallthrough(tmp: Path) -> ScenarioResult:
    """Primary model fails every attempt: router falls through to the next candidate; task still succeeds."""
    clients = {"cheap/model": ScriptedClient([ProviderUnavailable("503")] * 10),
               "pricey/model": ScriptedClient([result(content="done", model="pricey/model", cost=0.01)])}
    fleet = make_fleet(tmp, clients=clients, manager=[])
    state, _ = asyncio.run(submit(fleet, {"required_role": "coding_worker", "task_class": "feature_coding", "prompt": "x", "title": "t"}))
    r = state["task_result"]
    ok = r["status"] == "succeeded" and r["model"] == "pricey/model"
    return ScenarioResult("provider_down_fallthrough", ok, f"status={r['status']} model={r.get('model')}", check_invariants(fleet))


def scenario_budget_stop_mid_objective(tmp: Path) -> ScenarioResult:
    """Objective cap allows task 1 but not task 2: the objective stops cleanly as budget_blocked, nothing is sent."""
    clients = {"cheap/model": ScriptedClient([result(content="t1", cost=0.3), result(content="SHOULD NOT RUN")]), "pricey/model": ScriptedClient([])}
    fleet = make_fleet(tmp, clients=clients, manager=[PLAN2, verdict("accept")], per_objective=0.300001, per_task=0.31, hard_cap=5)
    state, _ = asyncio.run(submit(fleet, {"objective": "x"}, _policy()))
    r = state["objective_result"]
    sent = len(clients["cheap/model"].requests)
    ok = r["status"] == "budget_blocked" and sent == 1 and fleet.store.list(status="budget_blocked")
    return ScenarioResult("budget_stop_mid_objective", bool(ok), f"status={r['status']} requests_sent={sent} msg={str(r.get('message'))[:80]}",
                          check_invariants(fleet))


def scenario_gateway_402_is_final(tmp: Path) -> ScenarioResult:
    """Gateway reports credit exhausted: no retry, no fall-through, task budget_blocked."""
    clients = {"cheap/model": ScriptedClient([ProviderCreditExhausted("402")]), "pricey/model": ScriptedClient([result(content="no")])}
    fleet = make_fleet(tmp, clients=clients, manager=[])
    state, _ = asyncio.run(submit(fleet, {"required_role": "coding_worker", "task_class": "x", "prompt": "x", "title": "t"}))
    r = state["task_result"]
    ok = r["status"] == "budget_blocked" and clients["pricey/model"].requests == []
    return ScenarioResult("gateway_402_final", ok, f"status={r['status']} fallthrough={len(clients['pricey/model'].requests)}", check_invariants(fleet))


def scenario_usage_limit_and_resume(tmp: Path) -> ScenarioResult:
    """CEO hits a usage limit with a reset 2s away: task waits, scheduler sleeps to the exact reset, then resumes and succeeds."""
    clients = {"cheap/model": ScriptedClient([]), "pricey/model": ScriptedClient([])}
    fleet = make_fleet(tmp, clients=clients, manager=[], ceo=[limited("claude_code:claude-fable-5-1", 2.0), "Decision: go"])
    req = {"id": "task-ceo-1", "required_role": "technical_ceo", "task_class": "architecture", "prompt": "decide", "title": "arch"}
    state, runner = asyncio.run(submit(fleet, req))
    first = state["task_result"]["status"]
    msg = state["task_result"].get("message", "")
    sched = Scheduler(fleet, runner_dispatch(runner), SchedulerPolicy(poll_floor_s=0, poll_ceiling_s=60))
    t1 = asyncio.run(sched.tick())
    waited = t1.next_wake_s
    time.sleep(max(0.0, (waited or 0) + 0.05))
    t2 = asyncio.run(sched.tick())
    final = fleet.store.get("task-ceo-1").status
    ok = first == "waiting_runtime" and "usage resets at" in msg and t1.ran == [] and 0 < (waited or 0) <= 2.1 \
        and t2.ran == ["task-ceo-1"] and final == "succeeded" and fleet.availability.available("claude_code:claude-fable-5-1")
    return ScenarioResult("usage_limit_wait_and_resume", ok,
                          f"first={first} wake={waited} resumed={t2.ran} final={final}", check_invariants(fleet))


def scenario_unknown_reset_no_polling(tmp: Path) -> ScenarioResult:
    """Limit without a timestamp: task waits, the scheduler reports it and does NOT schedule a wake."""
    clients = {"cheap/model": ScriptedClient([]), "pricey/model": ScriptedClient([])}
    fleet = make_fleet(tmp, clients=clients, manager=[], ceo=[limited("claude_code:claude-fable-5-1", None)])
    state, runner = asyncio.run(submit(fleet, {"id": "task-ceo-2", "required_role": "technical_ceo", "task_class": "a", "prompt": "x", "title": "t"}))
    sched = Scheduler(fleet, runner_dispatch(runner), SchedulerPolicy(poll_floor_s=0, poll_ceiling_s=60))
    t = asyncio.run(sched.tick())
    msg = state["task_result"].get("message", "")
    ok = "could not be determined" in msg and t.unknown_reset == ["claude_code:claude-fable-5-1"] and t.next_wake_s is None and t.ran == []
    return ScenarioResult("unknown_reset_no_polling", ok, f"msg={msg[:70]} wake={t.next_wake_s} unknown={t.unknown_reset}", check_invariants(fleet))


def scenario_review_rejection_cycle(tmp: Path) -> ScenarioResult:
    """Reviewer rejects twice, worker retries with feedback, third attempt accepted; lesson recorded; routing stats count the rejections."""
    clients = {"cheap/model": ScriptedClient([result(content="v1"), result(content="v2"), result(content="v3"), result(content="t2")]), "pricey/model": ScriptedClient([])}
    fleet = make_fleet(tmp, clients=clients, manager=[PLAN2, verdict("retry", 0.2, "wrong sign"), verdict("retry", 0.3, "still wrong sign"),
                                                      verdict("accept", 0.9), verdict("accept", 0.9)])
    state, _ = asyncio.run(submit(fleet, {"objective": "x"}, _policy()))
    r = state["objective_result"]
    prompts = [m.content for req in clients["cheap/model"].requests for m in req.messages if m.role == "user"]
    stats = fleet.telemetry.model_stats("coding_worker", "feature_coding").get("cheap/model", {})
    lessons = fleet.telemetry.top_lessons("coding_worker", "feature_coding")
    ok = r["status"] == "succeeded" and r["tasks"]["t1"]["attempts"] == 3 and "wrong sign" in prompts[1] and "v2" in prompts[2] \
        and stats.get("n") == 3 and stats.get("successes") == 1 and any("wrong sign" in l["text"] for l in lessons)
    return ScenarioResult("review_rejection_cycle", ok, f"attempts={r['tasks']['t1'].get('attempts')} stats={dict(stats) if stats else {}} lessons={len(lessons)}",
                          check_invariants(fleet))


def scenario_reassign_then_escalate(tmp: Path) -> ScenarioResult:
    """Worker fails 3x -> senior; senior's attempt is escalated (allowed reason, attempt>=2); CEO advises once;
    the SENIOR implements the decision and is accepted. The CEO never executes."""
    clients = {"cheap/model": ScriptedClient([result(content="bad")] * 3 + [result(content="t2")]), "pricey/model": ScriptedClient([])}
    mgr = [PLAN2] + [verdict("retry", 0.1, "no")] * 3 + [verdict("escalate", 0.2, "needs design decision", "architecture_decision"),
                                                            verdict("accept", 0.9), verdict("accept", 0.9)]
    fleet = make_fleet(tmp, clients=clients, manager=mgr, senior=["senior attempt", "senior attempt per CEO decision"], ceo=["CEO decision"])
    state, _ = asyncio.run(submit(fleet, {"objective": "x"}, _policy()))
    r = state["objective_result"]
    t1 = r["tasks"]["t1"]
    senior, ceo = fleet.runtimes["senior_engineer"], fleet.runtimes["technical_ceo"]
    ok = (r["status"] == "succeeded" and t1["role"] == "senior_engineer" and t1["attempts"] == 5 and len(ceo.prompts) == 1
          and len(senior.prompts) == 2 and "Technical CEO decision" in senior.prompts[1])
    return ScenarioResult("reassign_then_escalate", bool(ok), f"t1={t1} ceo_calls={len(ceo.prompts)} senior_calls={len(senior.prompts)}", check_invariants(fleet))


def scenario_approval_gate(tmp: Path) -> ScenarioResult:
    """A task flagged requires_approval does not run until approvals[task_id] is set."""
    clients = {"cheap/model": ScriptedClient([result(content="ran")]), "pricey/model": ScriptedClient([])}
    fleet = make_fleet(tmp, clients=clients, manager=[])
    req = {"id": "task-gate", "required_role": "coding_worker", "task_class": "refactor", "prompt": "drop table", "title": "risky", "requires_approval": True}
    s1, _ = asyncio.run(submit(fleet, req))
    sent_before = len(clients["cheap/model"].requests)
    s2, _ = asyncio.run(submit(fleet, req, state={"approvals": {"task-gate": True}}))
    ok = s1["task_result"]["status"] == "needs_approval" and sent_before == 0 and s2["task_result"]["status"] == "succeeded"
    return ScenarioResult("approval_gate", ok, f"before={s1['task_result']['status']} sent_before={sent_before} after={s2['task_result']['status']}",
                          check_invariants(fleet))


def scenario_many_objectives_soak(tmp: Path, n: int = 10) -> ScenarioResult:
    """n objectives back to back on one fleet: every task terminal, ledger==telemetry, caps hold, no leaks."""
    outcomes = []
    for i in range(n):
        outcomes += [result(content=f"o{i}-t1", cost=0.002), result(content=f"o{i}-t2", cost=0.002)]
    clients = {"cheap/model": ScriptedClient(outcomes), "pricey/model": ScriptedClient([])}
    mgr = []
    for _ in range(n):
        mgr += [PLAN2, verdict("accept"), verdict("accept")]
    fleet = make_fleet(tmp, clients=clients, manager=mgr, hard_cap=5, per_objective=0.5)
    statuses = []
    for i in range(n):
        st, _ = asyncio.run(submit(fleet, {"objective": f"objective {i}", "id": f"obj-{i}"}, _policy()))
        statuses.append(st["objective_result"]["status"])
    tasks = fleet.store.list()
    ok = all(s == "succeeded" for s in statuses) and len(tasks) == 2 * n and all(t.status == "succeeded" for t in tasks)
    v = check_invariants(fleet)
    return ScenarioResult("soak_10_objectives", ok and not v, f"objectives={statuses.count('succeeded')}/{n} tasks={len(tasks)} spend={fleet.router.guard.status()['spent_usd']}", v)


class CodexSeat(ScriptedRuntime):
    """Scripted Codex seat (provider=codex, name codex:<model>) for the board scenarios."""
    provider = "codex"

    def __init__(self, role: str, outcomes: list, model: str = "gpt-6.1-sol"):
        ScriptedRuntime.__init__(self, role, outcomes, model=model)
        self.name = f"codex:{model}"


def _board_rows(fleet) -> list[dict]:
    return fleet.telemetry._rows("SELECT task_class AS stage, manager_verdict AS outcome, retries AS rounds, error AS note FROM executions WHERE runtime_kind='board' ORDER BY id")


def scenario_board_two_seats_agree(tmp: Path) -> ScenarioResult:
    """Both seats available: plan reconciled in one round, both reviews unanimous, sign-off unanimous; every decision recorded."""
    clients = {"cheap/model": ScriptedClient([result("t1 done"), result("t2 done")]), "pricey/model": ScriptedClient([])}
    approve = json.dumps({"approve": True, "concerns": []})
    fleet = make_fleet(tmp, clients=clients, manager=[PLAN2, verdict("accept"), verdict("accept"), approve])
    fleet.runtimes["codex_manager"] = CodexSeat("codex_manager", [PLAN2, json.dumps({"agree": True}), verdict("accept"), verdict("accept"), approve])
    state, _ = asyncio.run(submit(fleet, {"objective": "build it", "sandbox_temp": True}, _policy())); r = state["objective_result"]
    rows = _board_rows(fleet)
    outcomes = [(x["stage"], x["outcome"]) for x in rows]
    ok = r.get("status") == "succeeded" and outcomes == [("plan", "unanimous"), ("evaluate", "unanimous"), ("evaluate", "unanimous"), ("sign_off", "unanimous")] \
        and fleet.runtimes["codex_manager"].outcomes == [] and (r.get("board") or [])[0] == "plan: unanimous (1 round)"
    return ScenarioResult("board_two_seats_agree", bool(ok), f"status={r.get('status')} outcomes={outcomes} board={r.get('board')}", check_invariants(fleet))


def scenario_board_codex_limited_single_vendor_then_back(tmp: Path) -> ScenarioResult:
    """The Codex seat is usage-limited (reset 1s away): the objective runs single-vendor on Claude, says so per decision, never
    calls Codex; after the reset the seat is available again and the next objective is decided jointly."""
    clients = {"cheap/model": ScriptedClient([result("t1 done"), result("t2 done"), result("t1 done"), result("t2 done")]), "pricey/model": ScriptedClient([])}
    approve = json.dumps({"approve": True, "concerns": []})
    fleet = make_fleet(tmp, clients=clients, manager=[PLAN2, verdict("accept"), verdict("accept"),            # objective 1: alone
                                                      PLAN2, verdict("accept"), verdict("accept"), approve])  # objective 2: with Codex
    codex = CodexSeat("codex_manager", [PLAN2, json.dumps({"agree": True}), verdict("accept"), verdict("accept"), approve])
    fleet.runtimes["codex_manager"] = codex
    fleet.availability.mark_limited(codex.name, resets_at=time.time() + 1.0, limit_type="weekly", reason="scenario")
    st1, _ = asyncio.run(submit(fleet, {"objective": "build it", "sandbox_temp": True}, _policy())); r1 = st1["objective_result"]
    rows1 = _board_rows(fleet)
    alone = r1.get("status") == "succeeded" and rows1 and all(x["outcome"] == "single_vendor" for x in rows1) \
        and all("codex_manager" in (x["note"] or "") for x in rows1) and codex.prompts == []
    time.sleep(1.1)
    st2, _ = asyncio.run(submit(fleet, {"objective": "build it again", "sandbox_temp": True}, _policy())); r2 = st2["objective_result"]
    rows2 = _board_rows(fleet)[len(rows1):]
    joint = r2.get("status") == "succeeded" and rows2 and all(x["outcome"] == "unanimous" for x in rows2) and len(codex.prompts) == 5
    ok = bool(alone and joint and fleet.availability.available(codex.name))
    return ScenarioResult("board_codex_limited_single_vendor_then_back", ok,
                          f"alone={[x['outcome'] for x in rows1]} joint={[x['outcome'] for x in rows2]} codex_calls={len(codex.prompts)}",
                          check_invariants(fleet))


def scenario_board_split_arbitrated_by_chairs(tmp: Path) -> ScenarioResult:
    """Managers split on a worker's output and keep disagreeing after reconsidering; both chairs accept; the task is accepted
    and the decision is recorded as arbitrated."""
    clients = {"cheap/model": ScriptedClient([result("t1 done"), result("t2 done")]), "pricey/model": ScriptedClient([])}
    approve = json.dumps({"approve": True, "concerns": []})
    fleet = make_fleet(tmp, clients=clients,
                       manager=[PLAN2, verdict("accept", 0.9), verdict("accept", 0.9), verdict("accept"), approve],
                       ceo=[verdict("accept", 0.85)])
    fleet.runtimes["codex_manager"] = CodexSeat("codex_manager", [PLAN2, json.dumps({"agree": True}), verdict("retry", 0.3, "x"), verdict("retry", 0.3, "x"),
                                                                   verdict("accept"), approve])
    fleet.runtimes["codex_chair"] = CodexSeat("codex_chair", [verdict("accept", 0.8)], model="gpt-6-astra")
    pol = _policy(); pol.consensus.disputes_enabled = False      # this scenario tests the chairs' arbitration; disputes have their own tests
    state, _ = asyncio.run(submit(fleet, {"objective": "build it", "sandbox_temp": True}, pol)); r = state["objective_result"]
    rows = _board_rows(fleet)
    ev = [x for x in rows if x["stage"] == "evaluate"]
    ok = r.get("status") == "succeeded" and ev and ev[0]["outcome"] == "arbitrated" and ev[0]["rounds"] == 1 and "chairs agreed" in (ev[0]["note"] or "") \
        and r["tasks"]["t1"]["attempts"] == 1
    return ScenarioResult("board_split_arbitrated_by_chairs", bool(ok), f"status={r.get('status')} evaluate={[(x['outcome'], x['rounds'], x['note']) for x in ev]}",
                          check_invariants(fleet))


SCENARIOS = [scenario_board_two_seats_agree, scenario_board_codex_limited_single_vendor_then_back, scenario_board_split_arbitrated_by_chairs,
             scenario_provider_outage, scenario_provider_down_fallthrough, scenario_budget_stop_mid_objective, scenario_gateway_402_is_final,
             scenario_usage_limit_and_resume, scenario_unknown_reset_no_polling, scenario_review_rejection_cycle, scenario_reassign_then_escalate,
             scenario_approval_gate, scenario_many_objectives_soak]


def run_scenario(fn, base: Path) -> ScenarioResult:
    d = base / fn.__name__
    d.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    try:
        r = fn(d)
    except Exception as e:  # noqa: BLE001 - a crash is a failed scenario, reported, not hidden
        r = ScenarioResult(fn.__name__, False, f"EXCEPTION {type(e).__name__}: {e}")
    r.duration_s = round(time.monotonic() - t0, 2)
    if r.violations:
        r.passed = False
    return r


def run_all(base: Path, log=print) -> list[ScenarioResult]:
    out = []
    for fn in SCENARIOS:
        r = run_scenario(fn, base)
        out.append(r)
        log(f"{'PASS' if r.passed else 'FAIL'}  {r.name:30s} {r.duration_s:5.2f}s  {r.evidence}" + (f"  VIOLATIONS={[(v.name, v.detail) for v in r.violations]}" if r.violations else ""))
    return out
