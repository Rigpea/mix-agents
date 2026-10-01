"""Technical Manager loop as an ADK agent (Phase 4).

objective -> decompose (Manager runtime) -> for each task in dependency order:
  dispatch to worker/senior sub-agent -> review (Manager runtime)
  -> accept | retry (same role, with feedback) | reassign (next role in chain)
  -> escalate (CEO runtime) when allowed
-> objective_result in session state.

Budget stops and runtime limits end the loop immediately with a clear status.
"""
from __future__ import annotations

import json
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

from mix_agents.agents.lessons import lessons_block, record_rejection
from mix_agents.agents.prompts import ROLE_PROMPTS, decompose_prompt, review_prompt, worker_prompt_with_feedback
from mix_agents.providers.claude_runtime import RuntimeLimited
from mix_agents.state import Task

_JSON_RE = re.compile(r"\{.*\}", re.S)


def parse_json_block(text: str) -> dict:
    """Accept bare JSON or JSON inside ```fences```; raise ValueError otherwise."""
    m = _JSON_RE.search(text or "")
    if not m:
        raise ValueError("no JSON object in text")
    return json.loads(m.group(0))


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

    @classmethod
    def load(cls, path: Path) -> "Policy":
        d = yaml.safe_load(path.read_text())
        m, e = d.get("manager", {}), d.get("escalation", {})
        return cls(runtime_role=m.get("runtime_role", "technical_manager"), max_tasks=int(m.get("max_tasks_per_objective", 12)),
                   max_retries=int(m.get("max_retries_per_task", 2)), max_attempts=int(m.get("max_attempts_per_task", 4)),
                   threshold=float(m.get("acceptance_threshold", 0.7)),
                   reassign_chain={k: list(v or []) for k, v in (d.get("reassign_chain") or {}).items()},
                   escalate_to=e.get("to_role", "technical_ceo"), escalation_reasons=set(e.get("reasons") or []))


PLAN_ROLES = ("coding_worker", "debug_worker", "visual_worker", "senior_engineer")


@dataclass
class Plan:
    tasks: list[dict]
    notes: str = ""
    coerced: list[str] = field(default_factory=list)   # keys whose role was outside PLAN_ROLES

    @classmethod
    def parse(cls, text: str, max_tasks: int) -> "Plan":
        d = parse_json_block(text)
        tasks = d.get("tasks") or []
        if not tasks:
            raise ValueError("plan has no tasks")
        if len(tasks) > max_tasks:
            raise ValueError(f"plan has {len(tasks)} tasks > max {max_tasks}")
        keys = {t["key"] for t in tasks}
        coerced = []
        for t in tasks:
            for req in ("key", "title", "required_role", "prompt"):
                if not t.get(req):
                    raise ValueError(f"task missing {req}: {t}")
            if t["required_role"] not in PLAN_ROLES:
                # The Manager may never assign frontier roles (CEO/Manager) or unknown roles in a plan.
                # Escalation to the CEO happens only through the gated review path.
                coerced.append(f"{t['key']}:{t['required_role']}->coding_worker")
                t["required_role"] = "coding_worker"
            for dep in t.get("depends_on") or []:
                if dep not in keys:
                    raise ValueError(f"task {t['key']} depends on unknown {dep}")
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


@dataclass
class Verdict:
    verdict: str
    score: float
    feedback: str = ""
    escalation_reason: str | None = None

    @classmethod
    def parse(cls, text: str) -> "Verdict":
        d = parse_json_block(text)
        v = str(d.get("verdict", "")).lower()
        if v not in ("accept", "retry", "reassign", "escalate"):
            raise ValueError(f"bad verdict {v!r}")
        return cls(v, float(d.get("score", 0.0)), d.get("feedback") or "", d.get("escalation_reason"))


def _ev(ctx: InvocationContext, author: str, text: str, delta: dict | None = None, escalate: bool = False) -> Event:
    return Event(invocation_id=ctx.invocation_id, author=author,
                 content=types.Content(role="model", parts=[types.Part(text=text)]),
                 actions=EventActions(state_delta=delta or {}, escalate=escalate))


class ManagerAgent(BaseAgent):
    """Runs one objective end to end. Expects session state 'objective' = {objective, context?, id?}."""

    model_config = {"arbitrary_types_allowed": True}
    fleet: Any      # FleetContext
    policy: Any     # Policy

    async def _manager_call(self, prompt: str, *, task_id: str, task_class: str, objective_id: str | None = None) -> str:
        return await self._runtime_call(self.policy.runtime_role, prompt, task_id=task_id, task_class=task_class, objective_id=objective_id)

    async def _ceo_advice(self, spec: dict, output: str, reason: str, feedback: str, *, objective_id: str, task_id: str) -> str:
        """The CEO decides; it never implements. One short, tool-less call; the decision goes back to the worker tier."""
        prompt = (f"Escalation reason: {reason}\nTask: {spec['title']}\nInstructions given to the worker:\n{spec['prompt']}\n\n"
                  f"Acceptance criteria:\n- " + "\n- ".join(spec.get("acceptance_criteria") or []) +
                  f"\n\nLatest worker output:\n{output[:4000]}\n\nManager's concern:\n{feedback}\n\n"
                  "Give the decision and the concrete constraints the worker must follow, in under 250 words. Do not write the code.")
        return await self._runtime_call(self.policy.escalate_to, prompt, task_id=task_id, task_class="escalation", objective_id=objective_id)

    async def _runtime_call(self, role: str, prompt: str, *, task_id: str, task_class: str, objective_id: str | None = None) -> str:
        from mix_agents.telemetry import ExecutionRecord
        rt = self.fleet.runtimes[role]
        act = getattr(self.fleet.telemetry, "set_activity", None)
        if act: act(f"mgr-{task_id}-{task_class}", role=role, model=rt.model, status="running", detail=task_class, objective_id=objective_id)
        rec = ExecutionRecord(task_id=task_id, parent_task_id=objective_id, agent_role=role,
                              capability=role, model=rt.model, provider="claude_code", task_class=task_class,
                              runtime_kind="subscription", cost_source="subscription")
        if not self.fleet.availability.available(rt.name):
            st = self.fleet.store.runtime(rt.name)
            self.fleet.telemetry.write(rec.finish("escalated", error=st.human()))
            raise RuntimeLimited(rt.name, st.unavailable_until, st.limit_type, st.human())
        try:
            res = await rt.run_async(prompt, system_prompt=ROLE_PROMPTS[role], allowed_tools=[])
        except RuntimeLimited as e:
            self.fleet.telemetry.write(rec.finish("escalated", error=str(e)))
            raise
        except Exception as e:  # noqa: BLE001
            self.fleet.telemetry.write(rec.finish("failed", error=str(e)))
            raise
        rec.input_tokens, rec.cached_tokens, rec.output_tokens = res.input_tokens, res.cached_tokens, res.output_tokens
        rec.nominal_cost_usd = res.nominal_cost_usd
        self.fleet.telemetry.write(rec.finish("succeeded"))
        if act: act(f"mgr-{task_id}-{task_class}", role=role, model=rt.model, status="succeeded", detail=task_class, tool_calls=res.num_turns)
        return res.text

    async def _dispatch(self, ctx: InvocationContext, task: dict) -> AsyncGenerator[Event, None]:
        sub = next(a for a in self.sub_agents if a.name == task["required_role"])
        yield _ev(ctx, self.name, f"DISPATCH {task['id']} ({task['key']}) -> {task['required_role']} attempt {task['attempt']}",
                  {"task": task})
        async for ev in sub.run_async(ctx):
            yield ev

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        obj = ctx.session.state.get("objective") or {}
        objective, context = obj.get("objective", ""), obj.get("context")
        obj_id = obj.get("id") or f"obj-{abs(hash(objective)) % 10**8}"
        summary: dict[str, Any] = {"objective_id": obj_id, "tasks": {}, "status": "running"}

        # 0. sandbox: a git worktree of the target repo (or a temp repo) shared by this objective's tasks
        sandbox = None
        if obj.get("repo") or obj.get("sandbox_temp"):
            from mix_agents import settings
            from mix_agents.tools import Sandbox, SandboxError
            try:
                sandbox = (Sandbox.worktree(Path(obj["repo"]), obj_id, settings.STATE_DIR / "worktrees")
                           if obj.get("repo") else Sandbox.temp())
            except SandboxError as e:
                summary.update(status="failed", error=f"sandbox: {e}")
                yield _ev(ctx, self.name, f"FAILED sandbox: {e}", {"objective_result": summary}, escalate=True); return
            summary["sandbox"] = str(sandbox.root)
            summary["branch"] = sandbox.branch
            context = (context or "") + f"\n\nWorkers operate inside a workspace copy of the repository. Top-level entries: " \
                      + ", ".join(sorted(p.name + ('/' if p.is_dir() else '') for p in sandbox.root.iterdir() if p.name != '.git')[:40])
            yield _ev(ctx, self.name, f"SANDBOX {sandbox.root} (branch {sandbox.branch})")

        # 1. decompose
        try:
            plan = Plan.parse(await self._manager_call(decompose_prompt(objective, context, self.policy.max_tasks),
                                                       task_id=obj_id, task_class="decompose", objective_id=obj_id), self.policy.max_tasks)
        except RuntimeLimited as e:
            st = self.fleet.availability.mark_limited(e.runtime, resets_at=e.resets_at, limit_type=e.limit_type, reason=e.detail)
            summary.update(status="waiting_runtime", runtime=e.runtime, resets_at=e.resets_at, message=st.human())
            yield _ev(ctx, self.name, st.human(), {"objective_result": summary}, escalate=True); return
        except ValueError as e:
            summary.update(status="failed", error=f"decompose: {e}")
            yield _ev(ctx, self.name, f"FAILED decompose: {e}", {"objective_result": summary}, escalate=True); return
        yield _ev(ctx, self.name, f"PLAN {len(plan.tasks)} tasks: " + ", ".join(t['key'] for t in plan.ordered())
                  + (f"  (role coerced: {', '.join(plan.coerced)})" if plan.coerced else ""), {"plan": plan.tasks})

        # 2. execute in dependency order
        outputs: dict[str, str] = {}
        for spec in plan.ordered():
            role, attempt, feedback, prior = spec["required_role"], 0, None, None
            chain = list(self.policy.reassign_chain.get(role, []))
            retries_left = self.policy.max_retries
            ceo_advised = False
            t = self.fleet.store.add(Task(title=spec["title"], task_class=spec.get("task_class", "unspecified"),
                                          required_role=role, spec=spec, parent_id=obj_id))
            final: dict | None = None
            while True:
                attempt += 1
                upstream = {k: outputs[k] for k in (spec.get("depends_on") or []) if k in outputs}
                task = {**spec, "id": t.id, "parent_id": obj_id, "required_role": role, "attempt": attempt,
                        "system": (ROLE_PROMPTS.get(role) or "") + lessons_block(self.fleet.telemetry, role, spec.get("task_class")),
                        "allowed_tools": spec.get("allowed_tools") or None,
                        "prompt": worker_prompt_with_feedback(spec, feedback, prior, upstream)}
                if sandbox is not None:
                    task["sandbox"] = str(sandbox.root)
                    if role in ("technical_ceo",):
                        task.pop("sandbox")  # the CEO decides; it does not edit
                else:
                    task["allowed_tools"] = spec.get("allowed_tools", [])
                async for ev in self._dispatch(ctx, task):
                    yield ev
                r = ctx.session.state.get("task_result") or {}
                if r.get("status") in ("budget_blocked", "waiting_runtime"):
                    t.status, t.result = r["status"], r
                    self.fleet.store.update(t)
                    summary["tasks"][spec["key"]] = {"status": r["status"], "task_id": t.id, "message": r.get("message") or r.get("error")}
                    summary.update(status=r["status"], message=r.get("message") or r.get("error"))
                    yield _ev(ctx, self.name, f"STOP objective: {summary['message']}", {"objective_result": summary}, escalate=True); return
                output = r.get("content") or ""
                if r.get("status") != "succeeded":
                    verdict = Verdict("retry", 0.0, f"worker failed: {r.get('error')}")
                else:
                    try:
                        evidence = {k: r.get(k) for k in ("files_changed", "tests_executed", "tests_passed", "tests_failed",
                                                          "test_output", "diff", "tests_run_by")} if sandbox is not None else None
                        verdict = Verdict.parse(await self._manager_call(review_prompt(task, output, attempt, evidence),
                                                                         task_id=t.id, task_class="review", objective_id=obj_id))
                    except RuntimeLimited as e:
                        st = self.fleet.availability.mark_limited(e.runtime, resets_at=e.resets_at, limit_type=e.limit_type, reason=e.detail)
                        summary.update(status="waiting_runtime", runtime=e.runtime, resets_at=e.resets_at, message=st.human())
                        yield _ev(ctx, self.name, st.human(), {"objective_result": summary}, escalate=True); return
                    except ValueError as e:
                        verdict = Verdict("retry", 0.0, f"reviewer output unparseable ({e}); produce a complete answer")
                    if verdict.verdict == "accept" and verdict.score < self.policy.threshold:
                        verdict = Verdict("retry", verdict.score, verdict.feedback or "score below acceptance threshold")
                if hasattr(self.fleet.telemetry, "set_verdict"):
                    self.fleet.telemetry.set_verdict(t.id, verdict.verdict, verdict.score, role=role)
                if verdict.verdict in ("retry", "reassign") and r.get("status") == "succeeded":
                    record_rejection(self.fleet.telemetry, role, spec.get("task_class"), verdict.feedback, origin=f"review:{role}")
                yield _ev(ctx, self.name, f"REVIEW {t.id} attempt {attempt}: {verdict.verdict} score={verdict.score:.2f} {verdict.feedback[:100]}")

                if verdict.verdict == "accept":
                    outputs[spec["key"]] = output
                    t.status, t.result, t.attempts = "succeeded", {"content": output, "score": verdict.score, "role": role, "attempts": attempt}, attempt
                    final = {"status": "succeeded", "role": role, "attempts": attempt, "score": verdict.score, "task_id": t.id}
                    break
                if verdict.verdict == "escalate":
                    reason = verdict.escalation_reason
                    # Gate: allowed reason AND the worker tier has already had a retry (security issues may escalate at once).
                    # The CEO advises once per task; it never becomes the executor.
                    allowed = (reason in self.policy.escalation_reasons and (attempt >= 2 or reason == "security_sensitive")
                               and not ceo_advised and self.policy.escalate_to in self.fleet.runtimes)
                    if not allowed:
                        verdict = Verdict("retry", verdict.score, f"escalation refused ({reason}, attempt {attempt}); fix: {verdict.feedback}")
                    else:
                        try:
                            advice = await self._ceo_advice(spec, output, reason, verdict.feedback, objective_id=obj_id, task_id=t.id)
                        except RuntimeLimited as e:
                            st = self.fleet.availability.mark_limited(e.runtime, resets_at=e.resets_at, limit_type=e.limit_type, reason=e.detail)
                            summary.update(status="waiting_runtime", runtime=e.runtime, resets_at=e.resets_at, message=st.human())
                            yield _ev(ctx, self.name, st.human(), {"objective_result": summary}, escalate=True); return
                        ceo_advised = True
                        yield _ev(ctx, self.name, f"CEO DECISION for {t.id} ({reason}): {advice[:120]}")
                        feedback = f"Technical CEO decision ({reason}):\n{advice}\n\nReviewer feedback: {verdict.feedback}"
                        prior, retries_left = output, self.policy.max_retries
                        continue  # same worker tier implements the decision
                # retry or reassign (hard cap on total attempts per task across all tiers)
                feedback, prior = verdict.feedback, output
                if attempt >= self.policy.max_attempts:
                    t.status, t.error = "failed", f"attempt cap {self.policy.max_attempts} reached; last feedback: {feedback}"
                    final = {"status": "failed", "role": role, "attempts": attempt, "feedback": t.error, "task_id": t.id}
                    break
                if verdict.verdict == "retry" and retries_left > 0:
                    retries_left -= 1
                    continue
                if chain:
                    role, retries_left = chain.pop(0), self.policy.max_retries
                    continue
                if not ceo_advised and self.policy.escalate_to in self.fleet.runtimes:
                    try:
                        advice = await self._ceo_advice(spec, output, "reassign_chain_exhausted", feedback, objective_id=obj_id, task_id=t.id)
                    except RuntimeLimited as e:
                        st = self.fleet.availability.mark_limited(e.runtime, resets_at=e.resets_at, limit_type=e.limit_type, reason=e.detail)
                        summary.update(status="waiting_runtime", runtime=e.runtime, resets_at=e.resets_at, message=st.human())
                        yield _ev(ctx, self.name, st.human(), {"objective_result": summary}, escalate=True); return
                    ceo_advised = True
                    yield _ev(ctx, self.name, f"CEO DECISION for {t.id} (reassign_chain_exhausted): {advice[:120]}")
                    feedback = f"Technical CEO decision (reassign chain exhausted):\n{advice}\n\nLast reviewer feedback: {feedback}"
                    retries_left = 0
                    continue  # one final attempt by the current (highest) tier
                t.status, t.error = "failed", feedback
                final = {"status": "failed", "role": role, "attempts": attempt, "feedback": feedback, "task_id": t.id}
                break
            self.fleet.store.update(t)
            summary["tasks"][spec["key"]] = final
            if final["status"] != "succeeded":
                summary["status"] = "failed"
                yield _ev(ctx, self.name, f"OBJECTIVE FAILED at {spec['key']}: {final}", {"objective_result": summary}, escalate=True)
                return

        summary["status"] = "succeeded"
        summary["outputs"] = outputs
        if sandbox is not None:
            summary["files_changed"] = sandbox.changed_files()
            summary["diff"] = sandbox.diff()
        yield _ev(ctx, self.name, f"OBJECTIVE DONE {obj_id}: {len(outputs)} tasks accepted", {"objective_result": summary})
