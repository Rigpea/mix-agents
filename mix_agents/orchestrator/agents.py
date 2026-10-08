"""Google ADK control plane (Phase 3).

All agents here are deterministic `BaseAgent`s: no Gemini model is needed to
run the fleet. The LLM work happens inside the tools they call:

- WorkerAgent      -> Router.complete(capability, ...)   (API workers, budget-guarded)
- ClaudeRoleAgent  -> ClaudeRuntime.run_async(...)       (subscription runtimes)
- FleetDirector    -> parses a task request, checks approval gates and runtime
                      availability, records state, dispatches to a sub-agent

Session state keys (the inter-agent bus):
  task            the current request dict
  task_result     dict written by the executing agent
  approvals       {task_id: True} set by a human; gate for spec.requires_approval
  runtime_status  {runtime_name: human-readable availability}
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.genai import types

from mix_agents.budgets import BudgetExceeded
from mix_agents.providers import Message
from mix_agents.providers.base import ProviderCreditExhausted, ProviderError
from mix_agents.providers.claude_runtime import ClaudeRuntime, RuntimeLimited
from mix_agents.routing import NoEligibleCandidate, Router
from mix_agents.state import RuntimeAvailability, Task, TaskStore
from mix_agents.telemetry import ExecutionRecord, TelemetrySink

from mix_agents.departments import department_names, load_department  # noqa: E402
from mix_agents.departments.engineering import CLAUDE_ROLES, WORKER_ROLES  # noqa: E402  (engineering pack owns the role lists)


def agent_name(capability: str) -> str:
    """ADK agent names must be Python identifiers; department-prefixed capabilities ("design.frontend") are mapped."""
    return capability.replace(".", "__")


def all_worker_roles() -> tuple[str, ...]:
    """Worker capabilities across every department pack (engineering first, unchanged order)."""
    out = list(WORKER_ROLES)
    for name in department_names():
        for r in load_department(name).worker_roles:
            if r not in out:
                out.append(r)
    return tuple(out)


@dataclass
class FleetContext:
    router: Router
    store: TaskStore
    availability: RuntimeAvailability
    telemetry: TelemetrySink
    runtimes: dict[str, Any]             # role -> runtime adapter (ClaudeRuntime | CodexRuntime; same contract)


def _event(ctx: InvocationContext, author: str, text: str, state_delta: dict | None = None, escalate: bool = False) -> Event:
    return Event(
        invocation_id=ctx.invocation_id, author=author,
        content=types.Content(role="model", parts=[types.Part(text=text)]),
        actions=EventActions(state_delta=state_delta or {}, escalate=escalate),
    )


def _task_from_state(ctx: InvocationContext) -> dict:
    task = ctx.session.state.get("task")
    if not isinstance(task, dict):
        raise ValueError("session state has no 'task' dict")
    return task


def _checkpoint_before_task(sb, task: dict) -> None:
    """Commit everything in the workspace before a task runs, so this task's diff/changed_files are its own and a
    test-writing revert restores the pre-task state instead of deleting files earlier tasks created (measured: the first
    version of the guard emptied csvstats.py that way)."""
    # Git Manager checkpoint (GIT-004/005/020): scoped stage of the uncommitted work, Conventional Commit `chore(mix): checkpoint
    # before <task>` with trailers; no-op on a clean tree; never `git add -A`.
    try:
        from mix_agents.git_ops import GitOps
        g = GitOps()
        g.adapter.mark_owned(sb.root)
        r = g.checkpoint(sb.root, {"id": task.get("id", "task"), "parent_id": task.get("parent_id")})
        if r.status in ("failed", "blocked"):
            print(f"[git] checkpoint {r.status}: {r.error}")
    except Exception as e:  # noqa: BLE001 - a checkpoint problem is reported, never fatal
        print(f"[git] checkpoint unavailable: {e}")


def _guard_test_writing(sb, task: dict, ev: dict, reverted: list[str] | None = None) -> dict:
    """For test_writing tasks, discard non-test edits (relative to the pre-task checkpoint) and note it in the evidence.
    Call once with ev={} BEFORE the harness test run (does the revert, returns the list under 'reverted_non_test_files'),
    then again with the collected evidence and that list to annotate it."""
    from mix_agents.tools.sandbox import is_test_path
    if task.get("task_class") != "test_writing":
        return ev
    if reverted is None:
        offending = [f for f in sb.changed_files() if not is_test_path(f)]
        reverted = sb.revert(offending) if offending else []
    if not reverted:
        return ev
    ev["reverted_non_test_files"] = reverted
    ev["files_changed"] = [f for f in ev.get("files_changed") or [] if f not in reverted]
    ev["test_output"] = (f"[harness] reverted edits to non-test files (test-writing tasks may not change the code under test): "
                         f"{', '.join(reverted)}\n" + (ev.get("test_output") or ""))
    return ev


async def execute_worker_task(fleet, capability: str, task: dict) -> dict:
    """Run one API-worker task (tool loop in its sandbox when one is given) and return the task_result payload.
    Shared by the ADK WorkerAgent and the Manager's parallel waves, so both paths record identical telemetry."""
    from mix_agents.agents.lessons import lessons_block
    system = task.get("system") or ("You are a careful software engineer. Be concise."
                                    + lessons_block(fleet.telemetry, capability, task.get("task_class")))
    messages = [Message("system", system), Message("user", task["prompt"])]
    override = task.get("_capability_override")
    attachments = [Path(a) for a in (task.get("_attachments") or []) if Path(a).exists()]
    if override and attachments:
        from mix_agents.providers import image_part_from_file, text_part
        parts = [text_part(task["prompt"])]
        for a in attachments[:3]:
            try:
                parts += [text_part(f"{'Reference' if 'references' in str(a) else 'Screenshot'} {a.name}:"), image_part_from_file(a)]
            except (ValueError, OSError):
                pass
        messages[1] = Message("user", parts)
        capability = override          # a vision-capable candidate set; role accounting (attempts, chain) is unchanged
    loop = asyncio.get_running_loop()
    runner = None
    sandbox_path = task.get("sandbox")
    if sandbox_path:
        from mix_agents.tools import Sandbox, ToolRunner
        sb = Sandbox(root=Path(sandbox_path))
        _checkpoint_before_task(sb, task)
        from mix_agents.departments import extra_worker_tools
        extra = extra_worker_tools(task.get("evidence_kind") or "tests", sb)
        runner = ToolRunner(sb, allowed=set(task["allowed_tools"]) if task.get("allowed_tools") else None, extra_tools=extra)
        if task.get("evidence_kind") == "backend":
            messages[0] = Message("system", messages[0].text + "\n\nYou have tools to list, read and write files inside a workspace, run "
                                  "allow-listed commands (pytest, python), plus check_backend (the harness's own checks: static security scan of "
                                  "changed Python files, OpenAPI export of the FastAPI app with a Spectral lint). Work test-first, run the suite, then "
                                  "run check_backend and fix every material finding before you finish; write complete files.")
        if task.get("evidence_kind") == "audit":
            messages[0] = Message("system", messages[0].text + "\n\nYou have tools to list, read and write files inside a "
                                  "workspace, plus check_layout (renders a page at 390/834/1440 and measures overflow, headline lines, tiny "
                                  "text, decorated lists) and check_tokens (values outside DESIGN.md). Read DESIGN.md and design/brief.json "
                                  "first, write each file ONCE with write_file as a complete file (no placeholders; do not build a file up "
                                  "with many edit_file calls; a file longer than about 350 lines goes in two parts: write_file for the first "
                                  "part ending with a marker comment, then one edit_file that replaces the marker with the rest, so no single "
                                  "tool call exceeds the output limit), then run check_layout on every page and check_tokens on every file you wrote "
                                  "and fix every finding (overflow: the listed selectors need max-width:100%, min-width:0, flex-wrap or "
                                  "smaller clamp(); bullets: list-style:none). You may not finish while either check fails. The harness "
                                  "re-runs the same checks plus an auditor. When done, reply with a short summary of the files you wrote "
                                  "and the check results.")
        else:
            messages[0] = Message("system", messages[0].text + "\n\nYou have tools to list, read and write files and run "
                                  "commands inside a workspace. Make the changes in the workspace files and run the tests; "
                                  "when done, reply with a short summary of what you changed and the test result.")
    act = getattr(fleet.telemetry, "set_activity", None)
    if act:
        act(task["id"], role=capability, model=None, status="running", detail=task.get("title") or task["prompt"][:80],
            objective_id=task.get("parent_id"))
    try:
        if runner is not None:
            result, rec = await loop.run_in_executor(
                None, lambda: fleet.router.complete_with_tools(
                    capability, messages, tools=runner.specs(), tool_executor=runner.call,
                    task_id=task["id"], task_class=task.get("task_class", "unspecified"),
                    parent_task_id=task.get("parent_id"), max_tokens=task.get("max_tokens"),
                    max_rounds=int(task.get("max_rounds", 12))))
        else:
            result, rec = await loop.run_in_executor(
                None, lambda: fleet.router.complete(
                    capability, messages, task_id=task["id"], task_class=task.get("task_class", "unspecified"),
                    parent_task_id=task.get("parent_id"), max_tokens=task.get("max_tokens")))
    except (BudgetExceeded, ProviderCreditExhausted) as e:
        if act: act(task["id"], role=capability, model=None, status="budget_blocked", detail=str(e)[:120])
        return {"status": "budget_blocked", "error": str(e), "_escalate": True}
    except NoEligibleCandidate as e:
        if act: act(task["id"], role=capability, model=None, status="failed", detail=str(e)[:120])
        return {"status": "failed", "error": str(e), "_escalate": True}
    except ProviderError as e:
        if act: act(task["id"], role=capability, model=None, status="failed", detail=str(e)[:120])
        return {"status": "failed", "error": f"provider error: {e}"}
    payload = {
        "status": "succeeded" if rec.final_status == "succeeded" else "failed", "capability": capability,
        "model": rec.model, "provider": rec.provider, "content": result.content, "input_tokens": rec.input_tokens,
        "cached_tokens": rec.cached_tokens, "output_tokens": rec.output_tokens, "cost_usd": rec.cost_usd,
        "latency_s": rec.latency_s, "tool_calls": rec.tool_calls, "rounds": rec.retries, "error": rec.error,
    }
    if act:
        act(task["id"], role=capability, model=rec.model, status=payload["status"], detail=f"{rec.provider}",
            tool_calls=rec.tool_calls, cost_usd=rec.cost_usd)
    if runner is not None:
        from mix_agents.tools import collect_evidence
        # A test-writing task may not change the code under test (measured: workers "fixed" the code to make their own
        # tests pass, were rejected repeatedly and escalated). Non-test edits since the pre-task checkpoint are discarded
        # BEFORE the tests run, so the evidence reflects the original code; failing tests then expose the bug.
        pre = await loop.run_in_executor(None, lambda: _guard_test_writing(runner.sb, task, {}))
        from mix_agents.departments import evidence_collector
        _fn = evidence_collector(task.get("evidence_kind") or "tests")
        if _fn is not None:
            ev = await loop.run_in_executor(None, lambda: _fn(runner.sb, task, fleet))
        else:
            ev = await loop.run_in_executor(None, lambda: collect_evidence(runner.sb, runner.stats))
        ev = _guard_test_writing(runner.sb, task, ev, reverted=pre.get("reverted_non_test_files", []))
        payload.update(ev, tool_errors=runner.stats.errors)
        rec.files_changed, rec.tests_executed, rec.tests_passed, rec.tests_failed = ev["files_changed"], ev["tests_executed"], ev["tests_passed"], ev["tests_failed"]
        fleet.telemetry.write(rec)
    return payload


class WorkerAgent(BaseAgent):
    """Runs one API-worker request for its capability through the budget-guarded router."""

    model_config = {"arbitrary_types_allowed": True}
    capability: str
    fleet: Any  # FleetContext

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        task = _task_from_state(ctx)
        payload = await execute_worker_task(self.fleet, self.capability, task)
        if payload.pop("_escalate", False):
            label = "BUDGET STOP" if payload["status"] == "budget_blocked" else "FAILED"
            yield _event(ctx, self.name, f"{label}: {payload.get('error')}", {"task_result": payload}, escalate=True)
            return
        yield _event(ctx, self.name, payload.get("content") or "", {"task_result": payload})


class ClaudeRoleAgent(BaseAgent):
    """Runs one subscription-runtime invocation (CEO / Manager / Senior)."""

    model_config = {"arbitrary_types_allowed": True}
    role: str
    fleet: Any  # FleetContext

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        task = _task_from_state(ctx)
        runtime = self.fleet.runtimes[self.role]
        rec = ExecutionRecord(task_id=task["id"], parent_task_id=task.get("parent_id"), agent_role=self.role,
                              capability=self.role, model=runtime.model, provider=getattr(runtime, "provider", "claude_code"),
                              task_class=task.get("task_class", "unspecified"), runtime_kind="subscription",
                              cost_source="subscription")
        act = getattr(self.fleet.telemetry, "set_activity", None)
        if not self.fleet.availability.available(runtime.name):
            status = self.fleet.store.runtime(runtime.name)
            if act: act(task["id"], role=self.role, model=runtime.model, status="waiting_runtime", detail=status.human(), objective_id=task.get("parent_id"))
            self.fleet.telemetry.write(rec.finish("escalated", error=status.human()))
            yield _event(ctx, self.name, status.human(),
                         {"task_result": {"status": "waiting_runtime", "runtime": runtime.name,
                                          "resets_at": status.unavailable_until, "message": status.human()}}, escalate=True)
            return
        if act: act(task["id"], role=self.role, model=runtime.model, status="running", detail=task.get("title") or task["prompt"][:80], objective_id=task.get("parent_id"))
        try:
            kw: dict = {}
            if task.get("sandbox") and getattr(runtime, "provider", "claude_code") == "codex":
                # Codex builder (owner's decision 2026-10-07: GPT-6.1 Sol implements backend tasks directly; the board reviews the
                # audited output). Codex brings its own shell and file tools; the sandbox is the confinement (workspace_write).
                runtime = runtime.for_sandbox(Path(task["sandbox"]))
                kw["allowed_tools"] = ["workspace_write"]
            elif task.get("sandbox"):
                from mix_agents.providers.claude_runtime import ClaudeRuntime as _CR
                runtime = _CR(runtime.role, model=runtime.model, cwd=Path(task["sandbox"]), query_fn=runtime._query,
                              allow_api_fallback=runtime.allow_api_fallback, permission_mode="acceptEdits",
                              max_turns=runtime.max_turns)
                kw["allowed_tools"] = task.get("claude_tools") or ["Read", "Edit", "Write", "Glob", "Grep", "Bash(pytest*)",
                                                                   "Bash(python -m pytest*)", "Bash(python3 -m pytest*)",
                                                                   "Bash(python -c*)", "Bash(python3 -c*)", "Bash(python *.py*)",
                                                                   "Bash(python3 *.py*)", "Bash(uv run pytest*)", "Bash(ls*)", "Bash(cat*)"]
            else:
                # No sandbox => reasoning only. Never inherit Claude Code's default tool set
                # (that would let a frontier model browse/edit our own working directory).
                kw["allowed_tools"] = list(task.get("allowed_tools") or [])
            if task.get("sandbox"):
                from mix_agents.tools import Sandbox as _Sb
                _checkpoint_before_task(_Sb(root=Path(task["sandbox"])), task)
            prompt = task["prompt"]
            if task.get("sandbox") and task.get("evidence_kind") == "backend" and getattr(runtime, "provider", "") == "codex":
                prompt += ("\n\nWork test-first in this repository: write the failing tests, implement, run `python -m pytest -q -p no:cacheprovider`, "
                           "and before finishing run the harness's own checks yourself: scan your Python files for string-built SQL, shell=True, "
                           "eval/exec, credential literals, wildcard CORS with credentials, debug mode, swallowed exceptions and blocking sleeps in "
                           "async code; export the OpenAPI document (`python -c \"from app.main import app; import json; print(json.dumps(app.openapi()))\"`) "
                           "and check every error you raise is documented. The harness re-runs pytest, the scan, Spectral and Schemathesis and attaches "
                           "the result as evidence; a material finding sends the task back.")
            if task.get("sandbox") and str(task.get("evidence_kind") or "").startswith(("checks:", "artifact:")) and getattr(runtime, "provider", "") == "codex":
                try:
                    from mix_agents.departments.common import load_spec
                    from mix_agents.departments import DEPARTMENTS_DIR
                    _spec = load_spec(DEPARTMENTS_DIR / str(task["evidence_kind"]).split(":", 1)[1])
                    if str(task["evidence_kind"]).startswith("checks:"):
                        tools = ", ".join(t_.get("name") or t_["argv"][0] for t_ in (_spec.get("tools") or []))
                        prompt += (f"\n\nWork test-first. After your change the harness runs pytest and these checks in the workspace: {tools or 'none'}; "
                                   "a failing non-advisory check or a material audit finding sends the task back. Run the same commands yourself before finishing.")
                    else:
                        art = _spec.get("artifacts") or {}
                        prompt += (f"\n\nThe harness verifies the artefacts: required files {art.get('required_files')}, required sections "
                                   f"{art.get('required_headings')}, no placeholders (TODO/TBD/lorem), local links resolve. Write complete documents.")
                except Exception as e:  # noqa: BLE001
                    prompt += f"\n\n(department spec unavailable: {e})"
            if task.get("sandbox") and task.get("evidence_kind") == "audit":
                from mix_agents import settings as _settings
                chk = _settings.ROOT / "scripts" / "design_check.py"
                prompt += (f"\n\nYou do not have the check_layout / check_tokens tools here; run the same checks from the shell before finishing:\n"
                           f"  python {chk} layout PAGE.html        (overflow, headline lines, tiny text, decorated lists at 390/834/1440)\n"
                           f"  python {chk} tokens FILE [FILE ...]   (colours, fonts, radii outside DESIGN.md)\n"
                           "Both must print PASS. The harness re-runs them plus an auditor and attaches the result as evidence.")
                kw["allowed_tools"] = list(kw.get("allowed_tools") or []) + [f"Bash(python {chk}*)", f"Bash(python3 {chk}*)"]
            from mix_agents.providers.guarded import guarded_run, timeout_policy
            tp = timeout_policy()
            res = await guarded_run(runtime, prompt, system_prompt=task.get("system"), log=print,
                                    timeout_s=tp.implementation_s if task.get("sandbox") else tp.reasoning_s, **kw)
        except RuntimeLimited as e:
            status = self.fleet.availability.mark_limited(runtime.name, resets_at=e.resets_at, limit_type=e.limit_type, reason=e.detail)
            if act: act(task["id"], role=self.role, model=runtime.model, status="waiting_runtime", detail=status.human())
            self.fleet.telemetry.write(rec.finish("escalated", error=status.human()))
            yield _event(ctx, self.name, status.human(),
                         {"task_result": {"status": "waiting_runtime", "runtime": runtime.name,
                                          "resets_at": e.resets_at, "message": status.human()},
                          "runtime_status": {runtime.name: status.human()}}, escalate=True)
            return
        except Exception as e:  # noqa: BLE001 - surfaced, never swallowed
            if act: act(task["id"], role=self.role, model=runtime.model, status="failed", detail=str(e)[:120])
            self.fleet.telemetry.write(rec.finish("failed", error=str(e)))
            yield _event(ctx, self.name, f"FAILED: {e}", {"task_result": {"status": "failed", "error": str(e)}}, escalate=True)
            return
        rec.input_tokens, rec.cached_tokens, rec.output_tokens = res.input_tokens, res.cached_tokens, res.output_tokens
        rec.cost_usd = None  # subscription: nominal cost is informational only
        rec.nominal_cost_usd = res.nominal_cost_usd
        result_payload = {"status": "succeeded", "role": self.role, "model": res.model, "content": res.text,
                          "session_id": res.session_id, "num_turns": res.num_turns, "nominal_cost_usd": res.nominal_cost_usd,
                          "rate_limit": res.rate_limit}
        if task.get("sandbox"):
            from mix_agents.tools import Sandbox, collect_evidence
            loop = asyncio.get_running_loop()
            sb = Sandbox(root=Path(task["sandbox"]))
            pre = await loop.run_in_executor(None, lambda: _guard_test_writing(sb, task, {}))
            from mix_agents.departments import evidence_collector
            _fn = evidence_collector(task.get("evidence_kind") or "tests")
            if _fn is not None:
                ev = await loop.run_in_executor(None, lambda: _fn(sb, task, self.fleet))
            else:
                ev = await loop.run_in_executor(None, lambda: collect_evidence(sb))
            ev = _guard_test_writing(sb, task, ev, reverted=pre.get("reverted_non_test_files", []))
            result_payload.update(ev)
            rec.files_changed, rec.tests_executed, rec.tests_passed, rec.tests_failed = ev["files_changed"], ev["tests_executed"], ev["tests_passed"], ev["tests_failed"]
        self.fleet.telemetry.write(rec.finish("succeeded"))
        if act: act(task["id"], role=self.role, model=res.model, status="succeeded", detail=f"{res.num_turns} turns", tool_calls=res.num_turns)
        yield _event(ctx, self.name, res.text, {"task_result": result_payload})


class FleetDirector(BaseAgent):
    """Root agent. Accepts a JSON task request, applies gates, dispatches to the right sub-agent.

    Request shape (text of the user message):
      {"title": "...", "required_role": "coding_worker|debug_worker|visual_worker|eval_worker|
                                         technical_ceo|technical_manager|senior_engineer",
       "task_class": "feature_coding", "prompt": "...", "system": "...", "requires_approval": false,
       "parent_id": null, "max_tokens": 2048, "allowed_tools": [...]}
    """

    model_config = {"arbitrary_types_allowed": True}
    fleet: Any  # FleetContext

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        text = "".join(p.text or "" for p in (ctx.user_content.parts if ctx.user_content else []))
        try:
            req = json.loads(text)
        except json.JSONDecodeError:
            req = {"title": text[:60], "required_role": "coding_worker", "task_class": "unspecified", "prompt": text}
        if "objective" in req:
            manager = next((a for a in self.sub_agents if a.name == "manager"), None)
            if manager is None:
                yield _event(ctx, self.name, "REJECTED: no manager runtime configured")
                return
            yield _event(ctx, self.name, f"OBJECTIVE -> manager: {req['objective'][:80]}", {"objective": req})
            async for ev in manager.run_async(ctx):
                yield ev
            return
        role = req.get("required_role", "coding_worker")
        if role not in all_worker_roles() + CLAUDE_ROLES + tuple(builder_roles(self.fleet)):
            yield _event(ctx, self.name, f"REJECTED: unknown required_role {role!r}")
            return
        task = Task(title=req.get("title", "untitled"), task_class=req.get("task_class", "unspecified"),
                    required_role=role, spec=req, parent_id=req.get("parent_id"))
        if req.get("id"):
            task.id = req["id"]
        if self.fleet.store.get(task.id) is None:
            self.fleet.store.add(task)

        approvals = ctx.session.state.get("approvals") or {}
        if req.get("requires_approval") and not approvals.get(task.id):
            task.status = "needs_approval"
            self.fleet.store.update(task)
            yield _event(ctx, self.name, f"APPROVAL REQUIRED for {task.id}: {task.title}. "
                         f"Set state approvals[{task.id!r}]=true and resend.",
                         {"task": {**req, "id": task.id}, "task_result": {"status": "needs_approval", "task_id": task.id}})
            return

        task.status, task.attempts = "running", task.attempts + 1
        self.fleet.store.update(task)
        state_task = {**req, "id": task.id, "parent_id": task.parent_id, "task_class": task.task_class}
        yield _event(ctx, self.name, f"DISPATCH {task.id} -> {role}", {"task": state_task})

        sub = next(a for a in self.sub_agents if a.name == agent_name(role))
        async for ev in sub.run_async(ctx):
            yield ev

        result = ctx.session.state.get("task_result") or {}
        task.status = result.get("status", "failed")
        task.result = result
        task.error = result.get("error") or result.get("message")
        task.blocked_on_runtime = result.get("runtime") if task.status == "waiting_runtime" else None
        self.fleet.store.update(task)
        yield _event(ctx, self.name, f"DONE {task.id} status={task.status}", {"last_task_id": task.id})


def _executor_agents(fleet: FleetContext) -> list[BaseAgent]:
    """Fresh instances each call: ADK allows one parent per agent instance."""
    subs: list[BaseAgent] = [WorkerAgent(name=agent_name(r), capability=r, fleet=fleet, description=f"API worker: {r}") for r in all_worker_roles()]
    subs += [ClaudeRoleAgent(name=r, role=r, fleet=fleet, description=f"Claude Code subscription runtime: {r}")
             for r in CLAUDE_ROLES if r in fleet.runtimes]
    subs += [ClaudeRoleAgent(name=r, role=r, fleet=fleet, description=f"Codex subscription builder: {r}")
             for r in builder_roles(fleet)]
    return subs


def builder_roles(fleet: FleetContext) -> list[str]:
    """Subscription runtimes that implement tasks in a sandbox (capabilities.yaml `runtimes.<role>.builder: true`), e.g. codex_builder."""
    return [r for r, rt in fleet.runtimes.items() if getattr(rt, "builder", False) and r not in CLAUDE_ROLES]


def build_fleet_director(fleet: FleetContext, name: str = "fleet_director", policy: Any = None) -> FleetDirector:
    subs = _executor_agents(fleet)
    if policy is not None and policy.runtime_role in fleet.runtimes:
        from mix_agents.agents.manager import ManagerAgent
        subs.append(ManagerAgent(name="manager", fleet=fleet, policy=policy, sub_agents=_executor_agents(fleet),
                                 description="Technical Manager loop: decompose, dispatch, review, retry, escalate"))
    return FleetDirector(name=name, fleet=fleet, sub_agents=subs,
                         description="Deterministic fleet control plane: gates, availability, dispatch")
