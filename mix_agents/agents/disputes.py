"""Disputes: when the two board seats still disagree after reconsidering, they settle it by experiment, not by argument.

Owner's direction 2026-10-07: "take the disagreement and make them work towards a resolution through small proof-based
examples and a judge ... follow strict hypothesis-based testing like scientists do and keep track of procedure, experiments,
results and what output resolved the argument".

Protocol (one dispute = one evaluate decision that split):
  1. Hypotheses. Each seat turns its verdict into ONE falsifiable claim about the work under review and writes a small pytest
     file that would pass if its claim holds (prediction stated up front). The seat may not change the code under test.
  2. Design review. The judge (the tie-breaker chair, Fable; else any chair) checks both experiments: do they test the stated
     claims, are they fair, are the predictions decisive, do they leave the workspace untouched? The judge may amend code or
     reject an experiment with a reason.
  3. Run. The harness writes each experiment under `_dispute/` in the sandbox, runs it with the project's pytest, captures the
     raw output and the counts, and removes `_dispute/` again (the workspace is unchanged afterwards).
  4. Conclusion. The judge reads predictions against results and states which claim the evidence supports, then gives the
     final verdict for the attempt. Inconclusive experiments fall back to the chairs' arbitration.
  5. Record. Everything above is written as one JSON line to state/local/disputes.jsonl (`fleet.py disputes`), and the board's
     decision log carries outcome `resolved_by_experiment` with the dispute id.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mix_agents import settings

DEFAULT_PATH = settings.STATE_DIR / "disputes.jsonl"
DISPUTE_DIR = "_dispute"
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_]{1,60}$")


def default_path() -> Path:
    import os
    return Path(os.environ["MIX_DISPUTES_PATH"]) if os.environ.get("MIX_DISPUTES_PATH") else DEFAULT_PATH


# ---- record -----------------------------------------------------------------------------------------------------------
@dataclass
class Hypothesis:
    role: str
    claim: str                      # falsifiable statement about the work under review
    prediction: str                 # "the experiment passes" / "fails", stated before running
    expected: str                   # pass | fail  (what the author predicts pytest reports for its own experiment)
    test_name: str                  # file name under _dispute/, e.g. test_h_codex_manager.py
    code: str                       # pytest source
    rationale: str = ""


@dataclass
class ExperimentResult:
    role: str
    test_name: str
    ran: bool
    passed: int = 0
    failed: int = 0
    exit_text: str = ""             # raw output tail
    outcome: str = ""               # pass | fail | error | skipped(not run)
    matched_prediction: bool | None = None


@dataclass
class DisputeRecord:
    id: str
    stage: str
    objective_id: str | None
    task_id: str
    question: dict                  # what was disputed: the two verdicts and the subject
    hypotheses: dict[str, dict] = field(default_factory=dict)    # role -> Hypothesis as dict
    procedure: dict = field(default_factory=dict)                # judge's design review, run command, amendments
    experiments: list[dict] = field(default_factory=list)        # ExperimentResult as dicts
    conclusion: dict = field(default_factory=dict)               # judge: supported, reasoning
    resolution: dict = field(default_factory=dict)               # final verdict, outcome, what resolved the argument
    ts: float = field(default_factory=time.time)
    duration_s: float = 0.0

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("id", "ts", "duration_s", "stage", "objective_id", "task_id", "question", "hypotheses",
                                               "procedure", "experiments", "conclusion", "resolution")}


class DisputeLog:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else default_path()
        self._lock = threading.Lock()

    def write(self, rec: DisputeRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec.as_dict(), sort_keys=True, default=str) + "\n")

    def read(self, last: int = 10, *, objective_id: str | None = None) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if objective_id and d.get("objective_id") != objective_id:
                continue
            out.append(d)
        return out[-last:]


def describe(d: dict) -> str:
    """Lab-notebook rendering of one dispute."""
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(d.get("ts", 0)))
    q = d.get("question") or {}
    lines = [f"{when}  dispute {d['id']}  {d['stage']}  obj={d.get('objective_id') or '-'}  task={d.get('task_id')}  ({d.get('duration_s', 0):.0f}s)",
             f"  QUESTION   {str(q.get('subject', ''))[:160]}"]
    for role, v in (q.get("verdicts") or {}).items():
        lines.append(f"             {role}: {v.get('verdict')} ({v.get('score')}) {str(v.get('feedback', ''))[:140]}")
    lines.append("  HYPOTHESES")
    for role, h in (d.get("hypotheses") or {}).items():
        lines.append(f"    {role}: {h.get('claim', '')[:220]}")
        lines.append(f"      prediction: {h.get('prediction', '')[:160]}  (expects pytest: {h.get('expected')})  file: {h.get('test_name')}")
    pr = d.get("procedure") or {}
    lines.append(f"  PROCEDURE  judge={pr.get('judge')}  design_review: " + "; ".join(f"{r}: {'valid' if v.get('valid') else 'rejected: ' + str(v.get('reason', ''))[:100]}"
                                                                                    for r, v in (pr.get("design_review") or {}).items()))
    if pr.get("run_command"):
        lines.append(f"             run: {pr['run_command']}")
    lines.append("  EXPERIMENTS")
    for e in d.get("experiments") or []:
        lines.append(f"    {e.get('role')}: {e.get('test_name')} -> {e.get('outcome')} (passed={e.get('passed')} failed={e.get('failed')}) "
                     f"prediction {'held' if e.get('matched_prediction') else 'FAILED' if e.get('matched_prediction') is False else 'n/a'}")
    c = d.get("conclusion") or {}
    lines.append(f"  CONCLUSION supported={c.get('supported')}  {str(c.get('reasoning', ''))[:300]}")
    r = d.get("resolution") or {}
    lines.append(f"  RESOLUTION outcome={r.get('outcome')} verdict={(r.get('verdict') or {}).get('verdict')} score={(r.get('verdict') or {}).get('score')}")
    if r.get("resolved_argument"):
        lines.append(f"             {str(r['resolved_argument'])[:300]}")
    return "\n".join(lines)


# ---- prompts -------------------------------------------------------------------------------------------------------------
def hypothesis_prompt(review_prompt: str, own: dict, other: dict, context_files: dict[str, str] | None) -> str:
    ctx = "".join(f"--- {n} ---\n{b}\n" for n, b in (context_files or {}).items())
    return (review_prompt + "\n\n=== DISPUTE ===\nYou and the other manager (a different model family) disagree after reconsidering:\n"
            f"Your verdict: {json.dumps(own)}\nTheir verdict: {json.dumps(other)}\n\n"
            + (f"Current workspace files you may rely on:\n{ctx}\n" if ctx else "")
            + "Settle this like a scientist, not by argument. State ONE falsifiable claim about the work under review that, if true, "
            "supports your verdict and contradicts theirs, and write ONE small pytest file that tests exactly that claim against the "
            "code as it is in the workspace (import it; do not copy or re-implement it; do not modify any file). State your prediction "
            "before it runs: whether pytest will report your test as pass or fail if your claim is true. Keep it minimal: one or two "
            "test functions, deterministic, no network, no sleeps, under 60 lines.\n"
            "Answer with ONLY a JSON object: {\"claim\": \"...\", \"prediction\": \"...\", \"expected\": \"pass\" | \"fail\", "
            "\"test_name\": \"test_<short_snake_case>.py\", \"code\": \"<pytest source>\", \"rationale\": \"<= 60 words\"}")


def judge_design_prompt(subject: str, hyps: dict[str, Hypothesis], context_files: dict[str, str] | None) -> str:
    ctx = "".join(f"--- {n} ---\n{b}\n" for n, b in (context_files or {}).items())
    exps = "\n\n".join(f"[{h.role}] claim: {h.claim}\nprediction: {h.prediction} (expects {h.expected})\nfile {h.test_name}:\n{h.code}" for h in hyps.values())
    return (f"Work under review:\n{subject}\n\n" + (f"Workspace files:\n{ctx}\n" if ctx else "")
            + f"Two managers disagree and each proposes an experiment:\n\n{exps}\n\n"
            "You are the judge. For each experiment decide: does the test actually test the stated claim; is it fair to the other "
            "side (not testing something nobody disputes); is the prediction decisive (a pass or fail would actually settle the claim); "
            "does it leave the workspace untouched and avoid re-implementing the code under test? You may amend an experiment's code "
            "minimally to make it a fair test (keep the author's claim). Reject an experiment only with a concrete reason.\n"
            "Answer with ONLY a JSON object: {\"<role>\": {\"valid\": true | false, \"reason\": \"...\", \"amended_code\": \"<full pytest source, only if changed>\"}, ...}")


def judge_results_prompt(subject: str, hyps: dict[str, Hypothesis], results: list[ExperimentResult], own_verdicts: dict[str, dict]) -> str:
    rs = "\n\n".join(f"[{r.role}] {r.test_name}: outcome={r.outcome} passed={r.passed} failed={r.failed}\n"
                     f"claim: {hyps[r.role].claim}\nprediction: {hyps[r.role].prediction} (expected {hyps[r.role].expected})\n"
                     f"prediction {'held' if r.matched_prediction else 'did not hold'}\noutput tail:\n{r.exit_text[-1500:]}" for r in results if r.role in hyps)
    return (f"Work under review:\n{subject}\n\nThe managers' verdicts:\n{json.dumps(own_verdicts)}\n\nExperiments and raw results:\n\n{rs}\n\n"
            "You are the judge. Decide strictly from the results: which claim did the evidence support (A side = first role listed, B = "
            "second, 'neither' if inconclusive, 'both' if both claims held and they are compatible)? Then give the final verdict for the "
            "attempt in the review's JSON format, consistent with the evidence. State in one or two sentences what output resolved the argument.\n"
            "Answer with ONLY a JSON object: {\"supported\": \"<role> | neither | both\", \"reasoning\": \"...\", \"resolved_argument\": \"...\", "
            "\"verdict\": {\"verdict\": accept|retry|reassign|escalate, \"score\": 0..1, \"feedback\": \"...\", \"escalation_reason\": null, \"new_tasks\": []}}")


# ---- experiments ---------------------------------------------------------------------------------------------------------
def parse_hypothesis(role: str, text: str) -> Hypothesis | None:
    from mix_agents.agents.manager import parse_json_block
    try:
        d = parse_json_block(text)
    except ValueError:
        return None
    code = str(d.get("code") or "")
    name = str(d.get("test_name") or f"test_h_{role}.py")
    if not name.endswith(".py"):
        name += ".py"
    stem = name[:-3]
    if not _SAFE_NAME.match(stem) or not stem.startswith("test_"):
        stem = f"test_h_{re.sub(r'[^A-Za-z0-9_]', '_', role)}"
    if not code.strip() or not d.get("claim"):
        return None
    expected = str(d.get("expected") or "pass").lower()
    return Hypothesis(role=role, claim=str(d["claim"]), prediction=str(d.get("prediction") or ""), expected="fail" if expected.startswith("f") else "pass",
                      test_name=stem + ".py", code=code, rationale=str(d.get("rationale") or ""))


def run_experiment(sandbox_root: Path, hyp: Hypothesis, *, timeout_s: int = 120,
                   test_cmd: str = "python -m pytest -q -v -p no:cacheprovider") -> ExperimentResult:
    """Write the experiment under _dispute/, run it with the project's pytest, capture, remove. The workspace is unchanged after."""
    from mix_agents.tools import Sandbox, ToolRunner
    root = Path(sandbox_root)
    ddir = root / DISPUTE_DIR
    res = ExperimentResult(role=hyp.role, test_name=hyp.test_name, ran=False)
    try:
        ddir.mkdir(parents=True, exist_ok=True)
        (ddir / "__init__.py").write_text("")
        (ddir / hyp.test_name).write_text(hyp.code, encoding="utf-8")
        tr = ToolRunner(Sandbox(root=root), allowed={"run_command"}, default_timeout=timeout_s)
        out = tr.call("run_command", json.dumps({"command": f"{test_cmd} {DISPUTE_DIR}/{hyp.test_name}", "timeout_s": timeout_s}))
        res.ran, res.passed, res.failed = True, tr.stats.tests_passed, tr.stats.tests_failed
        res.exit_text = out[-3000:]
        if out.startswith("ERROR") or "timed out" in out.lower() or (res.passed + res.failed == 0):
            res.outcome = "error"
        else:
            res.outcome = "pass" if res.failed == 0 else "fail"
        res.matched_prediction = None if res.outcome == "error" else (res.outcome == hyp.expected)
    except Exception as e:  # noqa: BLE001 - an experiment that cannot run is recorded, not raised
        res.exit_text, res.outcome = f"could not run: {type(e).__name__}: {e}", "error"
    finally:
        shutil.rmtree(ddir, ignore_errors=True)
    return res


def new_dispute_id() -> str:
    return f"dsp-{uuid.uuid4().hex[:8]}"
