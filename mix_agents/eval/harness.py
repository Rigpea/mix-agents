"""Evaluation harness (Phase 10): real tasks, hidden tests, measured scores.

Each task gives the worker a sandbox with setup files and a prompt; the
worker edits files with its tools; then HIDDEN tests (never shown to the
worker) run in the sandbox. score = passed / total. Results are written to
the telemetry store with source="eval" so adaptive routing ranks on them,
and failures become lessons for future prompts. Everything is measured.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from mix_agents.agents.prompts import ROLE_PROMPTS
from mix_agents.budgets import BudgetExceeded
from mix_agents.providers import Message
from mix_agents.providers.base import ProviderError
from mix_agents.routing import Candidate, NoEligibleCandidate
from mix_agents.telemetry import ExecutionRecord
from mix_agents.tools import Sandbox, ToolRunner


@dataclass
class EvalTask:
    id: str
    capability: str
    task_class: str
    prompt: str
    hidden_tests: str                      # pytest file content, written after the worker finishes
    setup_files: dict[str, str] = field(default_factory=dict)
    max_rounds: int = 10
    max_tokens: int = 2048
    test_timeout_s: int = 60                # a hung hidden-test run (e.g. infinite loop) counts as failure


@dataclass
class EvalResult:
    task_id: str
    model: str
    score: float
    passed: int
    failed: int
    cost_usd: float | None
    latency_s: float
    tool_calls: int
    status: str                           # succeeded | failed | error | budget_blocked
    error: str | None = None
    failing_tests: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def load_tasks(path: Path, capability: str | None = None) -> list[EvalTask]:
    tasks = []
    for f in sorted(Path(path).glob("*.yaml")):
        d = yaml.safe_load(f.read_text())
        t = EvalTask(**d)
        if capability is None or t.capability == capability:
            tasks.append(t)
    return tasks


_FAIL_RE = re.compile(r"^(?:FAILED|ERROR) (\S+)", re.M)


def _run_hidden_tests(sb: Sandbox, test_src: str, name: str, timeout_s: int = 60) -> tuple[int, int, list[str], str]:
    (sb.root / name).write_text(test_src)
    try:
        r = subprocess.run(["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE", name], cwd=sb.root,
                           env=sb.clean_env(), capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired as e:
        partial = ((e.stdout or b"") if isinstance(e.stdout, bytes) else (e.stdout or "").encode()).decode(errors="replace")
        return 0, 1, ["timeout"], f"hidden tests timed out after {timeout_s}s (hang / infinite loop)\n{partial[-800:]}"
    out = r.stdout + r.stderr
    passed = sum(int(m) for m in re.findall(r"(\d+) passed", out))
    failed = sum(int(m) for m in re.findall(r"(\d+) failed", out)) + sum(int(m) for m in re.findall(r"(\d+) error", out))
    fails = [m.split("::")[-1] for m in _FAIL_RE.findall(out)]
    if passed + failed == 0:  # collection error etc.: count as all failed
        failed = 1
    return passed, failed, fails, out[-1500:]


def run_task(router, task: EvalTask, candidate: Candidate, telemetry, *, pass_threshold: float = 1.0,
             suite_id: str | None = None) -> EvalResult:
    sb = Sandbox.temp(prefix=f"mix-eval-{task.id}-")
    suite_id = suite_id or f"eval-{time.strftime('%Y%m%d')}"
    run_id = f"eval-{task.id}-{uuid.uuid4().hex[:6]}"
    try:
        for rel, content in task.setup_files.items():
            p = sb.resolve(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
        tr = ToolRunner(sb)
        system = ROLE_PROMPTS.get(task.capability, "You are a software engineer.") + (
            "\n\nYou have tools to list, read and write files and run commands inside a workspace. Implement the task in the "
            "workspace files and run your own tests; when done, reply with a one-line summary.")
        t0 = time.monotonic()
        try:
            result, rec = router.complete_with_tools(
                task.capability, [Message("system", system), Message("user", task.prompt)], tools=tr.specs(), tool_executor=tr.call,
                task_id=run_id, task_class=task.task_class, parent_task_id=suite_id, max_tokens=task.max_tokens,
                max_rounds=task.max_rounds, forced=candidate, source="eval")
        except BudgetExceeded as e:
            return EvalResult(task.id, candidate.model, 0.0, 0, 0, None, time.monotonic() - t0, tr.stats.tool_calls, "budget_blocked", str(e))
        except (ProviderError, NoEligibleCandidate) as e:
            rec = ExecutionRecord(task_id=run_id, parent_task_id=suite_id, agent_role=task.capability, capability=task.capability,
                                  model=candidate.model, provider=candidate.provider, task_class=task.task_class, source="eval", score=0.0)
            telemetry.write(rec.finish("failed", error=str(e)))
            return EvalResult(task.id, candidate.model, 0.0, 0, 0, None, time.monotonic() - t0, tr.stats.tool_calls, "error", str(e))
        passed, failed, fails, out = _run_hidden_tests(sb, task.hidden_tests, f"test_hidden_{task.id}.py", task.test_timeout_s)
        score = passed / (passed + failed) if (passed + failed) else 0.0
        status = "succeeded" if score >= pass_threshold else "failed"
        rec.score, rec.tests_executed, rec.tests_passed, rec.tests_failed = score, passed + failed, passed, failed
        rec.files_changed = sorted(tr.stats.files_changed)
        rec.final_status = status
        rec.error = None if status == "succeeded" else f"hidden tests failed: {', '.join(fails[:5]) or 'see output'}"
        telemetry.write(rec)
        if status != "succeeded" and hasattr(telemetry, "add_lesson"):
            if tr.stats.tool_calls == 0:
                lesson = ("Answering in prose does not change the workspace: you must create or edit files with write_file "
                          "and run the tests with run_command before finishing")
            elif fails == ["timeout"]:
                lesson = (f"[{task.id}] your change left the code hanging (tests timed out): check loop termination and "
                          f"boundary updates, then run the tests before finishing")
            else:
                lesson = (f"[{task.id}] hidden tests failed ({', '.join(fails[:3])}): cover the edge cases named in the task "
                          f"(empty input, boundaries, invalid input) and run the tests before finishing")
            telemetry.add_lesson(task.capability, task.task_class, lesson, origin=f"eval:{candidate.model}")
        return EvalResult(task.id, candidate.model, score, passed, failed, rec.cost_usd, rec.latency_s or 0.0, rec.tool_calls, status,
                          rec.error, fails)
    finally:
        sb.remove()


def run_suite(router, tasks: list[EvalTask], models: list[str], telemetry, *, key_env: str = "OPENROUTER_KEY_EVAL",
              pass_threshold: float = 1.0, results_path: Path | None = None, log=print) -> list[EvalResult]:
    suite_id = f"eval-{time.strftime('%Y%m%d-%H%M%S')}"
    out: list[EvalResult] = []
    for model in models:
        cand = Candidate(model=model, key_env=key_env)
        for task in tasks:
            r = run_task(router, task, cand, telemetry, pass_threshold=pass_threshold, suite_id=suite_id)
            out.append(r)
            log(f"{model:34s} {task.id:22s} {r.status:14s} score={r.score:.2f} ({r.passed}/{r.passed + r.failed}) "
                f"cost=${(r.cost_usd or 0):.5f} {r.latency_s:.1f}s tools={r.tool_calls}")
            if r.status == "budget_blocked":
                log("budget stop; ending suite"); return out
            if results_path:
                results_path.parent.mkdir(parents=True, exist_ok=True)
                with results_path.open("a") as f:
                    f.write(json.dumps({"suite": suite_id, "ts": time.time(), **r.as_dict()}) + "\n")
    return out
