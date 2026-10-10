"""Technical Manager loop as an ADK agent.

objective -> (resume checkpoint or) decompose on the Manager runtime
  -> for each task in dependency order, bounded by the budget profile:
       dispatch to a worker/senior sub-agent (sandboxed, evidence collected by the harness)
       -> two-tier review: cheap screener first; the Manager (Opus) confirms only attempts the screener accepts
       -> accept | retry (same role, with feedback) | reassign (chain) | escalate (CEO advises once, never executes)
       -> reviews may add follow-up tasks (replanning from results)
  -> integration check (full workspace test run) -> replan fix tasks if it fails (bounded)
  -> objective_result in session state; every step checkpointed so a restart resumes.

Budget stops and runtime limits end the loop immediately with a clear status and a resumable checkpoint.
"""
from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.genai import types

from mix_agents.agents.board import Agreement, Board, ConsensusPolicy
from mix_agents.agents.lessons import lessons_block, record_rejection
from mix_agents.departments import Department, load_department
from mix_agents.agents.prompts import (ceo_integration_prompt, ceo_plan_review_prompt,
    ROLE_PROMPTS, SCREENER_SYSTEM, decompose_prompt, replan_prompt, review_prompt, worker_prompt_with_feedback,
)
from mix_agents.budgets import BudgetExceeded
from mix_agents.providers import Message
from mix_agents.providers.base import ProviderError
from mix_agents.providers.claude_runtime import RuntimeLimited
from mix_agents.routing import NoEligibleCandidate
from mix_agents.state import Task

_JSON_RE = re.compile(r"\{.*\}", re.S)
PLAN_ROLES = load_department("engineering").plan_roles   # default; the Manager validates against its department


def parse_json_block(text: str) -> dict:
    """Accept bare JSON or JSON inside ```fences```; raise ValueError otherwise."""
    m = _JSON_RE.search(text or "")
    if not m:
        raise ValueError("no JSON object in text")
    return json.loads(m.group(0))


log = logging.getLogger(__name__)
ESCALATE_STREAK_STOP = 3
_FLEET_TASK = re.compile(r"\b(mix[_-]?agents|the fleet|fleet\b|harness|sandbox environment|harness workspaces?|venv|virtualenv|site-packages|SIGSEGV|segfault|exit 139|exit code 139|install (the )?(fleet|harness|checks? module)|reproduce or disprove)\b", re.I)


@dataclass
class Profile:
    name: str = "medium"
    objective_cap_usd: float | None = 2.0
    max_tasks: int = 8
    max_rounds: int = 20
    max_replans: int = 2
    parallel: int | None = None   # independent worker-tier tasks run concurrently (None = policy default)


@dataclass
class Policy:
    runtime_role: str = "technical_manager"
    max_tasks: int = 12
    max_retries: int = 2
    max_attempts: int = 4
    threshold: float = 0.7
    reassign_chain: dict[str, list[str]] = field(default_factory=dict)
    escalate_to: str = "technical_ceo"
    escalation_reasons: set[str] = field(default_factory=set)
    profiles: dict[str, Profile] = field(default_factory=dict)
    default_profile: str = "medium"
    review_first_pass: str = "cheap"      # cheap | none
    review_final: str = "opus"            # opus | cheap
    screener_capability: str = "reviewer"
    review_auto_accept: str = "off"       # off | evidence  (evidence: screener accept + harness-run tests passing => no Opus confirm)
    consult_after_failed_attempts: int = 2   # CEO consulted on every rejected attempt from this attempt number on
    max_consults_per_objective: int = 10     # safety stop
    plan_review_profiles: set[str] = field(default_factory=set)
    integration_advice: bool = True
    parallel_tasks: int = 1               # independent worker-tier tasks executed concurrently in private worktrees (1 = sequential)
    consensus: ConsensusPolicy = field(default_factory=ConsensusPolicy)   # the board: Claude + Codex decide together (2026-10-07)

    @classmethod
    def load(cls, path: Path) -> "Policy":
        d = yaml.safe_load(path.read_text()) or {}
        m, e, r = d.get("manager", {}), d.get("escalation", {}), d.get("review", {})
        profiles = {name: Profile(name=name, objective_cap_usd=v.get("objective_cap_usd"), max_tasks=int(v.get("max_tasks", 8)),
                                  max_rounds=int(v.get("max_rounds", 20)), max_replans=int(v.get("max_replans", 2)),
                                  parallel=(int(v["parallel"]) if v.get("parallel") is not None else None))
                    for name, v in (d.get("budget_profiles") or {}).items()}
        return cls(runtime_role=m.get("runtime_role", "technical_manager"), max_tasks=int(m.get("max_tasks_per_objective", 12)),
                   max_retries=int(m.get("max_retries_per_task", 2)), max_attempts=int(m.get("max_attempts_per_task", 4)),
                   threshold=float(m.get("acceptance_threshold", 0.7)),
                   reassign_chain={k: list(v or []) for k, v in (d.get("reassign_chain") or {}).items()},
                   escalate_to=e.get("to_role", "technical_ceo"), escalation_reasons=set(e.get("reasons") or []),
                   consult_after_failed_attempts=int(e.get("consult_after_failed_attempts", 2)),
                   max_consults_per_objective=int(e.get("max_consults_per_objective", 10)),
                   plan_review_profiles=set(e.get("plan_review_profiles") or []),
                   integration_advice=bool(e.get("integration_advice", True)),
                   profiles=profiles, default_profile=d.get("default_profile", "medium"),
                   review_first_pass=r.get("first_pass", "cheap"), review_final=r.get("final", "opus"),
                   screener_capability=r.get("screener_capability", "reviewer"),
                   review_auto_accept=str(r.get("auto_accept", "off")), parallel_tasks=int(m.get("parallel_tasks", 1)),
                   consensus=ConsensusPolicy.load(path))

    def profile(self, name: str | None) -> Profile:
        if name and name in self.profiles:
            return self.profiles[name]
        return self.profiles.get(self.default_profile, Profile(name=self.default_profile, objective_cap_usd=None,
                                                               max_tasks=self.max_tasks, max_rounds=12, max_replans=1))


def _learned_role(task_class: str | None) -> str | None:
    """Benchmark-learned override: task classes where cheap workers measurably fail go to the senior tier."""
    try:
        from mix_agents.bench.learn import learned_policy
        return (learned_policy().get("task_classes") or {}).get(task_class or "", {}).get("prefer_role")
    except Exception:  # noqa: BLE001 - learning is advisory
        return None


_KEY_ALIASES = {"key": ("id", "name", "task_id"), "required_role": ("tier", "role", "worker", "assignee"),
                "depends_on": ("deps", "dependencies", "after", "requires"), "prompt": ("instructions", "description", "spec"),
                "acceptance_criteria": ("acceptance", "criteria", "done_when")}


def _normalise_task_keys(t: dict) -> None:
    """The CTO's plan revisions sometimes use their own field names (measured 2026-10-03: id/tier/deps); accept the
    obvious aliases instead of discarding the revision."""
    for canon, aliases in _KEY_ALIASES.items():
        if not t.get(canon):
            for a in aliases:
                if t.get(a) not in (None, "", []):
                    t[canon] = t.pop(a)
                    break
    if isinstance(t.get("depends_on"), str):
        t["depends_on"] = [x.strip() for x in t["depends_on"].split(",") if x.strip()]
    if isinstance(t.get("acceptance_criteria"), str):
        t["acceptance_criteria"] = [t["acceptance_criteria"]]


def _validate_tasks(tasks: list[dict], existing_keys: set[str], dept: Department | None = None) -> tuple[list[dict], list[str]]:
    dept = dept or load_department("engineering")
    coerced: list[str] = []
    for t in tasks:
        _normalise_task_keys(t)
    keys = existing_keys | {t.get("key") for t in tasks}
    for t in tasks:
        for req in ("key", "title", "required_role", "prompt"):
            if not t.get(req):
                raise ValueError(f"task missing {req}: {t}")
        learned = _learned_role(t.get("task_class"))
        if learned in dept.plan_roles and t["required_role"] in dept.escalation_roles and learned == "senior_engineer":
            coerced.append(f"{t['key']}:{t['required_role']}->senior_engineer (learned)")
            t["required_role"] = learned
        if t["required_role"] not in dept.plan_roles:
            # The Manager may never assign frontier roles (CEO/Manager) or unknown roles in a plan.
            # Escalation to the CEO happens only through the gated review path.
            coerced.append(f"{t['key']}:{t['required_role']}->{dept.default_worker_role}")
            t["required_role"] = dept.default_worker_role
        unknown = [dep for dep in (t.get("depends_on") or []) if dep not in keys]
        if unknown:                                              # a model-written plan may name a key that was never created or was dropped
            t["depends_on"] = [dep for dep in t.get("depends_on") or [] if dep in keys]
            coerced.append(f"{t['key']}: dropped unknown dependencies {unknown}")
    return tasks, coerced


@dataclass
class Plan:
    tasks: list[dict]
    notes: str = ""
    coerced: list[str] = field(default_factory=list)   # keys whose role was outside PLAN_ROLES

    @classmethod
    def parse(cls, text: str, max_tasks: int, dept: Department | None = None) -> "Plan":
        d = parse_json_block(text)
        tasks = d.get("tasks") or []
        if not tasks:
            raise ValueError("plan has no tasks")
        if len(tasks) > max_tasks:
            raise ValueError(f"plan has {len(tasks)} tasks > max {max_tasks}")
        tasks, coerced = _validate_tasks(tasks, set(), dept)
        return cls(tasks=tasks, notes=d.get("notes", ""), coerced=coerced)

    def ordered(self) -> list[dict]:
        done: list[str] = []
        out: list[dict] = []
        remaining = list(self.tasks)
        while remaining:
            progress = False
            for t in list(remaining):
                if all(d in done for d in (t.get("depends_on") or [])):
                    out.append(t); done.append(t["key"]); remaining.remove(t); progress = True
            if not progress:
                raise ValueError("dependency cycle in plan")
        return out

    def add(self, new_tasks: list[dict], max_total: int, dept: Department | None = None) -> list[dict]:
        """Append validated follow-up tasks (deduplicated by key), respecting the task ceiling."""
        existing = {t["key"] for t in self.tasks}
        fresh = [t for t in (new_tasks or []) if t.get("key") and t["key"] not in existing]
        room = max(0, max_total - len(self.tasks))
        fresh = fresh[:room]
        if not fresh:
            return []
        fresh, _ = _validate_tasks(fresh, existing, dept)
        self.tasks.extend(fresh)
        return fresh


@dataclass
class Verdict:
    verdict: str
    score: float
    feedback: str = ""
    escalation_reason: str | None = None
    new_tasks: list[dict] = field(default_factory=list)
    tier: str = "final"

    @classmethod
    def parse(cls, text: str, tier: str = "final") -> "Verdict":
        d = parse_json_block(text)
        v = str(d.get("verdict", "")).lower()
        if v not in ("accept", "retry", "reassign", "escalate"):
            raise ValueError(f"bad verdict {v!r}")
        nt = d.get("new_tasks") or []
        return cls(v, float(d.get("score", 0.0)), d.get("feedback") or "", d.get("escalation_reason"),
                   [t for t in nt if isinstance(t, dict)], tier)


def _ev(ctx: InvocationContext, author: str, text: str, delta: dict | None = None, escalate: bool = False) -> Event:
    return Event(invocation_id=ctx.invocation_id, author=author,
                 content=types.Content(role="model", parts=[types.Part(text=text)]),
                 actions=EventActions(state_delta=delta or {}, escalate=escalate))


class _Stop(Exception):
    """Internal: end the objective with the given summary status."""

    def __init__(self, status: str, message: str, **extra):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


ROUNDS_BOOST_FACTOR, ROUNDS_CEILING = 1.5, 60


def boosted_rounds(current: int) -> int:
    """Next attempt's tool-round budget after an attempt died on the round cap (measured 2026-10-02: a design page build
    hit a 12-round cap on 8 consecutive attempts; the CTO diagnosed it each time but could not change the cap)."""
    return min(ROUNDS_CEILING, max(int(current * ROUNDS_BOOST_FACTOR), current + 4))


_PATH_RE = re.compile(r"(?<![\w/])((?:[\w.-]+/)*[\w.-]+\.(?:py|js|ts|tsx|jsx|html|css|md|toml|yaml|yml|json|txt))\b")


def _named_files(sandbox, spec: dict, *, max_files: int = 4, max_chars: int = 4000) -> dict[str, str]:
    """Current contents of the files a task's prompt and acceptance criteria name (that exist in the workspace), capped."""
    text = " ".join([str(spec.get("prompt") or ""), str(spec.get("title") or "")] + [str(c) for c in (spec.get("acceptance_criteria") or [])])
    out: dict[str, str] = {}
    for rel in dict.fromkeys(_PATH_RE.findall(text)):
        if len(out) >= max_files:
            break
        try:
            path = (sandbox.root / rel).resolve()
            if not str(path).startswith(str(sandbox.root.resolve())) or not path.is_file():
                continue
            body = path.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        out[rel] = body if len(body) <= max_chars else body[:max_chars] + f"\n... [{len(body) - max_chars} more chars]"
    return out


def evidence_green(evidence: dict | None) -> bool:
    """Harness ran tests, at least one executed, none failed. Enough to judge a round-exhausted attempt on evidence
    (a verification task legitimately changes no files); NOT enough to skip the Opus confirmation."""
    if not evidence or evidence.get("tests_run_by", "harness") not in ("harness", "auditor"):
        return False
    return int(evidence.get("tests_executed") or 0) > 0 and int(evidence.get("tests_failed") or 0) == 0


def evidence_backed(evidence: dict | None) -> bool:
    """True only when the harness itself ran tests in the workspace, at least one executed, none failed, and files changed.
    Tasks without tests (e.g. tests are a separate task) never qualify, so Opus still judges those diffs."""
    if not evidence or evidence.get("tests_run_by", "harness") not in ("harness", "auditor"):
        return False
    return bool(evidence.get("files_changed")) and int(evidence.get("tests_executed") or 0) > 0 and int(evidence.get("tests_failed") or 0) == 0


class ManagerAgent(BaseAgent):
    """Runs one objective end to end. Expects session state 'objective' = {objective, context?, id?, repo?, sandbox_temp?, profile?}."""

    model_config = {"arbitrary_types_allowed": True}
    fleet: Any      # FleetContext
    policy: Any     # Policy
    department: Any = None   # Department pack; None = engineering (the pre-department behaviour, unchanged)

    @property
    def dept(self) -> Department:
        return self.department or load_department("engineering")

    @property
    def git(self):
        g = getattr(self, "_git", None)
        if g is None:
            from mix_agents.git_ops import GitOps
            g = GitOps()
            object.__setattr__(self, "_git", g)
        return g

    @property
    def board(self) -> Board:
        b = getattr(self, "_board", None)
        if b is None or b.dept is not self.dept:
            b = Board(self.fleet, self.policy.consensus, self.dept, self._runtime_call)
            object.__setattr__(self, "_board", b)
        return b

    def _collect(self, sandbox, task_id: str, *, all_pages: bool = False) -> dict:
        """Evidence by department: pytest for engineering, the design audit (screenshots + adherence + auditor) for design."""
        from mix_agents.departments import evidence_collector
        fn = evidence_collector(self.dept.evidence)
        if fn is not None:
            return fn(sandbox, {"id": task_id, "evidence_kind": self.dept.evidence}, self.fleet, all_pages=all_pages)
        from mix_agents.tools import collect_evidence
        return collect_evidence(sandbox)

    # ---- runtimes ------------------------------------------------------------------------------------
    async def _manager_call(self, prompt: str, *, task_id: str, task_class: str, objective_id: str | None = None) -> str:
        return await self._runtime_call(self.policy.runtime_role, prompt, task_id=task_id, task_class=task_class, objective_id=objective_id)

    async def _ceo_advice(self, spec: dict, output: str, reason: str, feedback: str, *, objective_id: str, task_id: str) -> str:
        """The CEO decides; it never implements. One short, tool-less call; the decision goes back to the worker tier."""
        prompt = (f"Escalation reason: {reason}\nTask: {spec['title']}\nInstructions given to the worker:\n{spec['prompt']}\n\n"
                  f"Acceptance criteria:\n- " + "\n- ".join(spec.get("acceptance_criteria") or []) +
                  f"\n\nLatest worker output:\n{output[:4000]}\n\nManager's concern:\n{feedback}\n\n"
                  "Give the decision and the concrete constraints the worker must follow, in under 250 words. Do not write the code.\n"
                  "If the TASK ITSELF is wrong (it contradicts a harness rule, e.g. a test_writing task told to change library code, which "
                  "the harness reverts; or it needs work that no task in the plan produces), do not ask the worker to try again: end your "
                  "answer with one line of JSON naming the prerequisite task(s) to add, in the plan's task format, e.g.\n"
                  '{"new_tasks": [{"key": "t2b", "title": "...", "task_class": "feature_coding", "required_role": "coding_worker", '
                  '"prompt": "...", "acceptance_criteria": ["..."], "depends_on": []}]}\n'
                  "The current task will be deferred until they are accepted, then retried as written.")
        return await self._runtime_call(self.policy.escalate_to, prompt, task_id=task_id, task_class="escalation", objective_id=objective_id)

    @staticmethod
    def _ceo_new_tasks(advice: str) -> list[dict]:
        """Prerequisite tasks the CEO asked to add (last JSON object in the advice with a new_tasks list), else []."""
        for m in reversed(list(re.finditer(r"\{[^{}]*\"new_tasks\"[\s\S]*\}", advice or ""))):
            try:
                d = json.loads(m.group(0))
            except json.JSONDecodeError:
                continue
            nt = d.get("new_tasks")
            if isinstance(nt, list) and nt:
                keep = []
                for x in nt:
                    if not isinstance(x, dict):
                        continue
                    blob = " ".join(str(x.get(k) or "") for k in ("key", "title")).lower()   # title only: prompts mention "harness" legitimately
                    if _FLEET_TASK.search(blob):     # the harness is not the project's job (devops run 2026-10-07: "install the fleet" x6, no files)
                        log.warning("CEO prerequisite about the fleet/harness dropped: %s", x.get("key") or x.get("title"))
                        continue
                    keep.append(x)
                kept_keys = {k.get("key") for k in keep}
                for k in keep:                                   # a dropped prerequisite must not leave a dangling dependency (2026-10-08:
                    deps = [d for d in (k.get("depends_on") or []) if d in kept_keys or d not in {x.get("key") for x in nt if isinstance(x, dict)}]
                    if deps != (k.get("depends_on") or []):      # compliance pass crashed on "depends on unknown cs1-fleet")
                        k["depends_on"] = deps
                return keep
        return []

    def _defer_for(self, ctx, spec: dict, t, plan, profile, obj_id: str, advice: str, summary: dict):
        """If the CEO's advice adds prerequisite tasks, append them to the plan, make this task depend on them and return the
        DEFER event; the main loop runs the prerequisites first and comes back to this task. None when nothing was added."""
        new = self._ceo_new_tasks(advice)
        if not new:
            return None
        if self.dept.direct_build:
            # Direct build (owner's rule): the objective is one task for the builder; whatever the CEO wants as a prerequisite is
            # either the builder's own job (it gets the feedback) or the operator's environment (2026-10-08: every such prerequisite
            # was about the harness, the sandbox or a library file; they looped to the cap and once patched the fleet from the product repo)
            log.warning("direct build: CEO prerequisite task(s) ignored, left for the operator: %s", [x.get("key") or x.get("title") for x in new])
            summary.setdefault("operator_notes", []).append({"task": t.id, "ceo_prerequisites_ignored": [x.get("title") or x.get("key") for x in new]})
            return None
        added = plan.add(new, profile.max_tasks, self.dept)
        if not added:
            return None
        deps = spec.setdefault("depends_on", [])
        for a in added:
            if a["key"] not in deps:
                deps.append(a["key"])
        t.status, t.error = "queued", f"deferred: prerequisites {[a['key'] for a in added]} added by the CEO"
        self.fleet.store.update(t)
        summary["tasks"][spec["key"]] = {"status": "deferred", "task_id": t.id, "prerequisites": [a["key"] for a in added]}
        return _ev(ctx, self.name, f"DEFER {t.id} ({spec['key']}): CEO added prerequisite task(s) " + ", ".join(a['key'] for a in added)
                   + "; this task resumes after them", {"plan": plan.tasks})

    async def _runtime_call(self, role: str, prompt: str, *, task_id: str, task_class: str, objective_id: str | None = None) -> str:
        from mix_agents.telemetry import ExecutionRecord
        rt = self.fleet.runtimes[role]
        act = getattr(self.fleet.telemetry, "set_activity", None)
        if act: act(f"mgr-{task_id}-{task_class}", role=role, model=rt.model, status="running", detail=task_class, objective_id=objective_id)
        rec = ExecutionRecord(task_id=task_id, parent_task_id=objective_id, agent_role=role, capability=role, model=rt.model,
                              provider=getattr(rt, "provider", "claude_code"), task_class=task_class, runtime_kind="subscription",
                              cost_source="subscription")
        if not self.fleet.availability.available(rt.name):
            st = self.fleet.store.runtime(rt.name)
            self.fleet.telemetry.write(rec.finish("escalated", error=st.human()))
            raise RuntimeLimited(rt.name, st.unavailable_until, st.limit_type, st.human())
        try:
            from mix_agents.providers.guarded import guarded_run
            res = await guarded_run(rt, prompt, system_prompt=self.dept.prompt(role) or ROLE_PROMPTS.get(role, ''), allowed_tools=[], log=print)
        except RuntimeLimited as e:
            self.fleet.telemetry.write(rec.finish("escalated", error=str(e)))
            if act: act(f"mgr-{task_id}-{task_class}", role=role, model=rt.model, status="waiting_runtime", detail=str(e)[:120])
            raise
        except Exception as e:  # noqa: BLE001
            self.fleet.telemetry.write(rec.finish("failed", error=str(e)))
            if act: act(f"mgr-{task_id}-{task_class}", role=role, model=rt.model, status="failed", detail=str(e)[:120])
            raise
        rec.input_tokens, rec.cached_tokens, rec.output_tokens = res.input_tokens, res.cached_tokens, res.output_tokens
        rec.nominal_cost_usd = res.nominal_cost_usd
        self.fleet.telemetry.write(rec.finish("succeeded"))
        if act: act(f"mgr-{task_id}-{task_class}", role=role, model=rt.model, status="succeeded", detail=task_class, tool_calls=res.num_turns)
        return res.text

    @staticmethod
    def _note_agreement(summary: dict, ag: Agreement) -> None:
        if ag.outcome != "off":
            summary.setdefault("board", []).append(ag.human())

    def _limited(self, e: RuntimeLimited) -> _Stop:
        st = self.fleet.availability.mark_limited(e.runtime, resets_at=e.resets_at, limit_type=e.limit_type, reason=e.detail)
        return _Stop("waiting_runtime", st.human(), runtime=e.runtime, resets_at=e.resets_at)

    # ---- review tiers ---------------------------------------------------------------------------------
    def _screen(self, task: dict, output: str, attempt: int, evidence: dict | None, obj_id: str, task_id: str) -> Verdict | None:
        """Cheap first-pass review. None if the screener is unavailable (then the final reviewer judges directly)."""
        if self.policy.review_first_pass != "cheap":
            return None
        msgs = [Message("system", SCREENER_SYSTEM), Message("user", self.dept.prompt_fns["review"](task, output, attempt, evidence))]
        try:
            res, _ = self.fleet.router.complete(self.policy.screener_capability, msgs, task_id=task_id, task_class="screen",
                                                parent_task_id=obj_id)
            return Verdict.parse(res.content or "", tier="screener")
        except (NoEligibleCandidate, ProviderError, ValueError):
            return None
        except BudgetExceeded:
            raise

    async def _review(self, task: dict, output: str, attempt: int, evidence: dict | None, *, obj_id: str, task_id: str) -> Verdict:
        screened = self._screen(task, output, attempt, evidence, obj_id, task_id)
        if screened is not None and screened.verdict != "accept":
            return screened                           # cheap rejection: Opus never sees it
        if self.policy.review_final == "cheap" and screened is not None:
            return screened                           # benchmark mode: no frontier review at all
        if screened is not None and self.policy.review_auto_accept == "evidence" and evidence_backed(evidence):
            screened.tier = "evidence"                # facts the harness measured agree with the screener: Opus not needed
            return screened
        v, ag = await self.board.evaluate(self.dept.prompt_fns["review"](task, output, attempt, evidence), task_id=task_id, obj_id=obj_id,
                                          sandbox_root=task.get("sandbox"), context_files=(evidence or {}).get("context_files"))
        if ag.outcome not in ("off",):
            v.tier = f"board/{ag.outcome}"               # printed in the REVIEW line and recorded per decision by the board
        if screened is not None and screened.new_tasks and not v.new_tasks:
            v.new_tasks = screened.new_tasks
        return v

    # ---- dispatch ---------------------------------------------------------------------------------------
    async def _dispatch(self, ctx: InvocationContext, task: dict) -> AsyncGenerator[Event, None]:
        from mix_agents.orchestrator.agents import agent_name
        sub = next(a for a in self.sub_agents if a.name == agent_name(task["required_role"]))
        yield _ev(ctx, self.name, f"DISPATCH {task['id']} ({task['key']}) -> {task['required_role']} attempt {task['attempt']}",
                  {"task": task})
        async for ev in sub.run_async(ctx):
            yield ev

    # ---- main loop ----------------------------------------------------------------------------------------
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        obj = ctx.session.state.get("objective") or {}
        if obj.get("department"):
            self.department = load_department(obj["department"])   # the pack for this objective; engineering when absent
        objective, context = obj.get("objective", ""), obj.get("context")
        obj_id = obj.get("id") or f"obj-{abs(hash(objective)) % 10**8}"
        profile = self.policy.profile(obj.get("profile"))
        summary: dict[str, Any] = {"objective_id": obj_id, "tasks": {}, "status": "running", "profile": profile.name}
        checkpoint = self.fleet.store.get_objective(obj_id) if hasattr(self.fleet.store, "get_objective") else None
        resuming = bool(checkpoint and checkpoint.get("status") not in ("succeeded",) and checkpoint.get("plan"))
        if resuming and not obj.get("department") and (checkpoint.get("spec") or {}).get("department"):
            obj["department"] = checkpoint["spec"]["department"]          # a resumed design objective stays a design objective
            self.department = load_department(obj["department"])
        done: dict[str, str] = dict(checkpoint["done"]) if resuming else {}
        replans = int(checkpoint["replans"]) if resuming else 0
        # a profile may tighten but never loosen the global per-objective cap
        g = self.fleet.router.guard
        caps = [c for c in (profile.objective_cap_usd, g.per_objective_cap) if c is not None]
        if caps:
            g.set_objective_cap(obj_id, min(caps))

        def save(status: str, plan_tasks=None, sandbox=None):
            if hasattr(self.fleet.store, "save_objective"):
                self.fleet.store.save_objective(obj_id, status=status, spec=obj, plan=plan_tasks, done=done,
                                                sandbox=str(sandbox.root) if sandbox else None, branch=sandbox.branch if sandbox else None,
                                                replans=replans, profile=profile.name)

        sandbox = None
        try:
            # 0. sandbox (reused on resume when it still exists)
            if obj.get("repo") or obj.get("sandbox_temp") or obj.get("sandbox_path"):
                from mix_agents import settings
                from mix_agents.tools import Sandbox, SandboxError, repo_map
                try:
                    if obj.get("sandbox_path"):
                        sandbox = Sandbox(root=Path(obj["sandbox_path"]))
                    elif resuming and checkpoint.get("sandbox") and Path(checkpoint["sandbox"]).exists():
                        sandbox = Sandbox(root=Path(checkpoint["sandbox"]), repo=Path(obj["repo"]).resolve() if obj.get("repo") else None,
                                          branch=checkpoint.get("branch"))
                    else:
                        sandbox = (Sandbox.worktree(Path(obj["repo"]), obj_id, settings.WORKTREES_DIR)
                                   if obj.get("repo") else Sandbox.temp())
                except SandboxError as e:
                    raise _Stop("failed", f"sandbox: {e}")
                summary["sandbox"], summary["branch"] = str(sandbox.root), sandbox.branch
                try:   # Git Manager registry (GIT-002): the worktree, its owner, branch and base SHA; temp sandboxes are owned too
                    self.git.adapter.mark_owned(sandbox.root)
                    if sandbox.repo and sandbox.branch:
                        self.git.audit.register_workspace(worktree=sandbox.root, repo=sandbox.repo, branch=sandbox.branch, objective_id=obj_id,
                                                          owner="manager", base_sha=sandbox.base_rev)
                        summary["base_sha"] = sandbox.base_rev
                except Exception as e:  # noqa: BLE001 - the registry never stops an objective
                    yield _ev(ctx, self.name, f"GIT registry unavailable: {e}")
                wmap = repo_map(sandbox)
                context = (context or "") + "\n\nWorkers operate inside a workspace copy of the repository. Workspace map:\n" + wmap
                yield _ev(ctx, self.name, f"SANDBOX {sandbox.root} (branch {sandbox.branch}){' [resumed]' if resuming else ''}")
            else:
                wmap = None

            # 1. plan (from checkpoint or decompose)
            if resuming:
                plan = Plan(tasks=checkpoint["plan"])
                yield _ev(ctx, self.name, f"RESUME {obj_id}: {len(done)}/{len(plan.tasks)} tasks already accepted", {"plan": plan.tasks})
            elif self.dept.direct_build:
                # Direct build (owner's decision 2026-10-07, backend): the whole objective is ONE task for the department's builder
                # (GPT via Codex in the worktree); no decomposition. The harness audits the result and the board judges it.
                plan = Plan(tasks=[{"key": "build", "title": objective.strip().splitlines()[0][:100], "task_class": self.dept.direct_task_class,
                                    "required_role": self.dept.default_worker_role, "prompt": objective, "depends_on": [],
                                    "acceptance_criteria": ["the objective is delivered exactly as written, with tests for the behaviour it adds",
                                                            "the harness test run passes and the backend audit has no material findings"]}])
                plan_ag = Agreement("plan", "off", 0, [], "direct build: no decomposition")
                yield _ev(ctx, self.name, f"DIRECT BUILD -> {self.dept.default_worker_role}: {plan.tasks[0]['title']}", {"plan": plan.tasks})
            else:
                try:
                    plan, plan_ag = await self.board.decide_plan(objective, context, profile.max_tasks, task_id=obj_id, obj_id=obj_id)
                except RuntimeLimited as e:
                    raise self._limited(e)
                except ValueError as e:
                    raise _Stop("failed", f"decompose: {e}")
                self._note_agreement(summary, plan_ag)
                yield _ev(ctx, self.name, f"PLAN {len(plan.tasks)} tasks: " + ", ".join(t['key'] for t in plan.ordered())
                          + (f"  (role coerced: {', '.join(plan.coerced)})" if plan.coerced else "")
                          + (f"  [board {plan_ag.human()}]" if plan_ag.outcome != "off" else ""), {"plan": plan.tasks})
                # The CTO's solo plan review stays for single-vendor decisions; a jointly agreed (or chair-arbitrated) plan was
                # already reviewed by a second frontier model.
                if (plan_ag.outcome in ("off", "single_vendor") and profile.name in self.policy.plan_review_profiles
                        and self.policy.escalate_to in self.fleet.runtimes):
                    # the CTO reviews the plan before anyone starts; may approve with guidance or replace the task list
                    try:
                        text = await self._runtime_call(self.policy.escalate_to, ceo_plan_review_prompt(objective, plan.tasks),
                                                        task_id=f"{obj_id}-plan-review", task_class="plan_review", objective_id=obj_id)
                        d = parse_json_block(text)
                    except RuntimeLimited as e:
                        raise self._limited(e)
                    except ValueError:
                        d = {"approve": True, "guidance": ""}
                    summary["ceo_consults"] = summary.get("ceo_consults", 0) + 1
                    guidance = str(d.get("guidance") or "").strip()
                    approve = d.get("approve") in (True, "true", "True")
                    if not approve and d.get("tasks"):
                        try:
                            revised = Plan.parse(json.dumps({"tasks": d["tasks"]}), profile.max_tasks, self.dept)
                            plan = revised
                            yield _ev(ctx, self.name, f"CEO PLAN REVIEW: revised to {len(plan.tasks)} tasks: " + ", ".join(t['key'] for t in plan.ordered()),
                                      {"plan": plan.tasks})
                        except ValueError as e:
                            yield _ev(ctx, self.name, f"CEO PLAN REVIEW: revision unparseable ({e}); keeping the Manager's plan")
                    else:
                        yield _ev(ctx, self.name, f"CEO PLAN REVIEW: approved. {guidance[:160]}")
                    if guidance:
                        for t in plan.tasks:
                            t["prompt"] = t["prompt"] + f"\n\nTechnical CEO guidance for this plan:\n{guidance}"
            save("running", plan.tasks, sandbox)

            # 2. execute (dependency order; follow-ups may be appended by reviews and replans)
            while True:
                pending = [t for t in plan.ordered() if t["key"] not in done]
                if not pending:
                    # 3. integration: run the whole workspace test suite ourselves; replan if it fails
                    if sandbox is not None:
                        ev = self._collect(sandbox, f"{obj_id}-integration{replans + 1}", all_pages=True)
                        summary["integration"] = {k: ev.get(k) for k in ("tests_executed", "tests_passed", "tests_failed", "tests_run_by",
                                                                          "audit_verdict", "audit_material", "audit_path")}
                        if ev.get("tests_failed", 0) > 0 and ev.get("failed_tests"):
                            # Whose failures are these? Flaky and pre-existing failures are not this objective's (2026-10-10: a
                            # docs-only build was failed by an order-dependent schema test and replanned into eight dead attempts).
                            from mix_agents.tools.worker_tools import classify_failures
                            try:
                                cls = classify_failures(sandbox, ev["failed_tests"], sandbox.base_rev)
                            except Exception as e:  # noqa: BLE001 - classification never stops an objective
                                cls = None
                                yield _ev(ctx, self.name, f"INTEGRATION: could not classify failures ({e})")
                            if cls:
                                summary["integration"].update({k: cls[k] for k in ("flaky", "pre_existing", "regressions")})
                                if not cls["regressions"]:
                                    yield _ev(ctx, self.name, f"INTEGRATION: {ev['tests_failed']} failing test(s) are not this objective's"
                                              + (f"; flaky: {', '.join(cls['flaky'])}" if cls["flaky"] else "")
                                              + (f"; pre-existing on the base: {', '.join(cls['pre_existing'])}" if cls["pre_existing"] else "")
                                              + "; proceeding to sign-off (recorded for the operator)")
                                    ev = dict(ev, tests_failed=0, tests_failed_raw=ev["tests_failed"])
                                    summary["integration"]["tests_failed"] = 0
                                elif self.dept.direct_build and "build" in done:
                                    # A direct build owns the whole workspace: the builder fixes its own regressions in the same
                                    # worktree. Worker-tier follow-up tasks cannot (no decomposition, no shared context).
                                    if replans >= profile.max_replans:
                                        raise _Stop("failed", f"integration failed after {replans} rebuilds: {', '.join(cls['regressions'])[:300]}",
                                                    integration=summary["integration"])
                                    replans += 1
                                    done.pop("build", None)
                                    for t_ in plan.tasks:
                                        if t_["key"] == "build":
                                            t_["_integration_feedback"] = ("The whole-suite integration run after your build fails these tests, which pass "
                                                                           "without your changes: " + ", ".join(cls["regressions"]) +
                                                                           ". Fix them in this worktree without weakening the tests; output:\n" +
                                                                           str(ev.get("test_output") or "")[-1500:])
                                    save("running", plan.tasks, sandbox)
                                    yield _ev(ctx, self.name, f"REBUILD {replans}: {len(cls['regressions'])} regression(s) -> the builder fixes them: "
                                              + ", ".join(cls["regressions"])[:200], {"plan": plan.tasks})
                                    continue
                        if ev.get("tests_failed", 0) > 0:
                            board_concerns = None
                            if replans >= profile.max_replans:
                                raise _Stop("failed", f"integration failed after {replans} replans: {ev.get('tests_failed')} failing tests",
                                            integration=summary["integration"])
                            replans += 1
                            advice = None
                            if self.policy.integration_advice and self.policy.escalate_to in self.fleet.runtimes \
                                    and summary.get("ceo_consults", 0) < self.policy.max_consults_per_objective:
                                try:
                                    advice = await self._runtime_call(self.policy.escalate_to, ceo_integration_prompt(objective, plan.tasks, done, ev),
                                                                      task_id=f"{obj_id}-integration{replans}", task_class="integration_advice", objective_id=obj_id)
                                except RuntimeLimited as e:
                                    raise self._limited(e)
                                summary["ceo_consults"] = summary.get("ceo_consults", 0) + 1
                                yield _ev(ctx, self.name, f"CEO DIAGNOSIS (integration): {advice[:160]}")
                            try:
                                d = parse_json_block(await self._manager_call(replan_prompt(objective, plan.tasks, done, ev, max_new=3, advice=advice),
                                                                              task_id=f"{obj_id}-replan{replans}", task_class="replan", objective_id=obj_id))
                            except RuntimeLimited as e:
                                raise self._limited(e)
                            except ValueError as e:
                                raise _Stop("failed", f"replan: {e}")
                            added = plan.add(d.get("tasks") or [], profile.max_tasks, self.dept)
                            if not added:
                                raise _Stop("failed", "integration failed and the replan produced no new tasks", integration=summary["integration"])
                            save("running", plan.tasks, sandbox)
                            yield _ev(ctx, self.name, f"REPLAN {replans}: {ev.get('tests_failed')} failing tests -> +{len(added)} tasks: " + ", ".join(t['key'] for t in added),
                                      {"plan": plan.tasks})
                            continue
                    else:
                        ev = None
                    # 4. board sign-off: both managers approve the integrated result (two seats only; see Board.sign_off).
                    # A direct build with a single task was already judged whole by both managers in its review: no second vote.
                    if self.dept.direct_build and len(plan.tasks) == 1:
                        approved, concerns, so_ag = True, [], Agreement("sign_off", "off", 0, [], "direct build: the task review was the sign-off")
                    else:
                        try:
                            approved, concerns, so_ag = await self.board.sign_off(objective, plan.tasks, done, ev, task_id=f"{obj_id}-signoff{replans + 1}", obj_id=obj_id)
                        except RuntimeLimited as e:
                            raise self._limited(e)
                    self._note_agreement(summary, so_ag)
                    if so_ag.outcome != "off":
                        yield _ev(ctx, self.name, f"SIGN-OFF {'approved' if approved else 'rejected'} [board {so_ag.human()}]"
                                  + (f": {'; '.join(concerns)[:200]}" if concerns else ""))
                    if not approved:
                        if replans >= profile.max_replans:
                            raise _Stop("failed", f"board sign-off rejected after {replans} replans: {'; '.join(concerns)[:300]}",
                                        integration=summary.get("integration"), board_concerns=concerns)
                        replans += 1
                        fake_ev = dict(ev or {}); fake_ev.setdefault("tests_failed", 0); fake_ev["board_concerns"] = concerns
                        advice = "Board sign-off concerns (both managers reviewed the integrated result):\n- " + "\n- ".join(concerns)
                        try:
                            d = parse_json_block(await self._manager_call(replan_prompt(objective, plan.tasks, done, fake_ev, max_new=3, advice=advice),
                                                                          task_id=f"{obj_id}-replan{replans}", task_class="replan", objective_id=obj_id))
                        except RuntimeLimited as e:
                            raise self._limited(e)
                        except ValueError as e:
                            raise _Stop("failed", f"replan after sign-off: {e}")
                        added = plan.add(d.get("tasks") or [], profile.max_tasks, self.dept)
                        if not added:
                            raise _Stop("failed", "board sign-off rejected and the replan produced no new tasks", board_concerns=concerns)
                        save("running", plan.tasks, sandbox)
                        yield _ev(ctx, self.name, f"REPLAN {replans}: sign-off concerns -> +{len(added)} tasks: " + ", ".join(t['key'] for t in added),
                                  {"plan": plan.tasks})
                        continue
                    break
                par = profile.parallel if profile.parallel is not None else self.policy.parallel_tasks
                wave = []
                if par > 1 and sandbox is not None:
                    ready = [t for t in pending if all(d in done for d in (t.get("depends_on") or []))]
                    wave = [t for t in ready if t["required_role"] in self.fleet.router.cmap.capabilities][:par]
                if len(wave) > 1:
                    # 2b. parallel wave: first attempts of independent worker-tier tasks run concurrently, each in a private
                    # worktree forked from the sandbox HEAD; results are merged and reviewed one at a time, in plan order.
                    yield _ev(ctx, self.name, f"PARALLEL {len(wave)} tasks: " + ", ".join(t['key'] for t in wave))
                    firsts = await self._parallel_wave(wave, done, obj_id, sandbox, wmap, profile)
                    for spec in wave:
                        fr = firsts[spec["key"]]
                        merged = self._merge_wave_result(sandbox, fr)      # one task at a time: its evidence is its own
                        if merged is None and fr.get("payload") is not None:
                            yield _ev(ctx, self.name, f"MERGE CONFLICT {fr['task'].id} ({spec['key']}): re-running sequentially")
                        async for ev in self._run_task(ctx, spec, plan, done, obj_id, sandbox, wmap, profile, summary,
                                                       first_result=merged, task_row=fr["task"]):
                            yield ev
                        save("running", plan.tasks, sandbox)
                    continue
                spec = pending[0]
                async for ev in self._run_task(ctx, spec, plan, done, obj_id, sandbox, wmap, profile, summary):
                    yield ev
                save("running", plan.tasks, sandbox)

            summary["status"] = "succeeded"
            summary["outputs"] = done
            if sandbox is not None:
                summary["files_changed"] = sandbox.changed_files()
                summary["diff"] = sandbox.diff()
                try:
                    summary["pr_body"] = str(self.git.evidence_report(sandbox.root, summary, objective=objective, objective_id=obj_id))
                    summary["commits"] = self.git.adapter.git(sandbox.root, "log", "--format=%h %s", f"{summary.get('base_sha')}..HEAD").out.strip().splitlines() \
                        if summary.get("base_sha") else []
                except Exception as e:  # noqa: BLE001
                    summary["pr_body"] = f"unavailable: {e}"
            save("succeeded", plan.tasks, sandbox)
            yield _ev(ctx, self.name, f"OBJECTIVE DONE {obj_id}: {len(done)} tasks accepted" +
                      (f", integration {summary['integration']}" if summary.get("integration") else "") +
                      (f", {len(summary['commits'])} commit(s) on {summary.get('branch')}" if summary.get("commits") else ""), {"objective_result": summary})
        except _Stop as stop:
            summary.update(status=stop.status, message=stop.message, **stop.extra)
            save(stop.status, None, sandbox)
            yield _ev(ctx, self.name, f"STOP objective ({stop.status}): {stop.message}  [resume with id {obj_id}]",
                      {"objective_result": summary}, escalate=True)
        finally:
            self.fleet.router.guard.set_objective_cap(obj_id, None)

    def _task_dict(self, spec, t, obj_id, role, attempt, feedback, prior, done, sandbox, wmap, profile) -> dict:
        upstream = {k: done[k] for k in (spec.get("depends_on") or []) if k in done}
        if self.dept.min_task_cap_usd and hasattr(self.fleet.router.guard, "set_task_cap"):
            g = self.fleet.router.guard   # department floor for one task's API spend; objective and project caps still apply
            g.set_task_cap(t.id, max(g.per_task_cap, self.dept.min_task_cap_usd))
        task = {**spec, "id": t.id, "parent_id": obj_id, "required_role": role, "attempt": attempt, "brief": spec.get("prompt"),
                "system": self.dept.prompt(role) + lessons_block(self.fleet.telemetry, role, spec.get("task_class")),
                "allowed_tools": spec.get("allowed_tools") or None,
                "max_rounds": max(profile.max_rounds, self.dept.min_rounds, int(spec.get("_rounds_boost") or 0)),
                "prompt": self.dept.prompt_fns["worker"](spec, feedback, prior, upstream, wmap), "evidence_kind": self.dept.evidence}
        if sandbox is not None:
            task["sandbox"] = str(sandbox.root)
            if self.dept.evidence == "audit":
                from mix_agents.departments.design.audit import brief_motion
                motion = brief_motion(sandbox.root)
                if motion >= 4:
                    pack = sandbox.root / "design" / "motion"
                    if not (pack / "motion.css").exists() and self.dept.rubrics_dir:
                        src = self.dept.rubrics_dir / "motion"
                        if (src / "motion.css").exists():
                            pack.mkdir(parents=True, exist_ok=True)
                            for f in ("motion.css", "motion.js"):
                                (pack / f).write_text((src / f).read_text(encoding="utf-8"), encoding="utf-8")
                            for f in ("motion.md", "libraries.md"):
                                cl = self.dept.rubrics_dir / "checklists" / f
                                if cl.exists():
                                    (pack / f).write_text(cl.read_text(encoding="utf-8"), encoding="utf-8")
                    if motion >= 7 and self.dept.rubrics_dir and (self.dept.rubrics_dir / "vendor" / "libs").exists():
                        vend = sandbox.root / "design" / "vendor"
                        if not vend.exists():
                            import shutil
                            shutil.copytree(self.dept.rubrics_dir / "vendor" / "libs", vend)
                        task["prompt"] += ("\n\nMotion libraries are vendored in design/vendor (gsap + ScrollTrigger, SplitText, DrawSVG, MotionPath, Flip, "
                                           "Observer, ScrollSmoother; lenis; vanta + three): copy the files you use into assets/vendor/ and load them with "
                                           "<script defer> before the project script; the recipes and rules are in design/motion/libraries.md. At this dial the "
                                           "audit expects a scroll-linked scene (ScrollTrigger pin or scrub) and, for dial 9-10, an ambient background.")
                    task["prompt"] += (f"\n\nMotion is required (brief dial {motion}/10) and the audit measures it: a scroll-reveal system "
                                       "(IntersectionObserver + .reveal targets), transitions on interactive elements, a prefers-reduced-motion block"
                                       + (", and CSS animations on decorative elements (drift, draw-on scribbles, pile entrance)" if motion >= 7 else "")
                                       + ". Ready-made recipes: read design/motion/motion.css and design/motion/motion.js and copy what you use "
                                       "into the project's own stylesheet and script (do not link to design/motion).")
            if self.dept.evidence == "audit" and not spec.get("_capability_override"):
                # reference-driven build: when the brief shipped reference images, the worker that builds the page must
                # see them from the first attempt, so the task runs on the vision-capable candidate set with them attached
                refs = sorted(p for p in (sandbox.root / "design" / "references").glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
                if refs:
                    task["_attachments"], task["_capability_override"] = [str(r) for r in refs[:3]], "design.frontend_vision"
                    task["prompt"] += ("\n\nReference images from the brief are attached: reproduce their concept (composition, palette "
                                       "mood, type treatment, decorative devices) with CSS and inline SVG; do not copy their text.")
        else:
            task["allowed_tools"] = spec.get("allowed_tools", [])
        return task

    async def _parallel_wave(self, wave, done, obj_id, sandbox, wmap, profile) -> dict:
        """Run the first attempt of each wave task concurrently, each in a private fork of the sandbox taken AFTER a
        checkpoint commit (so forks see every earlier task's work). Returns per task key {"task": Task row,
        "payload": fork payload or None, "patch": patch text}. Nothing is merged or reviewed here: the caller merges and
        reviews one task at a time so each task's evidence contains only its own changes."""
        import asyncio as _aio
        from mix_agents.orchestrator.agents import _checkpoint_before_task, execute_worker_task
        _checkpoint_before_task(sandbox, {"id": "wave"})
        rows, forks, coros = {}, {}, []
        for spec in wave:
            t = self.fleet.store.add(Task(title=spec["title"], task_class=spec.get("task_class", "unspecified"),
                                          required_role=spec["required_role"], spec=spec, parent_id=obj_id))
            rows[spec["key"]] = t
            fork = sandbox.fork(t.id)
            forks[spec["key"]] = fork
            task = self._task_dict(spec, t, obj_id, spec["required_role"], 1, None, None, done, fork, wmap, profile)
            coros.append(execute_worker_task(self.fleet, spec["required_role"], task))
        results = await _aio.gather(*coros, return_exceptions=True)
        out = {}
        for spec, res in zip(wave, results):
            key, fork, t = spec["key"], forks[spec["key"]], rows[spec["key"]]
            try:
                if isinstance(res, BaseException):
                    out[key] = {"task": t, "payload": None, "patch": ""}
                else:
                    out[key] = {"task": t, "payload": dict(res), "patch": fork.patch()}
            finally:
                fork.remove(force=True)       # detached fork; its patch is already captured above (the only forced removal in the fleet)
        return out

    def _merge_wave_result(self, sandbox, fr: dict) -> dict | None:
        """Apply one wave task's patch to the shared sandbox from a checkpoint and re-collect evidence on the merged
        state. Returns the payload to review, or None when the patch does not apply (the task then runs sequentially)."""
        from mix_agents.orchestrator.agents import _checkpoint_before_task
        payload = fr.get("payload")
        if payload is None:
            return None
        if payload.get("status") in ("budget_blocked", "waiting_runtime"):
            return payload
        _checkpoint_before_task(sandbox, {"id": fr["task"].id})
        if not sandbox.apply_patch(fr.get("patch") or ""):
            return None
        ev = self._collect(sandbox, fr["task"].id)
        payload = dict(payload)
        payload.update({k: ev[k] for k in ("files_changed", "diff", "tests_executed", "tests_passed", "tests_failed", "test_output", "tests_run_by")})
        payload.update({k: ev[k] for k in ("audit_verdict", "audit_material", "audit_minor", "shots", "stray_colors", "stray_fonts", "stray_radii", "audit_path",
                                            "static_findings", "openapi_summary", "spectral", "schemathesis", "adr", "evidence_kind", "checks", "artifact_findings") if k in ev})
        return payload

    async def _run_task(self, ctx, spec, plan, done, obj_id, sandbox, wmap, profile, summary, *, first_result=None,
                        task_row=None) -> AsyncGenerator[Event, None]:
        role, attempt, feedback, prior = spec["required_role"], 0, spec.pop("_integration_feedback", None), None
        chain = self.dept.chain(role, self.policy.reassign_chain)
        retries_left = self.policy.max_retries
        escalate_streak = 0      # consecutive "no worker action can meet this" reviews (2026-10-08: twelve such attempts burned on one task)
        t = task_row or self.fleet.store.add(Task(title=spec["title"], task_class=spec.get("task_class", "unspecified"),
                                                  required_role=role, spec=spec, parent_id=obj_id))
        final: dict | None = None
        while True:
            attempt += 1
            task = self._task_dict(spec, t, obj_id, role, attempt, feedback, prior, done, sandbox, wmap, profile)
            if attempt == 1 and first_result is not None:
                r = first_result                        # executed in a parallel wave; merged evidence already collected
                yield _ev(ctx, self.name, f"MERGED {t.id} ({spec['key']}) from parallel wave: {r.get('status')}")
            else:
                async for ev in self._dispatch(ctx, task):
                    yield ev
                r = ctx.session.state.get("task_result") or {}
            if r.get("status") in ("budget_blocked", "waiting_runtime"):
                t.status, t.result = r["status"], r
                self.fleet.store.update(t)
                summary["tasks"][spec["key"]] = {"status": r["status"], "task_id": t.id, "message": r.get("message") or r.get("error")}
                raise _Stop(r["status"], r.get("message") or r.get("error") or r["status"])
            output = r.get("content") or ""
            evidence = {k: r.get(k) for k in ("files_changed", "tests_executed", "tests_passed", "tests_failed",
                                              "test_output", "diff", "tests_run_by")} if sandbox is not None else None
            if evidence is not None and not evidence.get("files_changed"):
                # An attempt that changed nothing (the work already exists from an earlier attempt or task) has no diff to judge.
                # Reviewers cannot read files, so attach the current contents of the files the task names (measured 2026-10-07:
                # a finished test task was rejected for "cannot see the test files" until the attempt cap).
                evidence["context_files"] = _named_files(sandbox, spec)
            if evidence is not None and r.get("evidence_kind") == "audit":
                evidence.update({k: r.get(k) for k in ("audit_verdict", "audit_material", "audit_minor", "shots", "stray_colors",
                                                       "stray_fonts", "stray_radii", "audit_path", "layout_findings")})
            if evidence is not None and r.get("evidence_kind") == "backend":
                evidence.update({k: r.get(k) for k in ("audit_verdict", "audit_material", "audit_minor", "audit_path", "static_findings",
                                                       "openapi_summary", "spectral", "schemathesis", "adr")})
            if evidence is not None and str(r.get("evidence_kind") or "").startswith(("checks:", "artifact:")):
                evidence.update({k: r.get(k) for k in ("audit_verdict", "audit_material", "audit_minor", "audit_path", "checks", "artifact_findings")})
            exhausted = r.get("status") == "failed" and "rounds" in str(r.get("error") or "")
            if exhausted:
                boosted = boosted_rounds(int(task.get("max_rounds") or profile.max_rounds))
                if boosted > int(task.get("max_rounds") or 0):
                    spec["_rounds_boost"] = boosted      # the next attempt gets more rounds; the cap is the harness's, not the worker's
                    yield _ev(ctx, self.name, f"ROUNDS {t.id}: attempt {attempt} hit the {task.get('max_rounds')}-round cap; next attempt gets {boosted}")
            if r.get("status") != "succeeded" and not (exhausted and evidence_green(evidence)):
                # A worker that ran out of tool rounds with harness-verified passing tests and changed files has done the
                # work; it is reviewed on that evidence (measured: blind retries cost 28 rounds / 218k tokens on one task).
                finish = "run the tests once, then finish" if self.dept.evidence in ("tests", "backend") or self.dept.evidence.startswith("checks:") \
                    else "write each file once with write_file, then finish"
                hint = f" You ran out of tool rounds: do the work in fewer steps, {finish} with a summary." if exhausted else ""
                verdict = Verdict("retry", 0.0, f"worker failed: {r.get('error')}.{hint}")
            else:
                if exhausted:
                    output = (output or "") + "\n[worker ran out of tool rounds; judged on harness evidence]"
                try:
                    verdict = await self._review(task, output, attempt, evidence, obj_id=obj_id, task_id=t.id)
                except RuntimeLimited as e:
                    raise self._limited(e)
                except BudgetExceeded as e:
                    raise _Stop("budget_blocked", str(e))
                except ValueError as e:
                    verdict = Verdict("retry", 0.0, f"reviewer output unparseable ({e}); produce a complete answer")
                if verdict.verdict == "accept" and verdict.score < self.policy.threshold:
                    verdict = Verdict("retry", verdict.score, verdict.feedback or "score below acceptance threshold")
            if hasattr(self.fleet.telemetry, "set_verdict"):
                self.fleet.telemetry.set_verdict(t.id, verdict.verdict, verdict.score, role=role)
            if verdict.verdict in ("retry", "reassign") and (r.get("status") == "succeeded" or exhausted):
                record_rejection(self.fleet.telemetry, role, spec.get("task_class"), verdict.feedback, origin=f"review:{role}:{verdict.tier}")
            yield _ev(ctx, self.name, f"REVIEW[{verdict.tier}] {t.id} attempt {attempt}: {verdict.verdict} score={verdict.score:.2f} {verdict.feedback[:100]}")
            if verdict.tier.startswith("board/"):
                summary.setdefault("board", []).append(f"evaluate {spec['key']} attempt {attempt}: {verdict.tier.split('/', 1)[1]}")

            if verdict.new_tasks:
                added = plan.add(verdict.new_tasks, profile.max_tasks, self.dept)
                for a in added:
                    deps = a.setdefault("depends_on", [])
                    if spec["key"] not in deps:
                        deps.append(spec["key"])
                if added:
                    yield _ev(ctx, self.name, f"FOLLOW-UP from review: +{len(added)} tasks: " + ", ".join(a['key'] for a in added), {"plan": plan.tasks})

            if verdict.verdict == "accept" and sandbox is not None:
                # Git Manager (GIT-004/005/006): commit exactly this task's files as a Conventional Commit with trailers; a secret
                # in the change blocks the commit and turns the acceptance into a retry with the scan findings as feedback.
                try:
                    gres = self.git.commit_task(sandbox.root, {"id": t.id, "parent_id": obj_id, "task_class": spec.get("task_class"), "title": spec.get("title") or spec["key"]},
                                                body=(f"Accepted by the board (score {verdict.score:.2f}).") , operation_id=f"gitop-{t.id}-a{attempt}")
                except Exception as e:  # noqa: BLE001
                    gres = None
                    yield _ev(ctx, self.name, f"GIT commit skipped: {e}")
                if gres is not None:
                    summary.setdefault("git", []).append(gres.human())
                    if gres.status == "success":
                        yield _ev(ctx, self.name, f"GIT commit {gres.resulting_ref_sha[:10]} {gres.detail.get('message', '')[:80]}")
                    elif gres.status == "blocked" and "GIT-006" in (gres.error or ""):
                        verdict = Verdict("retry", 0.0, f"{gres.error}. {gres.next_action}")
                        record_rejection(self.fleet.telemetry, role, spec.get("task_class"), verdict.feedback, origin="git:secret_scan")
                        yield _ev(ctx, self.name, f"GIT BLOCKED {t.id}: {gres.error[:140]}")
                    elif gres.status not in ("noop", "blocked"):
                        yield _ev(ctx, self.name, f"GIT {gres.status}: {gres.error or ''}")
            if verdict.verdict == "accept":
                done[spec["key"]] = output
                t.status, t.result, t.attempts = "succeeded", {"content": output, "score": verdict.score, "role": role, "attempts": attempt}, attempt
                final = {"status": "succeeded", "role": role, "attempts": attempt, "score": verdict.score, "task_id": t.id}
                break
            ceo_available = (self.policy.escalate_to in self.fleet.runtimes
                             and summary.get("ceo_consults", 0) < self.policy.max_consults_per_objective)
            escalate_streak = escalate_streak + 1 if verdict.verdict == "escalate" else 0
            if escalate_streak >= ESCALATE_STREAK_STOP:
                t.status, t.error = "failed", (f"blocked for the owner: the review said {escalate_streak} times in a row that no worker action "
                                               f"can meet the criteria; last feedback: {verdict.feedback}")
                self.fleet.store.update(t)
                final = {"status": "failed", "role": role, "attempts": attempt, "feedback": t.error, "task_id": t.id, "blocked_for_owner": True}
                yield _ev(ctx, self.name, f"BLOCKED {t.id} ({spec['key']}): {t.error[:200]}")
                break
            if verdict.verdict == "escalate":
                reason = verdict.escalation_reason
                allowed = (reason in self.policy.escalation_reasons and (attempt >= 2 or reason == "security_sensitive")
                           and ceo_available)
                if not allowed:
                    verdict = Verdict("retry", verdict.score, f"escalation refused ({reason}, attempt {attempt}); fix: {verdict.feedback}")
                else:
                    try:
                        advice = await self._ceo_advice(spec, output, reason, verdict.feedback, objective_id=obj_id, task_id=t.id)
                    except RuntimeLimited as e:
                        raise self._limited(e)
                    summary["ceo_consults"] = summary.get("ceo_consults", 0) + 1
                    yield _ev(ctx, self.name, f"CEO DECISION for {t.id} ({reason}): {advice[:120]}")
                    deferred = self._defer_for(ctx, spec, t, plan, profile, obj_id, advice, summary)
                    if deferred is not None:
                        yield deferred
                        return
                    feedback = f"Technical CEO decision ({reason}):\n{advice}\n\nReviewer feedback: {verdict.feedback}"
                    prior, retries_left = output, self.policy.max_retries
                    continue
            feedback, prior = verdict.feedback, output
            if (self.dept.evidence == "backend" or self.dept.evidence.startswith(("checks:", "artifact:"))) and evidence \
                    and evidence.get("audit_verdict") == "FAIL" and evidence.get("test_output"):
                feedback += "\n\nHarness audit of your attempt (fix every material finding; run check_backend before finishing):\n" + evidence["test_output"]
            if self.dept.evidence == "audit" and evidence and evidence.get("test_output"):
                feedback += "\n\nHarness audit of your attempt (fix every material finding; run check_layout/check_tokens before finishing):\n" + evidence["test_output"]
                shots = [s for s in (evidence.get("shots") or []) if s.endswith(("-desktop.png", "-mobile.png"))][:2]
                if shots and evidence.get("audit_verdict") == "FAIL":
                    # a text-only worker cannot see what the auditor saw: the fix attempt goes to a vision-capable worker
                    # with the screenshots attached (measured 2026-10-02: two objectives failed on layout the worker could not see)
                    spec["_attachments"], spec["_capability_override"] = shots, "design.frontend_vision"
                    feedback += "\n\nThe screenshots of your attempt at desktop and mobile width are attached: look at them before editing."
                else:
                    spec.pop("_attachments", None); spec.pop("_capability_override", None)
            if attempt >= self.policy.max_attempts:
                t.status, t.error = "failed", f"attempt cap {self.policy.max_attempts} reached; last feedback: {feedback}"
                final = {"status": "failed", "role": role, "attempts": attempt, "feedback": t.error, "task_id": t.id}
                break
            # A struggling task gets the CTO's guidance on every rejected attempt from consult_after on (owner's
            # decision 2026-10-01: senior models guide whenever work struggles; the per-objective consult cap is a safety stop).
            if attempt >= self.policy.consult_after_failed_attempts and ceo_available:
                try:
                    advice = await self._ceo_advice(spec, output, f"struggling (attempt {attempt}, {role})", feedback, objective_id=obj_id, task_id=t.id)
                except RuntimeLimited as e:
                    raise self._limited(e)
                summary["ceo_consults"] = summary.get("ceo_consults", 0) + 1
                yield _ev(ctx, self.name, f"CEO GUIDANCE for {t.id} (attempt {attempt}): {advice[:120]}")
                deferred = self._defer_for(ctx, spec, t, plan, profile, obj_id, advice, summary)
                if deferred is not None:
                    yield deferred
                    return
                feedback = f"Technical CEO guidance (attempt {attempt}):\n{advice}\n\nReviewer feedback: {feedback}"
                if verdict.verdict == "reassign" and chain:
                    role = chain.pop(0)
                retries_left = self.policy.max_retries
                continue
            if verdict.verdict == "retry" and retries_left > 0:
                retries_left -= 1
                continue
            if chain:
                role, retries_left = chain.pop(0), self.policy.max_retries
                continue
            if ceo_available:
                # reassign chain exhausted before the consult threshold: one CEO decision, then a final attempt
                try:
                    advice = await self._ceo_advice(spec, output, "reassign_chain_exhausted", feedback, objective_id=obj_id, task_id=t.id)
                except RuntimeLimited as e:
                    raise self._limited(e)
                summary["ceo_consults"] = summary.get("ceo_consults", 0) + 1
                yield _ev(ctx, self.name, f"CEO DECISION for {t.id} (reassign_chain_exhausted): {advice[:120]}")
                deferred = self._defer_for(ctx, spec, t, plan, profile, obj_id, advice, summary)
                if deferred is not None:
                    yield deferred
                    return
                feedback = f"Technical CEO decision (reassign chain exhausted):\n{advice}\n\nLast reviewer feedback: {feedback}"
                ceo_available = False
                retries_left = 0
                continue
            t.status, t.error = "failed", feedback
            final = {"status": "failed", "role": role, "attempts": attempt, "feedback": feedback, "task_id": t.id}
            break
        self.fleet.store.update(t)
        summary["tasks"][spec["key"]] = final
        if final["status"] != "succeeded":
            raise _Stop("failed", f"task {spec['key']} failed: {final.get('feedback', '')[:200]}")
