"""System invariants that must hold after any run, live or offline.

Each check reads the stores directly. A Violation is a fact about recorded
state, not an opinion.
"""
from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class Violation:
    name: str
    detail: str


TERMINAL = {"succeeded", "failed", "escalated", "budget_blocked", "cancelled", "needs_approval", "waiting_runtime", "queued"}


def check_invariants(fleet, *, stale_after_s: float = 900.0, since: float | None = None) -> list[Violation]:
    """`since` scopes the ledger/telemetry reconciliation to rows recorded after that timestamp
    (use it for live soaks on a store that also holds history from before the current schema)."""
    v: list[Violation] = []
    guard = fleet.router.guard
    ts = fleet.telemetry
    now = time.time()
    since = since or 0.0

    # 1. no reservation leaks
    st = guard.status()
    if st["reserved_usd"] > 1e-12:
        v.append(Violation("reservation_leak", f"reserved_usd={st['reserved_usd']}"))

    # 2. spend never exceeds the project cap
    if st["spent_usd"] > st["hard_cap_usd"] + 1e-9:
        v.append(Violation("project_cap_exceeded", f"spent {st['spent_usd']} > cap {st['hard_cap_usd']}"))

    # 3. per-task and per-objective caps respected in the ledger
    # connectivity checks (scripts/check_*.py) write ledger lines by design without telemetry
    rows = [r for r in guard._read_ledger() if float(r.get("ts") or 0) >= since and r.get("purpose") != "connectivity_check"]
    by_task: dict[str, float] = {}
    by_obj: dict[str, float] = {}
    for r in rows:
        by_task[r.get("task_id")] = by_task.get(r.get("task_id"), 0.0) + float(r.get("cost_usd") or 0)
        if r.get("objective_id"):
            by_obj[r["objective_id"]] = by_obj.get(r["objective_id"], 0.0) + float(r.get("cost_usd") or 0)
    for t, c in by_task.items():
        if c > guard.per_task_cap + 1e-9:
            v.append(Violation("task_cap_exceeded", f"task {t} spent {c:.6f} > {guard.per_task_cap}"))
    if guard.per_objective_cap is not None:
        for o, c in by_obj.items():
            if c > guard.per_objective_cap + 1e-9:
                v.append(Violation("objective_cap_exceeded", f"objective {o} spent {c:.6f} > {guard.per_objective_cap}"))

    # 4. ledger and telemetry agree on API cost (exclude aggregate rows that duplicate their rounds)
    if hasattr(ts, "read_all"):
        tele = [r for r in ts.read_all() if float(r.get("started_at") or 0) >= since]
        with_rounds = {(r["task_id"], r["agent_role"]) for r in tele if r.get("source") == "round"}
        tele_cost = sum(float(r.get("cost_usd") or 0) for r in tele
                        if r.get("runtime_kind") == "api" and (r.get("source") == "round" or (r["task_id"], r["agent_role"]) not in with_rounds))
        ledger_cost = sum(float(r.get("cost_usd") or 0) for r in rows)
        if abs(tele_cost - ledger_cost) > 1e-6:
            v.append(Violation("ledger_telemetry_mismatch", f"telemetry {tele_cost:.6f} vs ledger {ledger_cost:.6f}"))
        # 5. subscription rows never carry API cost
        for r in tele:
            if r.get("runtime_kind") == "subscription" and r.get("cost_usd"):
                v.append(Violation("subscription_charged", f"{r['task_id']} cost {r['cost_usd']}"))

    # 6. every task is in a known status; nothing stuck 'running' beyond stale_after_s
    for t in fleet.store.list():
        if t.status not in TERMINAL and t.status != "running":
            v.append(Violation("unknown_status", f"{t.id} {t.status}"))
        if t.status == "running" and now - t.updated_at > stale_after_s:
            v.append(Violation("stuck_running", f"{t.id} running for {now - t.updated_at:.0f}s"))

    # 7. activity rows: no 'running' agent without a fresh heartbeat
    if hasattr(ts, "activities"):
        for a in ts.activities(since_s=86400):
            if a["status"] == "running" and now - a["updated_at"] > stale_after_s:
                v.append(Violation("stale_activity", f"{a['task_id']} {a['role']} running {now - a['updated_at']:.0f}s"))

    # 8. runtime availability rows are consistent (unavailable implies a reason; unknown_reset implies no timestamp)
    for r in fleet.store.runtimes():
        if r.status == "unavailable" and r.unavailable_until is None:
            v.append(Violation("runtime_state", f"{r.name} unavailable without reset timestamp"))
        if r.status == "unknown_reset" and r.unavailable_until is not None:
            v.append(Violation("runtime_state", f"{r.name} unknown_reset with timestamp"))
    return v
