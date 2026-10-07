"""The board: Claude and Codex decide together (owner's direction 2026-10-07).

Seats are subscription-runtime roles. Managers (the department's lead role + the Codex manager seat) must agree on the
plan before workers start, must both accept each worker output, and must both sign off the integrated result. Chairs
(the CEO tier: Fable + the Codex chair) arbitrate splits; the tie-breaker (Fable) has the last word, so the system still
runs with Fable as sole CEO (ARCHITECTURE §1).

Degraded modes never stall the fleet on one vendor: a seat whose runtime is usage-limited (or whose Codex turn cap is
spent) drops out for that decision and the outcome is recorded as `single_vendor`; `strict: true` waits instead. With a
single seat every method does exactly what the pre-board pipeline did (one call), so measurements before the board stay
comparable and existing tests keep their call counts.

Every decision returns an Agreement {stage, outcome: unanimous | arbitrated | single_vendor | off, rounds, seats} that
the Manager records (telemetry row runtime_kind="board") and the receipt prints.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from mix_agents.providers.claude_runtime import RuntimeLimited

# call(role, prompt, *, task_id, task_class, objective_id) -> str   (the Manager's _runtime_call: availability, telemetry)
Call = Callable[..., Awaitable[str]]


@dataclass
class ConsensusPolicy:
    enabled: bool = True
    scope: str = "all"                  # all | builds
    managers: list[str] = field(default_factory=lambda: ["technical_manager", "codex_manager"])
    chairs: list[str] = field(default_factory=lambda: ["technical_ceo", "codex_chair"])
    tie_breaker: str = "technical_ceo"
    max_rounds: int = 2
    strict: bool = False
    codex_turns_per_objective: int = 30
    disputes_enabled: bool = True          # settle surviving review splits by experiment (agents/disputes.py)
    dispute_stages: list[str] = field(default_factory=lambda: ["evaluate"])
    dispute_judge: str = "technical_ceo"
    dispute_timeout_s: int = 120

    @classmethod
    def load(cls, path: Path) -> "ConsensusPolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("consensus") or {}
        seats = d.get("seats") or {}
        return cls(enabled=bool(d.get("enabled", True)), scope=str(d.get("scope", "all")),
                   managers=list(seats.get("managers") or ["technical_manager", "codex_manager"]),
                   chairs=list(seats.get("chairs") or ["technical_ceo", "codex_chair"]),
                   tie_breaker=str(d.get("tie_breaker", "technical_ceo")), max_rounds=int(d.get("max_rounds", 2)),
                   strict=bool(d.get("strict", False)), codex_turns_per_objective=int(d.get("codex_turns_per_objective", 30)),
                   disputes_enabled=bool((d.get("disputes") or {}).get("enabled", True)),
                   dispute_stages=list((d.get("disputes") or {}).get("stages") or ["evaluate"]),
                   dispute_judge=str((d.get("disputes") or {}).get("judge", "technical_ceo")),
                   dispute_timeout_s=int((d.get("disputes") or {}).get("experiment_timeout_s", 120)))


@dataclass
class Agreement:
    stage: str                    # plan | evaluate | sign_off | answer
    outcome: str                  # unanimous | arbitrated | single_vendor | off
    rounds: int = 0
    seats: list[str] = field(default_factory=list)
    note: str = ""
    subject: Any = None           # what was evaluated (objective / task title / question) -> decision log
    positions: dict = field(default_factory=dict)   # role -> that seat's position (plan keys, verdict, vote, correction)
    final: Any = None             # what was decided

    def human(self) -> str:
        s = f"{self.stage}: {self.outcome}"
        if self.rounds:
            s += f" ({self.rounds} round{'s' if self.rounds != 1 else ''})"
        if self.note:
            s += f" [{self.note}]"
        return s


def _json(text: str) -> dict:
    from mix_agents.agents.manager import parse_json_block
    return parse_json_block(text)


def _truthy(v: Any) -> bool:
    return v in (True, "true", "True", "yes", 1)


def _plan_summary(tasks: list[dict]) -> str:
    return "\n".join(f"- {t.get('key')} [{t.get('required_role')}] deps={t.get('depends_on') or []}: {t.get('title')}\n"
                     f"    {str(t.get('prompt', ''))[:400]}\n    accept: {t.get('acceptance_criteria') or []}" for t in tasks)


# ---- prompts -------------------------------------------------------------------------------------------------------
def reconcile_plan_prompt(objective: str, mine: list[dict], theirs: list[dict], objections: list[str]) -> str:
    return (f"Objective:\n{objective}\n\nYou are one of two Technical Managers (one Claude, one GPT) who must agree on the task plan "
            f"before any worker starts.\n\nYour own plan ({len(mine)} tasks):\n{_plan_summary(mine)}\n\n"
            f"The other manager's plan ({len(theirs)} tasks):\n{_plan_summary(theirs)}\n\n"
            + (f"Open objections from the other manager:\n- " + "\n- ".join(objections) + "\n\n" if objections else "")
            + "Harness rule to check in BOTH plans: a test_writing task may only touch files under tests/ (library edits by a test task are "
            "reverted); exports and wiring must sit in an implementation task the test task depends on. A plan that breaks this must not be agreed.\n"
            + "Decide: can the OTHER manager's plan be executed as it stands? Agree when it is small, self-contained, verifiable, "
            "with correct dependencies, and no worse than yours; a different but equally sound decomposition is NOT a reason to "
            "disagree. If you disagree, return the complete plan you endorse (worker tiers only; the same JSON task fields: key, "
            "title, task_class, required_role, prompt, acceptance_criteria, depends_on) and the concrete objections.\n"
            "Answer with ONLY a JSON object: {\"agree\": true | false, \"objections\": [\"...\"], \"guidance\": \"<= 120 words for the "
            "workers, optional\", \"tasks\": [ ... only when agree is false ... ]}")


def arbitrate_plan_prompt(objective: str, a: list[dict], b: list[dict], objections: list[str]) -> str:
    return (f"Objective:\n{objective}\n\nThe two Technical Managers (Claude and GPT) could not agree on a plan. You are a chair of the "
            f"board; decide.\n\nPlan A ({len(a)} tasks):\n{_plan_summary(a)}\n\nPlan B ({len(b)} tasks):\n{_plan_summary(b)}\n\n"
            f"Objections raised:\n- " + "\n- ".join(objections or ["(none recorded)"]) + "\n\n"
            "Pick A or B, or return a merged plan (worker tiers only, same JSON task fields). Prefer the plan whose tasks cheap "
            "workers can finish and the harness can verify.\n"
            "Answer with ONLY a JSON object: {\"choice\": \"A\" | \"B\" | \"merged\", \"tasks\": [ ... only for merged ... ], "
            "\"guidance\": \"<= 120 words, optional\"}")


def reconsider_verdict_prompt(own: dict, other: dict) -> str:
    return (f"You reviewed a worker's attempt and gave this verdict:\n{json.dumps(own)}\n\nThe other manager (a different model "
            f"family) reviewed the same attempt and evidence and gave:\n{json.dumps(other)}\n\n"
            "Reconsider on the evidence only. Change your verdict if the other reviewer's reasons are correct; keep it if they "
            "are not, and say why in feedback. Answer with ONLY the same JSON verdict object "
            "({\"verdict\": accept|retry|reassign|escalate, \"score\": 0..1, \"feedback\": \"...\", \"escalation_reason\": null|..., "
            "\"new_tasks\": []}).")


def arbitrate_verdict_prompt(review_prompt: str, a: dict, b: dict) -> str:
    return (review_prompt + "\n\nThe two Technical Managers split on this attempt:\nVerdict A: " + json.dumps(a) +
            "\nVerdict B: " + json.dumps(b) + "\n\nYou are a chair of the board. Decide on the evidence; answer with ONLY the same "
            "JSON verdict object.")


def sign_off_prompt(objective: str, tasks: list[dict], done: dict[str, str], evidence: dict | None) -> str:
    outs = "\n".join(f"- {k}: {str(v)[:500]}" for k, v in done.items())
    ev = ""
    if evidence:
        ev = (f"\nIntegration evidence (harness): tests executed={evidence.get('tests_executed', 0)} passed={evidence.get('tests_passed', 0)} "
              f"failed={evidence.get('tests_failed', 0)}" + (f"; audit {evidence.get('audit_verdict')}" if evidence.get("audit_verdict") else "")
              + (f"\nFiles changed: {', '.join(evidence.get('files_changed') or [])}" if evidence.get("files_changed") else "")
              + (f"\nDiff (truncated):\n{str(evidence.get('diff'))[:6000]}" if evidence.get("diff") else ""))
    return (f"Objective:\n{objective}\n\nPlan ({len(tasks)} tasks):\n{_plan_summary(tasks)}\n\nAccepted outputs:\n{outs}\n{ev}\n\n"
            "Final sign-off as a Technical Manager: does the integrated result deliver the objective? Judge the evidence, not the "
            "summaries. Approve unless something material is missing or wrong; list only concrete, fixable concerns.\n"
            "Answer with ONLY a JSON object: {\"approve\": true | false, \"concerns\": [\"...\"]}")


def answer_check_prompt(question: str, draft: str, context: str | None = None) -> str:
    return (f"User's question:\n{question}\n\nDraft answer (from a cheaper model):\n{draft}\n\n"
            + (f"Relevant files from the user's repository (read-only, current contents):\n{context}\n\n" if context else "")
            + "A draft that declines to answer, tells the user to look it up themselves, or claims it lacks access when the files are "
            "shown above is NOT an acceptable answer: disapprove and write the real answer from the files.\n"
            "You are one of two reviewing managers (Claude and GPT). Approve the draft unless it contains a MATERIAL error or omits "
            "something the question actually asked for. Style, length, extra nice-to-have detail and a different but equally correct "
            "framing are NOT reasons to disapprove (measured 2026-10-07: eager rewrites made every answer a 5-call arbitration). If you "
            "disapprove, return the corrected answer in full and name the material issues.\n"
            "Answer with ONLY a JSON object: {\"approve\": true | false, \"issues\": [\"...\"], \"answer\": \"full corrected answer, only when approve is false\"}")


def pick_answer_prompt(question: str, a: str, b: str) -> str:
    return (f"User's question:\n{question}\n\nTwo reviewers corrected a draft differently.\nAnswer A:\n{a}\n\nAnswer B:\n{b}\n\n"
            "You are a chair of the board. Pick the better answer. Return \"merged\" only when both have material errors the other fixes.\n"
            "Answer with ONLY a JSON object: {\"choice\": \"A\" | \"B\" | \"merged\", \"answer\": \"full merged answer, only for merged\"}")


def runtime_call(fleet: Any, dept: Any = None) -> Call:
    """A Board `call` for callers that are not the Manager (the chat entry point): availability check, telemetry row with the
    runtime's provider, limits re-raised. The Manager passes its own `_runtime_call` (same behaviour plus activity lines)."""
    async def _call(role: str, prompt: str, *, task_id: str, task_class: str, objective_id: str | None = None) -> str:
        from mix_agents.telemetry import ExecutionRecord
        rt = fleet.runtimes[role]
        rec = ExecutionRecord(task_id=task_id, parent_task_id=objective_id, agent_role=role, capability=role, model=rt.model,
                              provider=getattr(rt, "provider", "claude_code"), task_class=task_class, runtime_kind="subscription",
                              cost_source="subscription")
        if not fleet.availability.available(rt.name):
            st = fleet.store.runtime(rt.name)
            fleet.telemetry.write(rec.finish("escalated", error=st.human()))
            raise RuntimeLimited(rt.name, st.unavailable_until, st.limit_type, st.human())
        system = (dept.prompt(role) if dept is not None else "") or ""
        try:
            from mix_agents.providers.guarded import guarded_run
            res = await guarded_run(rt, prompt, system_prompt=system or None, allowed_tools=[], log=print)
        except RuntimeLimited as e:
            fleet.availability.mark_limited(e.runtime, resets_at=e.resets_at, limit_type=e.limit_type, reason=e.detail)
            fleet.telemetry.write(rec.finish("escalated", error=str(e)))
            raise
        except Exception as e:  # noqa: BLE001
            fleet.telemetry.write(rec.finish("failed", error=str(e)))
            raise
        rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
        fleet.telemetry.write(rec.finish("succeeded"))
        return res.text
    return _call


def _subject_of(review_prompt: str) -> dict:
    """The task line of a review prompt ("Task: <title>\nRole that did it: ...") plus a short head, for the decision log."""
    first = (review_prompt or "").splitlines()
    title = next((l[len("Task: "):] for l in first if l.startswith("Task: ")), "")
    return {"task": title or first[0][:200] if first else "", "prompt_head": (review_prompt or "")[:400]}


# ---- board ---------------------------------------------------------------------------------------------------------
class Board:
    def __init__(self, fleet: Any, policy: ConsensusPolicy, dept: Any, call: Call, decisions: Any = None):
        self.fleet, self.policy, self.dept, self.call = fleet, policy, dept, call
        self.codex_turns: dict[str, int] = {}        # objective_id -> Codex seat calls so far
        self.agreements: list[Agreement] = []
        if decisions is None:
            from mix_agents.agents.decisions import DecisionLog
            decisions = DecisionLog()
        self.decisions = decisions                   # every evaluation, in full, to state/local/board_decisions.jsonl
        self.failed: dict[str, str] = {}             # role -> why its last call failed (shown in the decision note)

    # ---- seats -----------------------------------------------------------------------------------------------------
    def _is_codex(self, role: str) -> bool:
        rt = self.fleet.runtimes.get(role)
        return getattr(rt, "provider", "claude_code") == "codex"

    def seats(self, kind: str, obj_id: str | None = None) -> tuple[list[str], list[str]]:
        """(available, dropped-with-reason). The department's lead/oversight role is always the first manager/chair seat."""
        want = list(self.policy.managers if kind == "managers" else self.policy.chairs)
        lead = self.dept.lead_role if kind == "managers" else self.dept.oversight_role
        if lead not in want:
            want.insert(0, lead)
        avail, dropped = [], []
        for role in want:
            rt = self.fleet.runtimes.get(role)
            if rt is None:
                continue                                   # not configured: not a seat, not a degradation
            if self._is_codex(role) and obj_id is not None and self.codex_turns.get(obj_id, 0) >= self.policy.codex_turns_per_objective:
                dropped.append(f"{role}: codex turn cap {self.policy.codex_turns_per_objective} reached")
                continue
            if not self.fleet.availability.available(rt.name):
                st = self.fleet.store.runtime(rt.name)
                if self.policy.strict:
                    raise RuntimeLimited(rt.name, st.unavailable_until, st.limit_type, st.human())
                dropped.append(f"{role}: {st.human()}")
                continue
            avail.append(role)
        return avail, dropped

    async def _ask(self, role: str, prompt: str, *, task_id: str, task_class: str, obj_id: str | None) -> str:
        if self._is_codex(role) and obj_id is not None:
            self.codex_turns[obj_id] = self.codex_turns.get(obj_id, 0) + 1
        return await self.call(role, prompt, task_id=task_id, task_class=task_class, objective_id=obj_id)

    async def _ask_both(self, roles: list[str], prompts: list[str], *, task_id: str, task_class: str, obj_id: str | None) -> list[str]:
        """Both seats in parallel. A seat that fails (timeout after diagnosis and repair, runtime error, usage limit) yields "" and
        the failure is remembered in self.failed[role]; the stage then treats that seat as unparseable -> single_vendor with the
        reason. A limit marks the runtime unavailable so later decisions skip the seat until the service's reset."""
        outs = await asyncio.gather(*[self._ask(r, p, task_id=f"{task_id}-{r}", task_class=task_class, obj_id=obj_id)
                                      for r, p in zip(roles, prompts)], return_exceptions=True)
        texts: list[str] = []
        for role, out in zip(roles, outs):
            if isinstance(out, BaseException):
                if isinstance(out, RuntimeLimited):
                    self.fleet.availability.mark_limited(out.runtime, resets_at=out.resets_at, limit_type=out.limit_type, reason=out.detail)
                self.failed[role] = f"{type(out).__name__}: {str(out)[:200]}"
                texts.append("")
            else:
                self.failed.pop(role, None)
                texts.append(out)
        if all(isinstance(o, BaseException) for o in outs):
            raise outs[0] if isinstance(outs[0], Exception) else RuntimeError(str(outs[0]))
        return texts

    def _record(self, ag: Agreement, *, task_id: str, obj_id: str | None) -> Agreement:
        self.agreements.append(ag)
        if ag.outcome == "off":
            return ag                                  # the board was not in play (one seat configured): nothing to record
        try:
            self.decisions.write(stage=ag.stage, outcome=ag.outcome, rounds=ag.rounds, seats=ag.positions, subject=ag.subject,
                                 final=ag.final, objective_id=obj_id, task_id=task_id, note=ag.note)
        except Exception:  # noqa: BLE001
            pass
        try:
            from mix_agents.telemetry import ExecutionRecord
            rec = ExecutionRecord(task_id=task_id, parent_task_id=obj_id, agent_role="board", capability=f"board:{ag.stage}", model="board",
                                  provider="board", task_class=ag.stage, runtime_kind="board", cost_source="none", retries=ag.rounds,
                                  manager_verdict=ag.outcome)
            self.fleet.telemetry.write(rec.finish("succeeded", error=ag.note or None))
        except Exception:  # noqa: BLE001 - recording never breaks a decision
            pass
        return ag

    def _single(self, stage: str, seats: list[str], dropped: list[str]) -> Agreement:
        """One seat decided. single_vendor when a configured peer dropped out (limited / capped); off when no peer is configured."""
        if not self.policy.enabled or not dropped:
            return Agreement(stage, "off", 0, seats)
        return Agreement(stage, "single_vendor", 0, seats, "; ".join(dropped))

    async def _chair_arbitration(self, prompt_for: Callable[[str], str], parse: Callable[[str], Any], *, task_id: str,
                                 task_class: str, obj_id: str | None, agree: Callable[[Any, Any], bool]) -> tuple[Any | None, str]:
        """Each available chair decides; agreement between chairs wins, else the tie-breaker's decision. (None, note) when no chair."""
        chairs, dropped = self.seats("chairs", obj_id)
        if not chairs:
            return None, "no chair available" + (f" ({'; '.join(dropped)})" if dropped else "")
        texts = await self._ask_both(chairs, [prompt_for(c) for c in chairs], task_id=task_id, task_class=task_class, obj_id=obj_id)
        decisions = []
        for c, t in zip(chairs, texts):
            try:
                decisions.append((c, parse(t)))
            except ValueError:
                continue
        if not decisions:
            return None, "chairs' answers unparseable"
        if len(decisions) == 1:
            return decisions[0][1], f"chair {decisions[0][0]} decided"
        if agree(decisions[0][1], decisions[1][1]):
            return decisions[0][1], "chairs agreed"
        tb = next((d for c, d in decisions if c == self.policy.tie_breaker), decisions[0][1])
        return tb, f"chairs split; {self.policy.tie_breaker} decided"

    # ---- 1. plan -----------------------------------------------------------------------------------------------------
    async def decide_plan(self, objective: str, context: str | None, max_tasks: int, *, task_id: str, obj_id: str):
        """-> (Plan, Agreement). Single seat: one decompose call, exactly the pre-board pipeline."""
        from mix_agents.agents.manager import Plan
        decompose = self.dept.prompt_fns["decompose"]
        managers, dropped = self.seats("managers", obj_id)
        if not managers:
            raise RuntimeLimited("board", None, None, "no manager seat available: " + "; ".join(dropped))
        if len(managers) == 1 or not self.policy.enabled:
            text = await self._ask(managers[0], decompose(objective, context, max_tasks), task_id=task_id, task_class="decompose", obj_id=obj_id)
            plan = Plan.parse(text, max_tasks, self.dept)
            ag = self._single("plan", managers, dropped)
            ag.subject, ag.positions, ag.final = {"objective": objective}, {managers[0]: [t['key'] for t in plan.tasks]}, [t['key'] for t in plan.tasks]
            return plan, self._record(ag, task_id=task_id, obj_id=obj_id)
        lead, peer = managers[0], managers[1]
        texts = await self._ask_both([lead, peer], [decompose(objective, context, max_tasks)] * 2, task_id=task_id, task_class="decompose", obj_id=obj_id)
        plans: dict[str, Plan | None] = {}
        for role, t in zip((lead, peer), texts):
            try:
                plans[role] = Plan.parse(t, max_tasks, self.dept)
            except ValueError:
                plans[role] = None
        if plans[lead] is None and plans[peer] is None:
            raise ValueError("neither manager produced a parseable plan")
        if plans[lead] is None or plans[peer] is None:
            ok = lead if plans[lead] is not None else peer
            bad = peer if ok == lead else lead
            return plans[ok], self._record(Agreement("plan", "single_vendor", 0, [ok], f"{bad}: {self.failed.get(bad, 'plan unparseable')}",
                                                     subject={"objective": objective}, positions={ok: [t['key'] for t in plans[ok].tasks]},
                                                     final=[t['key'] for t in plans[ok].tasks]), task_id=task_id, obj_id=obj_id)
        # reconcile: the peer judges the lead's plan first, then they alternate
        current, current_owner = plans[lead], lead
        other, other_owner = plans[peer], peer
        objections: list[str] = []
        guidance: list[str] = []
        rounds = 0
        for _ in range(self.policy.max_rounds):
            rounds += 1
            text = await self._ask(other_owner, reconcile_plan_prompt(objective, other.tasks, current.tasks, objections),
                                   task_id=f"{task_id}-reconcile{rounds}", task_class="plan_reconcile", obj_id=obj_id)
            try:
                d = _json(text)
            except ValueError:
                d = {"agree": True}
            if str(d.get("guidance") or "").strip():
                guidance.append(str(d["guidance"]).strip())
            if _truthy(d.get("agree")):
                plan = current
                self._apply_guidance(plan, guidance)
                return plan, self._record(Agreement("plan", "unanimous", rounds, [lead, peer], subject={"objective": objective},
                                                    positions={lead: [t['key'] for t in plans[lead].tasks], peer: [t['key'] for t in plans[peer].tasks],
                                                               "agreed_on": f"{current_owner}'s proposal", "guidance": guidance},
                                                    final=[t['key'] for t in plan.tasks]), task_id=task_id, obj_id=obj_id)
            objections = [str(o) for o in (d.get("objections") or [])][:8]
            if d.get("tasks"):
                try:
                    revised = Plan.parse(json.dumps({"tasks": d["tasks"]}), max_tasks, self.dept)
                except ValueError:
                    revised = other
            else:
                revised = other
            # the revision becomes the proposal; the previous proposer judges it next
            current, current_owner, other, other_owner = revised, other_owner, current, current_owner
        # arbitration
        a, b = plans[lead], current if current_owner != lead else other
        def parse_choice(t: str):
            d = _json(t)
            ch = str(d.get("choice", "")).upper()
            if ch == "A":
                return ("A", a)
            if ch == "B":
                return ("B", b)
            if d.get("tasks"):
                return ("merged", Plan.parse(json.dumps({"tasks": d["tasks"]}), max_tasks, self.dept))
            raise ValueError("no choice")
        decision, note = await self._chair_arbitration(lambda c: arbitrate_plan_prompt(objective, a.tasks, b.tasks, objections), parse_choice,
                                                       task_id=f"{task_id}-arbitrate", task_class="plan_arbitration", obj_id=obj_id,
                                                       agree=lambda x, y: x[0] == y[0] and x[0] != "merged")
        plan = decision[1] if decision else a
        self._apply_guidance(plan, guidance)
        return plan, self._record(Agreement("plan", "arbitrated", rounds, [lead, peer], note if decision else f"{note}; lead's plan stands",
                                            subject={"objective": objective},
                                            positions={lead: [t['key'] for t in a.tasks], peer: [t['key'] for t in b.tasks], "objections": objections,
                                                       "chairs_choice": decision[0] if decision else None},
                                            final=[t['key'] for t in plan.tasks]), task_id=task_id, obj_id=obj_id)

    @staticmethod
    def _apply_guidance(plan, guidance: list[str]) -> None:
        g = "\n".join(dict.fromkeys(x for x in guidance if x))[:1200]
        if g:
            for t in plan.tasks:
                t["prompt"] = t["prompt"] + f"\n\nBoard guidance for this plan:\n{g}"

    # ---- 2. evaluate -------------------------------------------------------------------------------------------------
    async def evaluate(self, review_prompt: str, *, task_id: str, obj_id: str, sandbox_root: str | None = None,
                       context_files: dict[str, str] | None = None):
        """-> (Verdict, Agreement). Both managers review the same evidence; both must accept. A split that survives the reconsider
        round is settled by experiment when a sandbox exists (Board._dispute), else by the chairs."""
        from mix_agents.agents.manager import Verdict
        managers, dropped = self.seats("managers", obj_id)
        if not managers:
            raise RuntimeLimited("board", None, None, "no manager seat available: " + "; ".join(dropped))
        if len(managers) == 1 or not self.policy.enabled:
            text = await self._ask(managers[0], review_prompt, task_id=task_id, task_class="review", obj_id=obj_id)
            v = Verdict.parse(text, tier="final")
            ag = self._single("evaluate", managers, dropped)
            ag.subject, ag.positions, ag.final = _subject_of(review_prompt), {managers[0]: self._vdict(v)}, self._vdict(v)
            return v, self._record(ag, task_id=task_id, obj_id=obj_id)
        lead, peer = managers[0], managers[1]
        texts = await self._ask_both([lead, peer], [review_prompt] * 2, task_id=task_id, task_class="review", obj_id=obj_id)
        verdicts: dict[str, Verdict | None] = {}
        for role, t in zip((lead, peer), texts):
            try:
                verdicts[role] = Verdict.parse(t, tier="board")
            except ValueError:
                verdicts[role] = None
        if verdicts[lead] is None and verdicts[peer] is None:
            raise ValueError("neither manager produced a parseable verdict")
        if verdicts[lead] is None or verdicts[peer] is None:
            ok = lead if verdicts[lead] is not None else peer
            bad = peer if ok == lead else lead
            return verdicts[ok], self._record(Agreement("evaluate", "single_vendor", 0, [ok], f"{bad}: {self.failed.get(bad, 'verdict unparseable')}",
                                                        subject=_subject_of(review_prompt), positions={ok: self._vdict(verdicts[ok])},
                                                        final=self._vdict(verdicts[ok])), task_id=task_id, obj_id=obj_id)
        rounds = 0
        first = {r: self._vdict(verdicts[r]) for r in (lead, peer)}       # positions before any reconsideration (who changed their mind)
        if self._split(verdicts[lead], verdicts[peer]):
            rounds = 1
            own = {r: self._vdict(verdicts[r]) for r in (lead, peer)}
            texts = await self._ask_both([lead, peer], [reconsider_verdict_prompt(own[lead], own[peer]), reconsider_verdict_prompt(own[peer], own[lead])],
                                         task_id=f"{task_id}-reconsider", task_class="review_reconsider", obj_id=obj_id)
            for role, t in zip((lead, peer), texts):
                try:
                    verdicts[role] = Verdict.parse(t, tier="board")
                except ValueError:
                    pass
        if not self._split(verdicts[lead], verdicts[peer]):
            merged = self._merge_verdicts(verdicts[lead], verdicts[peer])
            positions = {lead: self._vdict(verdicts[lead]), peer: self._vdict(verdicts[peer])}
            if rounds:
                positions["first_round"] = first
                changed = [r for r in (lead, peer) if (first[r]["verdict"] == "accept") != (positions[r]["verdict"] == "accept")]
                positions["changed_mind"] = changed
            return merged, self._record(Agreement("evaluate", "unanimous", rounds, [lead, peer], subject=_subject_of(review_prompt),
                                                  positions=positions, final=self._vdict(merged),
                                                  note=(f"{', '.join(changed)} changed position after reconsidering" if rounds and changed else "")),
                                        task_id=task_id, obj_id=obj_id)
        a, b = self._vdict(verdicts[lead]), self._vdict(verdicts[peer])
        if self.policy.disputes_enabled and "evaluate" in self.policy.dispute_stages and sandbox_root:
            resolved = await self._dispute(review_prompt, {lead: verdicts[lead], peer: verdicts[peer]}, sandbox_root, context_files,
                                           task_id=task_id, obj_id=obj_id)
            if resolved is not None:
                v, dispute_id, supported, resolved_argument = resolved
                v.new_tasks = v.new_tasks or verdicts[lead].new_tasks or verdicts[peer].new_tasks
                return v, self._record(Agreement("evaluate", "resolved_by_experiment", rounds + 1, [lead, peer],
                                                 f"dispute {dispute_id}: evidence supported {supported}; {resolved_argument[:160]}",
                                                 subject=_subject_of(review_prompt), positions={lead: a, peer: b, "dispute_id": dispute_id},
                                                 final=self._vdict(v)), task_id=task_id, obj_id=obj_id)
        decision, note = await self._chair_arbitration(lambda c: arbitrate_verdict_prompt(review_prompt, a, b), lambda t: Verdict.parse(t, tier="chair"),
                                                       task_id=f"{task_id}-arbitrate", task_class="review_arbitration", obj_id=obj_id,
                                                       agree=lambda x, y: (x.verdict == "accept") == (y.verdict == "accept"))
        v = decision if decision else verdicts[lead]
        if decision is None:
            note += "; lead's verdict stands"
        v.new_tasks = v.new_tasks or verdicts[lead].new_tasks or verdicts[peer].new_tasks
        return v, self._record(Agreement("evaluate", "arbitrated", rounds, [lead, peer], note, subject=_subject_of(review_prompt),
                                         positions={lead: a, peer: b}, final=self._vdict(v)), task_id=task_id, obj_id=obj_id)

    async def _dispute(self, review_prompt: str, verdicts: dict, sandbox_root: str, context_files: dict[str, str] | None, *,
                       task_id: str, obj_id: str | None):
        """Hypotheses -> judge's design review -> harness runs the experiments -> judge concludes -> verdict. Returns
        (Verdict, dispute_id, supported_role, resolved_argument) or None when inconclusive / not possible (chairs then arbitrate).
        The whole procedure is written to the dispute log whatever the outcome."""
        import asyncio as _a
        from mix_agents.agents.disputes import (DisputeLog, DisputeRecord, ExperimentResult, Hypothesis, hypothesis_prompt,
                                                judge_design_prompt, judge_results_prompt, new_dispute_id, parse_hypothesis, run_experiment)
        from mix_agents.agents.manager import Verdict
        from pathlib import Path
        roles = list(verdicts)
        lead, peer = roles[0], roles[1]
        chairs, _dropped = self.seats("chairs", obj_id)
        judge = self.policy.dispute_judge if self.policy.dispute_judge in chairs else (chairs[0] if chairs else None)
        if judge is None:
            return None
        t0 = time.monotonic()
        rec = DisputeRecord(id=new_dispute_id(), stage="evaluate", objective_id=obj_id, task_id=task_id,
                            question={"subject": _subject_of(review_prompt).get("task", ""), "verdicts": {r: self._vdict(v) for r, v in verdicts.items()}})
        log = DisputeLog()
        try:
            # 1. hypotheses, in parallel
            own = {r: self._vdict(v) for r, v in verdicts.items()}
            texts = await self._ask_both([lead, peer], [hypothesis_prompt(review_prompt, own[lead], own[peer], context_files),
                                                        hypothesis_prompt(review_prompt, own[peer], own[lead], context_files)],
                                         task_id=f"{task_id}-dispute-h", task_class="dispute_hypothesis", obj_id=obj_id)
            hyps: dict[str, Hypothesis] = {}
            for role, text in zip((lead, peer), texts):
                h = parse_hypothesis(role, text)
                if h is not None:
                    hyps[role] = h
            rec.hypotheses = {r: h.__dict__ for r, h in hyps.items()}
            if not hyps:
                rec.conclusion = {"supported": "neither", "reasoning": "no seat produced a runnable hypothesis"}
                rec.resolution = {"outcome": "inconclusive"}
                return None
            # 2. design review by the judge
            subject = review_prompt[:6000]
            jt = await self._ask(judge, judge_design_prompt(subject, hyps, context_files), task_id=f"{task_id}-dispute-design", task_class="dispute_design", obj_id=obj_id)
            try:
                design = _json(jt)
            except ValueError:
                design = {r: {"valid": True, "reason": "judge's answer unparseable; design accepted as written"} for r in hyps}
            review = {}
            for role, h in list(hyps.items()):
                d = design.get(role) or {}
                valid = _truthy(d.get("valid", True))
                review[role] = {"valid": valid, "reason": str(d.get("reason") or "")}
                if valid and str(d.get("amended_code") or "").strip():
                    h.code = str(d["amended_code"]); review[role]["amended"] = True
                if not valid:
                    hyps.pop(role)
            rec.procedure = {"judge": judge, "design_review": review,
                             "run_command": f"python -m pytest -q -v -p no:cacheprovider _dispute/<test>  (in the task sandbox; _dispute/ removed afterwards)"}
            if not hyps:
                rec.conclusion = {"supported": "neither", "reasoning": "the judge rejected every experiment: " + "; ".join(f"{r}: {v['reason']}" for r, v in review.items())}
                rec.resolution = {"outcome": "inconclusive"}
                return None
            # 3. run the experiments (harness, sandbox, sequential: they share the workspace)
            loop = _a.get_running_loop()
            results: list[ExperimentResult] = []
            for h in hyps.values():
                r = await loop.run_in_executor(None, lambda h=h: run_experiment(Path(sandbox_root), h, timeout_s=self.policy.dispute_timeout_s))
                results.append(r)
            rec.experiments = [r.__dict__ for r in results]
            if all(r.outcome == "error" for r in results):
                rec.conclusion = {"supported": "neither", "reasoning": "no experiment could run: " + " | ".join(r.exit_text[-200:] for r in results)}
                rec.resolution = {"outcome": "inconclusive"}
                return None
            # 4. the judge concludes from the results
            ct = await self._ask(judge, judge_results_prompt(subject, hyps, results, own), task_id=f"{task_id}-dispute-verdict", task_class="dispute_verdict", obj_id=obj_id)
            try:
                c = _json(ct)
                v = Verdict.parse(json.dumps(c.get("verdict") or {}), tier="experiment")
            except ValueError as e:
                rec.conclusion = {"supported": "neither", "reasoning": f"judge's conclusion unparseable: {e}"}
                rec.resolution = {"outcome": "inconclusive"}
                return None
            supported = str(c.get("supported") or "neither")
            rec.conclusion = {"supported": supported, "reasoning": str(c.get("reasoning") or "")}
            rec.resolution = {"outcome": "resolved_by_experiment", "verdict": self._vdict(v), "resolved_argument": str(c.get("resolved_argument") or "")}
            return v, rec.id, supported, str(c.get("resolved_argument") or rec.conclusion["reasoning"])
        finally:
            rec.duration_s = round(time.monotonic() - t0, 1)
            try:
                log.write(rec)
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def _split(a, b) -> bool:
        return (a.verdict == "accept") != (b.verdict == "accept")

    @staticmethod
    def _vdict(v) -> dict:
        return {"verdict": v.verdict, "score": v.score, "feedback": v.feedback, "escalation_reason": v.escalation_reason, "new_tasks": v.new_tasks}

    @staticmethod
    def _merge_verdicts(a, b):
        from mix_agents.agents.manager import Verdict
        if a.verdict == "accept":
            fb = a.feedback if a.feedback == b.feedback else " | ".join(x for x in (a.feedback, b.feedback) if x)
            return Verdict("accept", min(a.score, b.score), fb[:2000], None, a.new_tasks or b.new_tasks, tier="board")
        # both rejected: the lead's kind of rejection, the union of reasons (deduplicated, capped)
        parts = [x.strip() for x in (a.feedback, b.feedback) if x and x.strip()]
        fb = parts[0] if len(parts) == 1 or (len(parts) == 2 and parts[0] == parts[1]) else "\n".join(f"- {p}" for p in parts)
        return Verdict(a.verdict, min(a.score, b.score), fb[:3000], a.escalation_reason or b.escalation_reason, a.new_tasks or b.new_tasks, tier="board")

    # ---- 3. sign-off -------------------------------------------------------------------------------------------------
    async def sign_off(self, objective: str, tasks: list[dict], done: dict[str, str], evidence: dict | None, *, task_id: str, obj_id: str):
        """-> (approved: bool, concerns: list[str], Agreement). Runs only with two manager seats (single seat = today's pipeline,
        where the lead already evaluated every task)."""
        managers, dropped = self.seats("managers", obj_id)
        if len(managers) < 2 or not self.policy.enabled:
            ag = self._single("sign_off", managers, dropped)
            ag.subject, ag.final = {"objective": objective, "tasks": [t.get('key') for t in tasks]}, "skipped (single seat)"
            return True, [], self._record(ag, task_id=task_id, obj_id=obj_id)
        lead, peer = managers[0], managers[1]
        prompt = sign_off_prompt(objective, tasks, done, evidence)
        texts = await self._ask_both([lead, peer], [prompt] * 2, task_id=task_id, task_class="sign_off", obj_id=obj_id)
        votes: dict[str, tuple[bool, list[str]]] = {}
        for role, t in zip((lead, peer), texts):
            try:
                d = _json(t)
                votes[role] = (_truthy(d.get("approve")), [str(c) for c in (d.get("concerns") or [])][:8])
            except ValueError:
                votes[role] = (True, [])
        rounds = 0
        if votes[lead][0] != votes[peer][0]:
            rounds = 1
            concerns = votes[lead][1] + votes[peer][1]
            follow = prompt + ("\n\nThe other manager raised these concerns:\n- " + "\n- ".join(concerns) +
                               "\n\nReconsider on the evidence; approve only if they are not material.")
            texts = await self._ask_both([lead, peer], [follow] * 2, task_id=f"{task_id}-reconsider", task_class="sign_off_reconsider", obj_id=obj_id)
            for role, t in zip((lead, peer), texts):
                try:
                    d = _json(t)
                    votes[role] = (_truthy(d.get("approve")), [str(c) for c in (d.get("concerns") or [])][:8])
                except ValueError:
                    pass
        concerns = list(dict.fromkeys(votes[lead][1] + votes[peer][1]))
        subj = {"objective": objective, "tasks": [t.get('key') for t in tasks],
                "integration": {k: (evidence or {}).get(k) for k in ("tests_executed", "tests_passed", "tests_failed", "audit_verdict")}}
        if votes[lead][0] == votes[peer][0]:
            return votes[lead][0], concerns, self._record(Agreement("sign_off", "unanimous", rounds, [lead, peer], subject=subj,
                                                                    positions={r: {"approve": v[0], "concerns": v[1]} for r, v in votes.items()},
                                                                    final={"approve": votes[lead][0], "concerns": concerns}), task_id=task_id, obj_id=obj_id)
        decision, note = await self._chair_arbitration(
            lambda c: prompt + f"\n\nThe managers split: {lead} approve={votes[lead][0]}, {peer} approve={votes[peer][0]}; concerns: {concerns}. "
                      "You are a chair of the board: decide. Answer with ONLY {\"approve\": true | false, \"concerns\": [...]}",
            lambda t: _truthy(_json(t).get("approve")), task_id=f"{task_id}-arbitrate", task_class="sign_off_arbitration", obj_id=obj_id,
            agree=lambda x, y: x == y)
        approved = decision if decision is not None else votes[lead][0]
        if decision is None:
            note += "; lead's vote stands"
        return approved, concerns, self._record(Agreement("sign_off", "arbitrated", rounds, [lead, peer], note, subject=subj,
                                                          positions={r: {"approve": v[0], "concerns": v[1]} for r, v in votes.items()},
                                                          final={"approve": approved, "concerns": concerns}), task_id=task_id, obj_id=obj_id)

    # ---- 4. answers ----------------------------------------------------------------------------------------------------
    async def check_answer(self, question: str, draft: str, *, task_id: str, context: str | None = None):
        """-> (answer, Agreement | None). Both managers check a cheap draft; None when the full board is not available (the
        cheap verified path stands: the point of the check is the cross-vendor second opinion)."""
        if not self.policy.enabled or self.policy.scope != "all":
            return draft, None
        managers, dropped = self.seats("managers", None)
        if len(managers) < 2:
            return draft, None
        lead, peer = managers[0], managers[1]
        texts = await self._ask_both([lead, peer], [answer_check_prompt(question, draft, context)] * 2, task_id=task_id, task_class="answer_check", obj_id=None)
        views: dict[str, tuple[bool, str]] = {}
        for role, t in zip((lead, peer), texts):
            try:
                d = _json(t)
                views[role] = (_truthy(d.get("approve")), str(d.get("answer") or "").strip())
            except ValueError:
                views[role] = (True, "")
        subj = {"question": question, "draft": draft}
        if views[lead][0] and views[peer][0]:
            return draft, self._record(Agreement("answer", "unanimous", 0, [lead, peer], subject=subj,
                                                 positions={lead: "approved the draft", peer: "approved the draft"}, final=draft), task_id=task_id, obj_id=None)
        corrections = {r: v[1] for r, v in views.items() if not v[0] and v[1]}
        if len(corrections) == 1:
            # one corrected: the other confirms the correction
            who, text = next(iter(corrections.items()))
            other = peer if who == lead else lead
            t = await self._ask(other, answer_check_prompt(question, text, context), task_id=f"{task_id}-confirm", task_class="answer_check", obj_id=None)
            try:
                d = _json(t)
                ok, alt = _truthy(d.get("approve")), str(d.get("answer") or "").strip()
            except ValueError:
                ok, alt = True, ""
            if ok or not alt:
                return text, self._record(Agreement("answer", "unanimous", 1, [lead, peer], subject=subj,
                                                    positions={who: {"corrected": text}, other: "approved the correction"}, final=text), task_id=task_id, obj_id=None)
            corrections = {who: text, other: alt}
        if not corrections:
            return draft, self._record(Agreement("answer", "unanimous", 0, [lead, peer], "disapproved without a correction; draft kept", subject=subj,
                                                 positions={r: ("approved" if v[0] else "disapproved, no correction") for r, v in views.items()}, final=draft),
                                       task_id=task_id, obj_id=None)
        a, b = corrections.get(lead, draft), corrections.get(peer, draft)

        def parse_pick(t: str):
            d = _json(t)
            ch = str(d.get("choice", "")).upper()
            if ch == "A":
                return ("A", a)
            if ch == "B":
                return ("B", b)
            if str(d.get("answer") or "").strip():
                return ("merged", str(d["answer"]).strip())
            raise ValueError("no choice")
        # chairs agree when they pick the same letter (free text never matches verbatim; measured 2026-10-07: 12/13 false splits)
        decision, note = await self._chair_arbitration(lambda c: pick_answer_prompt(question, a, b), parse_pick,
                                                       task_id=f"{task_id}-arbitrate", task_class="answer_arbitration", obj_id=None,
                                                       agree=lambda x, y: x[0] == y[0] and x[0] != "merged")
        final = decision[1] if decision else a
        if decision is None:
            note += "; lead's answer stands"
        return final, self._record(Agreement("answer", "arbitrated", 1, [lead, peer], note, subject=subj,
                                             positions={lead: {"corrected": a}, peer: {"corrected": b}, "chairs_choice": decision[0] if decision else None},
                                             final=final), task_id=task_id, obj_id=None)
