"""Entry point: a prompt loop that routes each prompt to the cheapest layer that can handle it.

Cost tiers per prompt (cheapest first):
  1. front desk   - a cheap API model (config: front_desk) answers questions, reads the repo
                    read-only when one is attached, and decides whether the prompt is a BUILD request
  2. manager      - Claude Opus (subscription) plans/reviews only when a build objective is opened
  3. workers      - cheap API models do the implementation inside the sandbox
  4. CEO (Fable)  - only on policy-gated escalation
Every prompt ends with a receipt computed from the telemetry rows it produced: calls, tokens and
API cost per LLM, subscription usage shown as nominal (not billed), and which LLMs ran.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents.agents.manager import parse_json_block
from mix_agents.budgets import BudgetExceeded
from mix_agents.providers import Message
from mix_agents.providers.claude_runtime import RuntimeLimited
from mix_agents.providers.base import ProviderError
from mix_agents.routing import NoEligibleCandidate
from mix_agents.tools import Sandbox, ToolRunner

FRONT_DESK_SYSTEM = """You are the front desk of an AI software-development organization. Be accurate and brief.
You can answer questions directly (including about the attached repository, using list_files/read_file when present).
Expensive planning and implementation are done by other agents only when the user asks for work to be done.
Always answer with ONLY a JSON object:
{"kind": "answer" | "build",
 "answer": "your reply to the user (for kind=answer), or a one-line acknowledgement (for kind=build)",
 "objective": "for kind=build: a precise, self-contained objective for the engineering manager, including acceptance criteria",
 "size": "small | medium | large  (small = one file / minutes; medium = a feature; large = multi-module work)",
 "department": "for kind=build: one of __DEPARTMENTS__",
 "task_class": "for kind=answer: explanation | design | maths_reasoning | status | other",
 "needs_approval": false}
Use kind=build ONLY when the user asks to create, change, fix, implement, refactor or test something in a project.
Questions, explanations, status checks and advice are kind=answer."""
DESIGN_NEEDS_BRIEF = ("This is a design build, but the repository has no DESIGN.md yet. Run the design interview first so the workers have a "
                      "brief to build from:\n  uv run python scripts/fleet.py design --repo {repo}\nthen ask again.")


@dataclass
class Receipt:
    prompt: str
    kind: str
    started_at: float
    ended_at: float = 0.0
    lines: list[dict] = field(default_factory=list)      # per (runtime_kind, role, model)
    api_cost_usd: float = 0.0
    nominal_subscription_usd: float = 0.0
    models_ran: list[str] = field(default_factory=list)
    status: str = "ok"
    objective_result: dict | None = None

    def render(self) -> str:
        dur = self.ended_at - self.started_at
        out = [f"--- receipt ({self.kind}, {dur:.1f}s) ---",
               f"{'runtime':12s} {'role':18s} {'model':32s} {'calls':>5s} {'in':>7s} {'cached':>7s} {'out':>6s} {'cost':>12s}"]
        for l in self.lines:
            if l["runtime_kind"] == "board":
                cost = "agreement: " + ", ".join(l.get("outcomes") or [])
            else:
                cost = f"${l['cost_usd']:.5f}" if l["runtime_kind"] == "api" else f"sub (~${l['nominal_usd']:.4f})"
            out.append(f"{l['runtime_kind']:12s} {l['role']:18s} {l['model'][:32]:32s} {l['calls']:>5d} {l['input_tokens']:>7d} {l['cached_tokens']:>7d} {l['output_tokens']:>6d} {cost:>12s}")
        out.append(f"API cost this prompt: ${self.api_cost_usd:.5f}   subscription usage (nominal, not billed): ${self.nominal_subscription_usd:.4f}")
        out.append(f"LLMs that ran: {', '.join(self.models_ran) or 'none'}")
        return "\n".join(out)


def _department_line() -> str:
    from mix_agents.departments import department_descriptions
    d = department_descriptions()
    return " | ".join(d) + "  (" + "; ".join(f"{k} = {v}" for k, v in d.items()) + ")"


class ChatSession:
    def __init__(self, fleet, policy, *, repo: Path | None = None, runner: InMemoryRunner | None = None,
                 director=None, history_turns: int = 6, log=print):
        self.fleet, self.policy, self.repo = fleet, policy, Path(repo).resolve() if repo else None
        if director is None:
            from mix_agents.orchestrator.agents import build_fleet_director
            director = build_fleet_director(fleet, policy=policy)
        self.runner = runner or InMemoryRunner(agent=director, app_name="mix_chat")
        self.history: list[Message] = []
        self.history_turns = history_turns
        self.log = log
        self._prompt_no = 0

    # ---- accounting ----------------------------------------------------------------------------
    def _last_row_id(self) -> int:
        r = self.fleet.telemetry._rows("SELECT COALESCE(MAX(id),0) AS m FROM executions")
        return int(r[0]["m"]) if r else 0

    def _receipt(self, prompt: str, kind: str, started: float, since_id: int, ids: tuple[str, ...] = ()) -> Receipt:
        rows = self.fleet.telemetry._rows("SELECT * FROM executions WHERE id > ? ORDER BY id", (since_id,))
        if ids:
            # benchmarks or other sessions may be writing to the same store concurrently: keep only this prompt's rows
            own = tuple(i for i in ids if i)
            rows = [r for r in rows if any(str(r.get("task_id") or "").startswith(i) or str(r.get("parent_task_id") or "").startswith(i) for i in own)]
        with_rounds = {(r["task_id"], r["agent_role"]) for r in rows if r.get("source") == "round"}
        agg: dict[tuple, dict] = {}
        for r in rows:
            # avoid double counting: a tool-loop aggregate row duplicates its own rounds (same task id AND same role)
            if r.get("source") != "round" and (r["task_id"], r["agent_role"]) in with_rounds and r["runtime_kind"] == "api":
                continue
            k = (r["runtime_kind"], r["agent_role"], r["model"])
            a = agg.setdefault(k, {"runtime_kind": k[0], "role": k[1], "model": k[2], "calls": 0, "input_tokens": 0,
                                   "cached_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "nominal_usd": 0.0})
            a["calls"] += 1
            a["input_tokens"] += r["input_tokens"] or 0; a["cached_tokens"] += r["cached_tokens"] or 0; a["output_tokens"] += r["output_tokens"] or 0
            a["cost_usd"] += r["cost_usd"] or 0.0; a["nominal_usd"] += r.get("nominal_cost_usd") or 0.0
            if r["runtime_kind"] == "board":
                a.setdefault("outcomes", []).append(f"{r.get('task_class')}={r.get('manager_verdict')}")
        rc = Receipt(prompt=prompt, kind=kind, started_at=started, ended_at=time.time(), lines=list(agg.values()))
        rc.api_cost_usd = sum(l["cost_usd"] for l in rc.lines)
        rc.nominal_subscription_usd = sum(l["nominal_usd"] for l in rc.lines if l["runtime_kind"] == "subscription")
        rc.models_ran = sorted({l["model"] for l in rc.lines if l["runtime_kind"] != "board"})
        return rc

    # ---- front desk ------------------------------------------------------------------------------
    def _frontier_answer(self, prompt: str, prompt_id: str, task_class: str) -> dict | None:
        """Learned policy: answer classes where the cheap path measurably fails go to Opus (tool-less, subscription)."""
        try:
            from mix_agents.bench.learn import learned_policy
            tier = (learned_policy().get("task_classes") or {}).get(task_class, {}).get("answer_tier")
        except Exception:  # noqa: BLE001
            tier = None
        if tier != "frontier" or "technical_manager" not in self.fleet.runtimes:
            return None
        from mix_agents.telemetry import ExecutionRecord
        rt = self.fleet.runtimes["technical_manager"]
        rec = ExecutionRecord(task_id=prompt_id, agent_role="technical_manager", capability="answer:frontier", model=rt.model, provider="claude_code",
                              task_class=task_class, runtime_kind="subscription", cost_source="subscription")
        from mix_agents.providers.guarded import guarded_run
        res = asyncio.run(guarded_run(rt, prompt, system_prompt="Answer the user's question accurately and concisely.", allowed_tools=[], log=self.log))
        rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
        self.fleet.telemetry.write(rec.finish("succeeded"))
        return {"kind": "answer", "answer": res.text, "tier": "frontier"}

    def _front_desk(self, prompt: str, prompt_id: str) -> dict:
        messages = [Message("system", FRONT_DESK_SYSTEM.replace("__DEPARTMENTS__", _department_line()) + (f"\n\nAttached repository root: {self.repo}" if self.repo else ""))]
        messages += self.history[-2 * self.history_turns:]
        messages.append(Message("user", prompt))
        if self.repo:
            sb = Sandbox(root=self.repo)
            tr = ToolRunner(sb, allowed={"list_files", "read_file"})
            result, _ = self.fleet.router.complete_with_tools("front_desk", messages, tools=tr.specs(), tool_executor=tr.call,
                                                              task_id=prompt_id, task_class="front_desk", max_rounds=6)
        else:
            result, _ = self.fleet.router.complete("front_desk", messages, task_id=prompt_id, task_class="front_desk")
        try:
            d = parse_json_block(result.content or "")
        except ValueError:
            d = {"kind": "answer", "answer": result.content or ""}
        d.setdefault("kind", "answer")
        if d["kind"] == "answer":
            tc = d.get("task_class") or ("design" if "design" in prompt.lower() else "explanation")
            fa = self._frontier_answer(prompt, prompt_id, tc)
            if fa:
                return fa
            if tc == "maths_reasoning":
                # quantitative question: compute it in a scratch sandbox instead of trusting a guessed number
                from mix_agents.tools import answer_with_compute
                text, _ = answer_with_compute(self.fleet.router, prompt, task_id=prompt_id, task_class=tc)
                if text.strip():
                    d["answer"] = text
            elif tc in ("explanation", "design"):
                # the JSON front-desk call classifies; the answer itself comes from a full "answer fully" call (measured: the
                # terse persona lost rubric items), then a cheap verification pass fixes material errors in one revision
                from mix_agents.agents.prompts import ANSWER_SYSTEM
                from mix_agents.entry.verify import verify_and_revise
                try:
                    if self.repo:
                        # A question about the attached repository must be answered from its files, not from general knowledge
                        # (measured 2026-10-07: the tool-less "answer fully" call told the user to grep the file themselves).
                        sb = Sandbox(root=self.repo)
                        tr = ToolRunner(sb, allowed={"list_files", "read_file"})
                        sys_full = (ANSWER_SYSTEM + f"\n\nThe user's repository is attached at {self.repo} and you have read-only tools: when the "
                                    "question names a file, function or behaviour of this code, read the relevant files first and answer from "
                                    "them (quote the exact checks, names and error types). Never tell the user to look it up themselves.")
                        full, _ = self.fleet.router.complete_with_tools("front_desk", [Message("system", sys_full), Message("user", prompt)],
                                                                        tools=tr.specs(), tool_executor=tr.call, task_id=prompt_id, task_class=tc, max_rounds=8)
                    else:
                        full, _ = self.fleet.router.complete("front_desk", [Message("system", ANSWER_SYSTEM), Message("user", prompt)],
                                                             task_id=prompt_id, task_class=tc)
                    if (full.content or "").strip():
                        d["answer"] = full.content
                except (NoEligibleCandidate, ProviderError):
                    pass
                if (d.get("answer") or "").strip():
                    d["answer"], d["verify"] = verify_and_revise(self.fleet.router, prompt, d["answer"], task_id=prompt_id, task_class=tc)
            if (d.get("answer") or "").strip():
                d["answer"], ag = self._board_check(prompt, d["answer"], prompt_id)
                if ag is not None:
                    d["board"] = ag.human()
        return d

    def _board_check(self, question: str, draft: str, prompt_id: str):
        """Owner's direction 2026-10-07 (scope: all): both managers (Claude + Codex) check every answer. Needs the full board;
        with one vendor available the verified cheap answer stands (the point of the check is the second model family)."""
        from mix_agents.agents.board import Board, runtime_call
        from mix_agents.departments import load_department
        dept = load_department("engineering")
        board = Board(self.fleet, self.policy.consensus, dept, runtime_call(self.fleet, dept))
        context = None
        if self.repo:
            from mix_agents.agents.manager import _named_files
            files = _named_files(Sandbox(root=self.repo), {"prompt": question + "\n" + draft}, max_files=4, max_chars=6000)
            if files:
                context = "".join(f"--- {name} ---\n{body}\n" for name, body in files.items())
        try:
            return asyncio.run(board.check_answer(question, draft, task_id=f"{prompt_id}-board", context=context))
        except RuntimeLimited:
            return draft, None
        except Exception as e:  # noqa: BLE001 - the check never loses the answer
            self.log(f"  board check failed: {e}")
            return draft, None

    # ---- objective with live status --------------------------------------------------------------
    async def _run_objective(self, objective: str, needs_approval: bool, profile: str | None = None, department: str | None = None) -> dict:
        req: dict[str, Any] = {"objective": objective}
        if profile in ("small", "medium", "large"):
            req["profile"] = profile
        from mix_agents.departments import department_names
        if department in department_names():
            req["department"] = department
        if self.repo:
            req["repo"] = str(self.repo)
        else:
            req["sandbox_temp"] = True
        s = await self.runner.session_service.create_session(app_name=self.runner.app_name, user_id="chat")
        stop = threading.Event()
        seen: dict[str, str] = {}

        def scan():
            for a in reversed(self.fleet.telemetry.activities(since_s=600)):
                key = a["task_id"]
                if seen.get(key) != a["status"]:
                    seen[key] = a["status"]
                    self.log(f"  [{a['status']:14s}] {a['role']:18s} {a['model'] or '…':30s} {a['detail'][:60]}")

        def watch():
            while not stop.is_set():
                scan()
                stop.wait(1.0)

        t = threading.Thread(target=watch, daemon=True); t.start()
        try:
            async for ev in self.runner.run_async(user_id="chat", session_id=s.id,
                                                  new_message=types.Content(role="user", parts=[types.Part(text=json.dumps(req))])):
                for p in (ev.content.parts if ev.content else []):
                    if p.text and ev.author == "manager" and p.text.startswith(("PLAN", "REVIEW", "OBJECTIVE", "STOP")):
                        self.log(f"  manager: {p.text[:110]}")
        finally:
            stop.set(); t.join(timeout=2)
            scan()  # final pass so terminal states are always reported
        s = await self.runner.session_service.get_session(app_name=self.runner.app_name, user_id="chat", session_id=s.id)
        return s.state.get("objective_result") or {}

    # ---- one prompt --------------------------------------------------------------------------------
    def handle(self, prompt: str) -> tuple[str, Receipt]:
        self._prompt_no += 1
        pid = f"chat-{int(time.time())}-{self._prompt_no}"
        started, since = time.time(), self._last_row_id()
        try:
            fd = self._front_desk(prompt, pid)
        except (BudgetExceeded, ProviderError, NoEligibleCandidate) as e:
            rc = self._receipt(prompt, "error", started, since, ids=(pid,)); rc.status = "error"
            return f"front desk unavailable: {e}", rc
        kind = fd.get("kind", "answer")
        if kind != "build" or not fd.get("objective"):
            reply = fd.get("answer", "")
            if fd.get("board"):
                self.log(f"  board: {fd['board']}")
            self.history += [Message("user", prompt), Message("assistant", reply)]
            return reply, self._receipt(prompt, "answer", started, since, ids=(pid,))
        from mix_agents.departments import department_names
        department = fd.get("department") if fd.get("department") in department_names() else "engineering"
        if department == "design" and (not self.repo or not (Path(self.repo) / "DESIGN.md").exists()):
            reply = DESIGN_NEEDS_BRIEF.format(repo=self.repo or "/path/to/project")
            self.history += [Message("user", prompt), Message("assistant", reply)]
            return reply, self._receipt(prompt, "answer", started, since)
        self.log(f"  front desk: opening {department} objective -> {fd['objective'][:100]}")
        result = asyncio.run(self._run_objective(fd["objective"], bool(fd.get("needs_approval")), fd.get("size"), department))
        status = result.get("status", "failed")
        parts = [f"{fd.get('answer', '')}".strip(), f"Objective {status}."]
        for k, v in (result.get("tasks") or {}).items():
            parts.append(f"  {k}: {v.get('status')} by {v.get('role')} in {v.get('attempts')} attempt(s)")
        if result.get("files_changed"):
            parts.append(f"  files changed: {', '.join(result['files_changed'])}" + (f" (branch {result['branch']})" if result.get("branch") else ""))
        if result.get("message"):
            parts.append(f"  {result['message']}")
        if result.get("board"):
            parts.append("  board: " + "; ".join(result["board"]))
        if status not in ("succeeded",) and result.get("objective_id"):
            parts.append(f"  resume later with: fleet.py objective \"...\" --resume {result['objective_id']}")
        reply = "\n".join(p for p in parts if p)
        self.history += [Message("user", prompt), Message("assistant", reply[:800])]
        rc = self._receipt(prompt, "build", started, since, ids=(pid, result.get("objective_id") or ""))
        rc.objective_result, rc.status = result, status
        return reply, rc
