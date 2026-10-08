"""Benchmark harness: the same task through four arms, scored the same way, costs recorded per LLM.

Arms
  fleet          the full pipeline (front desk -> Manager/Opus plans + reviews -> cheap workers) for coding;
                 for Q&A: cheapest routed worker + cheap screener with one retry (the pipeline's answer path)
  fable_direct   Claude Fable 5.1 alone via Claude Code (subscription): sandbox+tools for coding, tool-less for Q&A
  opus_direct    Claude Opus 5.5 alone, same conditions
  worker_direct  one cheap API model alone (no manager, no review): qwen3-coder-next (coding) / deepseek-v4.1-flash (Q&A)

Scoring
  hidden_tests   pytest file the model never sees; score = passed/total (pass = 1.0)
  exact_answer   final 'ANSWER: x' line compared to a Python-verified value (pass = exact)
  rubric         blind judge (Opus, subscription) scores each rubric item 0/1; score = mean (pass >= 0.8)

Every run's accounting comes from the telemetry rows it produced (same method as chat receipts).
"""
from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents import settings
from mix_agents.agents.manager import parse_json_block
from mix_agents.agents.prompts import ROLE_PROMPTS, SCREENER_SYSTEM
from mix_agents.budgets import BudgetExceeded
from mix_agents.eval.harness import _run_hidden_tests
from mix_agents.providers import Message
from mix_agents.providers.base import ProviderError
from mix_agents.providers.claude_runtime import ClaudeRuntime, RuntimeLimited
from mix_agents.routing import Candidate, NoEligibleCandidate
from mix_agents.telemetry import ExecutionRecord
from mix_agents.tools import Sandbox, ToolRunner, collect_evidence

ARMS = ("fleet", "fable_direct", "opus_direct", "worker_direct")          # default run; GPT arms are opt-in (--arms)
ARM_MODELS = {"fable_direct": ("technical_ceo", "claude-fable-5-1"), "opus_direct": ("technical_manager", "claude-opus-5-5"),
              "gpt_direct": ("codex_manager", "gpt-6.1-sol"), "gpt_astra_direct": ("codex_chair", "gpt-6-astra")}   # Codex (ChatGPT) seats
ALL_ARMS = ARMS + ("gpt_direct", "gpt_astra_direct")
DIRECT_CODING_TOOLS = ["Read", "Edit", "Write", "Glob", "Grep", "Bash(pytest*)", "Bash(python -m pytest*)", "Bash(python3 -m pytest*)",
                       "Bash(python -c*)", "Bash(python3 -c*)", "Bash(python *.py*)", "Bash(python3 *.py*)", "Bash(ls*)", "Bash(cat*)"]
_ANSWER_RE = re.compile(r"ANSWER:\s*([^\n]+)")
SANDBOXED = ("hidden_tests", "design_audit", "artifact")   # scorings that build in a workspace (artifact: YAML departments' required files/sections)
DESIGN_SCORER = "design-audit-v3"              # v3: colours read from CSS declaration values only (v1 flagged page content, v2 flagged id selectors like #add-x); score = 1 when every required file exists and the audit passes
MATERIAL_PENALTY = 0.2


@dataclass
class BenchTask:
    id: str
    category: str
    capability: str
    task_class: str
    prompt: str
    scoring: str
    hidden_tests: str | None = None
    answer: str | None = None
    rubric: list[str] = field(default_factory=list)
    setup_files: dict[str, str] = field(default_factory=dict)
    max_rounds: int = 12
    max_tokens: int = 4096
    test_timeout_s: int = 60
    profile: str = "small"          # pipeline budget profile for hidden-test tasks (small | medium | large)
    direct_max_turns: int = 40      # Claude Code turn budget for the frontier-alone arms on hidden-test tasks
    department: str = "engineering" # which department pack the pipeline arm runs (design: audit evidence instead of pytest)
    required_files: list[str] = field(default_factory=list)   # design_audit scoring: files that must exist (else score 0)
    taste_rubric: list[str] = field(default_factory=list)     # design_audit: optional blind taste judgement (secondary, never pass/fail)


@dataclass
class BenchResult:
    suite: str
    task_id: str
    category: str
    arm: str
    score: float
    passed: bool
    status: str
    latency_s: float
    api_cost_usd: float
    nominal_subscription_usd: float
    tokens_frontier: int          # input+cached+output on subscription models
    tokens_cheap: int             # input+cached+output on API models
    lines: list[dict]
    detail: str = ""
    answer_excerpt: str = ""
    scorer: str = ""          # how the score was produced; rubric runs: RUBRIC_SCORER (older rows without it = coverage only)
    taste: float | None = None   # design tasks: blind taste rubric score from the screenshots (secondary; see TASTE_JUDGE)
    taste_detail: str = ""
    tier: str = ""            # fleet Q&A runs: which tier answered, "cheap" or "frontier" (learned policy routing)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def load_bench_tasks(path: Path, categories: set[str] | None = None, ids: set[str] | None = None) -> list[BenchTask]:
    out = []
    for f in sorted(Path(path).glob("*.yaml")):
        d = yaml.safe_load(f.read_text())
        t = BenchTask(**{k: v for k, v in d.items() if k in BenchTask.__dataclass_fields__})
        if (categories is None or t.category in categories) and (ids is None or t.id in ids):
            out.append(t)
    return out


# ---- accounting (telemetry id window, same as chat receipts) --------------------------------------------------
def _last_id(ts) -> int:
    r = ts._rows("SELECT COALESCE(MAX(id),0) AS m FROM executions")
    return int(r[0]["m"]) if r else 0


def _account(ts, since_id: int) -> tuple[list[dict], float, float, int, int]:
    rows = ts._rows("SELECT * FROM executions WHERE id > ? ORDER BY id", (since_id,))
    # The blind judge scores the arm; its tokens are a measurement cost, not the arm's cost. Keep them out of the arm's
    # totals (they would otherwise inflate frontier tokens on every non-fleet arm) and report them separately.
    rows = [r for r in rows if not str(r["task_id"] or "").startswith("judge-")]
    with_rounds = {(r["task_id"], r["agent_role"]) for r in rows if r.get("source") == "round"}
    agg: dict[tuple, dict] = {}
    for r in rows:
        if r.get("source") != "round" and (r["task_id"], r["agent_role"]) in with_rounds and r["runtime_kind"] == "api":
            continue
        k = (r["runtime_kind"], r["agent_role"], r["model"])
        a = agg.setdefault(k, {"runtime_kind": k[0], "role": k[1], "model": k[2], "calls": 0, "input_tokens": 0, "cached_tokens": 0,
                               "output_tokens": 0, "cost_usd": 0.0, "nominal_usd": 0.0})
        a["calls"] += 1
        a["input_tokens"] += r["input_tokens"] or 0; a["cached_tokens"] += r["cached_tokens"] or 0; a["output_tokens"] += r["output_tokens"] or 0
        a["cost_usd"] += r["cost_usd"] or 0.0; a["nominal_usd"] += r.get("nominal_cost_usd") or 0.0
    lines = list(agg.values())
    api = sum(l["cost_usd"] for l in lines); nominal = sum(l["nominal_usd"] for l in lines if l["runtime_kind"] == "subscription")
    tf = sum(l["input_tokens"] + l["cached_tokens"] + l["output_tokens"] for l in lines if l["runtime_kind"] == "subscription")
    tc = sum(l["input_tokens"] + l["cached_tokens"] + l["output_tokens"] for l in lines if l["runtime_kind"] == "api")
    return lines, api, nominal, tf, tc


# ---- scoring -----------------------------------------------------------------------------------------------------
def _score_exact(answer_text: str, expected: str) -> tuple[float, str]:
    m = _ANSWER_RE.findall(answer_text or "")
    if not m:
        return 0.0, "no ANSWER line"
    got = m[-1].strip().rstrip(".").replace(",", "").replace("$", "").strip()
    got = got.strip("*_`").strip()      # markdown emphasis around the value (measured: '**ANSWER: 49**' scored as '49**')
    exp = expected.strip()
    ok = got == exp or got.replace(" ", "") == exp.replace(" ", "")
    if not ok:
        try:
            ok = abs(float(got) - float(exp)) < 1e-9
        except ValueError:
            ok = False
    return (1.0 if ok else 0.0), f"got {got!r} expected {exp!r}"


JUDGE_SYSTEM = ("You are an impartial grader. You will see a task, a rubric, and an answer. For EACH rubric item decide 1 (clearly satisfied) "
                "or 0 (not satisfied). Separately list factual errors in the answer, each with a severity: 'material' = an engineer acting "
                "on the statement would build or decide something wrong (wrong mechanism, wrong guarantee, wrong recommendation); "
                "'minor' = inaccurate but inconsequential (history, naming, a loose number, a side remark). Omissions, style and valid "
                "alternative designs are not errors. Answer with ONLY a JSON object: {\"items\": [0 or 1, ...] (same order as the rubric), "
                "\"errors\": [{\"text\": \"<= 15 words\", \"severity\": \"material\"|\"minor\"}, ...], \"note\": \"<= 30 words\"}")
ERROR_PENALTY = 0.2       # per MATERIAL error, on top of rubric coverage
MAX_ERROR_PENALTY = 0.4   # cap: coverage stays the main signal; minor errors are listed but cost nothing
RUBRIC_SCORER = "coverage-material-v3"   # bump when rubric scoring changes; the learner compares only runs scored the same way


async def _judge(fleet, task: BenchTask, answer: str, judge_role: str = "technical_manager") -> tuple[float, str]:
    """Blind rubric judge on the subscription (Opus by default). Records a telemetry row with task_class 'judge'."""
    rt = fleet.runtimes[judge_role]
    prompt = (f"Task:\n{task.prompt}\n\nRubric:\n" + "\n".join(f"{i + 1}. {r}" for i, r in enumerate(task.rubric)) +
              f"\n\nAnswer to grade:\n{answer[:12000]}")
    rec = ExecutionRecord(task_id=f"judge-{task.id}-{uuid.uuid4().hex[:6]}", agent_role=judge_role, capability="judge", model=rt.model,
                          provider="claude_code", task_class="judge", runtime_kind="subscription", cost_source="subscription", source="bench")
    res = await rt.run_async(prompt, system_prompt=JUDGE_SYSTEM, allowed_tools=[])
    rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
    fleet.telemetry.write(rec.finish("succeeded"))
    d = parse_json_block(res.text)
    return score_rubric(d, len(task.rubric))


def score_rubric(d: dict, n_items: int) -> tuple[float, str]:
    """Coverage (items satisfied / items) minus ERROR_PENALTY per material error (capped at MAX_ERROR_PENALTY), floored at 0.
    Errors may be strings (treated as material, older judge format) or {text, severity} objects. Pure, for tests."""
    items = [1 if int(x) else 0 for x in (d.get("items") or [])][:n_items]
    items += [0] * (n_items - len(items))
    material, minor = [], []
    for e in d.get("errors") or []:
        if isinstance(e, dict):
            (material if str(e.get("severity", "material")).lower() == "material" else minor).append(str(e.get("text", "")).strip())
        elif str(e).strip():
            material.append(str(e).strip())
    coverage = sum(items) / len(items) if items else 0.0
    score = max(0.0, coverage - min(MAX_ERROR_PENALTY, ERROR_PENALTY * len(material)))
    detail = f"{items}" + (f" material={len(material)}: {'; '.join(material)[:140]}" if material else "") \
             + (f" minor={len(minor)}" if minor else "") + f" {d.get('note', '')}"
    return score, detail


# ---- arms ------------------------------------------------------------------------------------------------------------
def _coding_prompt(task: BenchTask) -> str:
    return task.prompt


async def _arm_fleet(fleet, policy, task: BenchTask, sb: Sandbox | None) -> tuple[str, str]:
    """Pipeline: coding via objective (temp sandbox provided to the Manager by path); Q&A via routed worker + screener retry."""
    if task.scoring in SANDBOXED:
        from mix_agents.orchestrator.agents import build_fleet_director
        director = build_fleet_director(fleet, policy=policy)
        runner = InMemoryRunner(agent=director, app_name="bench")
        s = await runner.session_service.create_session(app_name="bench", user_id="bench")
        req = {"objective": task.prompt, "id": f"bench-{task.id}-{uuid.uuid4().hex[:6]}", "profile": task.profile, "sandbox_path": str(sb.root),
               "department": task.department}
        async for _ in runner.run_async(user_id="bench", session_id=s.id, new_message=types.Content(role="user", parts=[types.Part(text=json.dumps(req))])):
            pass
        s = await runner.session_service.get_session(app_name="bench", user_id="bench", session_id=s.id)
        r = s.state.get("objective_result") or {}
        return r.get("status", "failed"), json.dumps({k: v for k, v in r.items() if k in ("status", "tasks", "message", "integration")})[:2000]
    # Q&A path: cheapest routed worker for the task class, then the cheap screener; one retry with feedback.
    # If the learned policy says this task class needs the frontier tier, the pipeline answers with Opus (tool-less).
    from mix_agents.bench.learn import learned_policy
    tier = (learned_policy().get("task_classes") or {}).get(task.task_class, {}).get("answer_tier")
    if tier == "frontier" and "technical_manager" in fleet.runtimes:
        _PENDING_TIER[task.id] = "frontier"
        status, text = await _arm_direct(fleet, "technical_manager", "claude-opus-5-5", task, None)
        return status, await _board_check(fleet, policy, task, text)
    _PENDING_TIER[task.id] = "cheap"
    if task.category == "maths":
        # production path for quantitative questions: compute in a scratch sandbox (tools/compute.py), same as the chat front desk
        from mix_agents.tools import answer_with_compute
        text, _ = answer_with_compute(fleet.router, task.prompt, task_id=f"bench-{task.id}", task_class=task.task_class,
                                      max_tokens=max(task.max_tokens, 8192), source="bench")
        return "succeeded", await _board_check(fleet, policy, task, text)
    cap = "front_desk"
    qa_max = task.max_tokens
    from mix_agents.agents.prompts import ANSWER_SYSTEM
    sys_prompt = ANSWER_SYSTEM
    msgs = [Message("system", sys_prompt), Message("user", task.prompt)]
    res, _ = fleet.router.complete(cap, msgs, task_id=f"bench-{task.id}", task_class=task.task_class, max_tokens=qa_max, source="bench")
    answer = res.content or ""
    from mix_agents.entry.verify import verify_and_revise
    try:
        answer, _info = verify_and_revise(fleet.router, task.prompt, answer, task_id=f"bench-{task.id}", task_class=task.task_class,
                                          answer_capability=cap, reviewer_capability=policy.screener_capability, max_tokens=qa_max, source="bench")
    except (NoEligibleCandidate, ProviderError, ValueError):
        pass
    return "succeeded", await _board_check(fleet, policy, task, answer)


async def _board_check(fleet, policy, task: BenchTask, answer: str) -> str:
    """Same as the chat path (owner's direction 2026-10-07, scope all): both managers check the answer; the full board is needed,
    otherwise the answer stands. The board's own telemetry row records the agreement."""
    if not (answer or "").strip():
        return answer
    try:
        from mix_agents.agents.board import Board, runtime_call
        from mix_agents.departments import load_department
        dept = load_department("engineering")
        board = Board(fleet, policy.consensus, dept, runtime_call(fleet, dept))
        checked, _ag = await board.check_answer(task.prompt, answer, task_id=f"bench-{task.id}-board")
        return checked
    except Exception as e:  # noqa: BLE001 - the check never loses the answer
        print(f"board check skipped: {e}")
        return answer


async def _arm_direct(fleet, role: str, model: str, task: BenchTask, sb: Sandbox | None) -> tuple[str, str]:
    """A frontier model alone via Claude Code (subscription)."""
    if role.startswith("codex"):
        from mix_agents.providers.codex_runtime import CodexRuntime
        rt = CodexRuntime(role, model=model, cwd=sb.root if sb else None, allow_api_fallback=False)
    else:
        rt = ClaudeRuntime(role, model=model, cwd=sb.root if sb else None, permission_mode="acceptEdits" if sb else "dontAsk",
                           max_turns=task.direct_max_turns if sb else 6, allow_api_fallback=False)
    rec = ExecutionRecord(task_id=f"bench-{task.id}-{role}", agent_role=role, capability=f"direct:{role}", model=model,
                          provider=getattr(rt, "provider", "claude_code"),
                          task_class=task.task_class, runtime_kind="subscription", cost_source="subscription", source="bench")
    act = getattr(fleet.telemetry, "set_activity", None)
    if act: act(rec.task_id, role=role, model=model, status="running", detail=f"bench {task.id}")
    try:
        system = ("You are an expert frontend designer-engineer. Read DESIGN.md first and build strictly from its tokens; complete files, "
                  "responsive at 390/834/1440, accessible." if task.scoring == "design_audit"
                  else "You are an expert software engineer. Complete the task fully and carefully.")
        from mix_agents.providers.guarded import guarded_run, timeout_policy
        tp = timeout_policy()
        res = await guarded_run(rt, task.prompt, system_prompt=system, allowed_tools=DIRECT_CODING_TOOLS if sb else [], log=print,
                                timeout_s=tp.implementation_s if sb else tp.reasoning_s)
    except RuntimeLimited:
        fleet.telemetry.write(rec.finish("escalated", error="usage limit"))
        if act: act(rec.task_id, role=role, model=model, status="waiting_runtime", detail="usage limit")
        raise
    except Exception as e:  # noqa: BLE001
        fleet.telemetry.write(rec.finish("failed", error=str(e)))
        if act: act(rec.task_id, role=role, model=model, status="failed", detail=str(e)[:100])
        return "failed", str(e)
    rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
    fleet.telemetry.write(rec.finish("succeeded"))
    if act: act(rec.task_id, role=role, model=model, status="succeeded", detail=f"{res.num_turns} turns", tool_calls=res.num_turns)
    return "succeeded", res.text


_PENDING_WORKER_ROW: dict[str, Any] = {}
_PENDING_TIER: dict[str, str] = {}
_PENDING_SHOTS: dict[str, list] = {}


WORKER_MODEL_OVERRIDE: dict[str, str] = {}   # {"model": id, "key_env": env} set by `fleet.py bench --worker-model`


def _arm_worker(fleet, task: BenchTask, sb: Sandbox | None) -> tuple[str, str]:
    """One cheap model, no manager, no review. --worker-model measures a specific model on the same tasks."""
    model = WORKER_MODEL_OVERRIDE.get("model") or ("qwen/qwen3-coder-next" if task.scoring in SANDBOXED else "deepseek/deepseek-v4.1-flash")
    # reasoning only for maths (and with headroom), otherwise the whole budget can go to thinking and the content comes back empty.
    # Sandboxed design tasks need output headroom too: a whole page in one write_file call (measured: 4096 truncated the file).
    cand = Candidate(model=model, key_env=WORKER_MODEL_OVERRIDE.get("key_env") or "OPENROUTER_KEY_EVAL", reasoning=(True if task.category == "maths" else False) if not sb else None,
                     max_tokens=max(task.max_tokens, 8192) if (task.category == "maths" or task.scoring == "design_audit") else task.max_tokens)
    sys_prompt = ROLE_PROMPTS["coding_worker"] if sb else "You are a precise expert. Answer fully and correctly."
    if sb:
        cap = "coding_worker"
        from mix_agents.departments import load_department
        if task.scoring == "design_audit":
            from mix_agents.departments.design.worker_tools import design_tools
            cap, sys_prompt = "design.frontend", load_department("design").prompt("design.frontend")
            tr = ToolRunner(sb, extra_tools=design_tools(sb))
            sys_prompt += ("\n\nYou have tools to list, read, search and write files inside a workspace, plus check_layout and check_tokens. "
                           "Read DESIGN.md first, write complete files once, run both checks on what you wrote and fix every finding before finishing.")
        else:
            tr = ToolRunner(sb)
            sys_prompt += ("\n\nYou have tools to list, read, search and write files and run commands inside a workspace. "
                           "Implement the task in the workspace files and run your tests before finishing.")
        wid = f"bench-{task.id}-worker-{uuid.uuid4().hex[:6]}"   # unique per run: the per-task cap must not inherit earlier suites' spend
        if task.scoring == "design_audit" and hasattr(fleet.router.guard, "set_task_cap"):
            fleet.router.guard.set_task_cap(wid, max(fleet.router.guard.per_task_cap, load_department("design").min_task_cap_usd))
        res, rec = fleet.router.complete_with_tools(cap, [Message("system", sys_prompt), Message("user", task.prompt)], tools=tr.specs(),
                                                    tool_executor=tr.call, task_id=wid, task_class=task.task_class,
                                                    max_rounds=task.max_rounds, forced=cand, source="eval")
        # complete_with_tools returns the summary row but does not persist it (the fleet's WorkerAgent does that).
        # run_one writes it once the hidden tests have scored it, exactly like the eval harness does.
        _PENDING_WORKER_ROW[task.id] = rec
        if rec.final_status != "succeeded":
            return ("rounds_exhausted" if "rounds" in (rec.error or "") else "failed"), res.content or ""
        return "succeeded", res.content or ""
    res, _ = fleet.router.complete("debug_worker", [Message("system", sys_prompt), Message("user", task.prompt)], task_id=f"bench-{task.id}-worker",
                                   task_class=task.task_class, max_tokens=cand.max_tokens or task.max_tokens, forced=cand, source="eval")
    return "succeeded", res.content or ""


TASTE_JUDGE = "taste-screenshots-v1"
TASTE_SYSTEM = ("You are a senior product designer judging a built page from its screenshots, blind to who built it. For EACH rubric item "
                "answer 1 (clearly true of this page) or 0. Be strict and literal; a page that is merely acceptable gets 0 on items about "
                "quality. Answer with ONLY a JSON object: {\"items\": [0 or 1, ...] (same order as the rubric), \"note\": \"<= 30 words\"}")


JUDGE_MAX_WIDTH, JUDGE_MAX_HEIGHT = 720, 1400


def _judge_copies(shots: list[Path]) -> list[Path]:
    """Downscaled JPEG copies beside the originals (<= 720px wide, top 1400px): what the judge's Read tool loads."""
    try:
        from PIL import Image
    except ImportError:
        return list(shots)
    out = []
    for s in shots:
        try:
            with Image.open(s) as im:
                im = im.convert("RGB")
                im = im.crop((0, 0, im.width, min(im.height, int(JUDGE_MAX_HEIGHT * im.width / JUDGE_MAX_WIDTH))))
                if im.width > JUDGE_MAX_WIDTH:
                    im = im.resize((JUDGE_MAX_WIDTH, int(im.height * JUDGE_MAX_WIDTH / im.width)))
                dst = s.with_name(s.stem + ".judge.jpg")
                im.save(dst, "JPEG", quality=72, optimize=True)
                out.append(dst)
        except Exception:  # noqa: BLE001
            continue
    return out


async def taste_judge(fleet, task: BenchTask, shots: list[Path], judge_role: str = "technical_manager") -> tuple[float | None, str]:
    """Secondary, subjective metric: the judge (Opus by default) reads the desktop and mobile screenshots with its Read tool and
    scores the taste rubric 0/1 per item. Never affects pass/fail; recorded beside the audit score so taste can be compared across
    arms over many runs. Returns (None, reason) when it cannot run."""
    if not task.taste_rubric or not shots or judge_role not in fleet.runtimes:
        return None, "no taste rubric, shots or judge"
    rt = fleet.runtimes[judge_role]
    shots = _judge_copies(shots[:2])     # the SDK rejects multi-MB tool results: the judge reads small JPEG copies
    if not shots:
        return None, "could not prepare judge copies of the screenshots"
    rec = ExecutionRecord(task_id=f"bench-{task.id}-taste", agent_role=judge_role, capability="judge:taste", model=rt.model, provider="claude_code",
                          task_class="taste_judge", runtime_kind="subscription", cost_source="subscription", source="bench")
    prompt = (f"Task given to the builder:\n{task.prompt[:1500]}\n\nRead these screenshot files with your Read tool and judge the page:\n"
              + "\n".join(f"- {s}" for s in shots[:2]) + "\n\nRubric:\n" + "\n".join(f"{i + 1}. {r}" for i, r in enumerate(task.taste_rubric)))
    try:
        res = await rt.run_async(prompt, system_prompt=TASTE_SYSTEM, allowed_tools=["Read"], add_dirs=[s.parent for s in shots[:1]])
    except RuntimeLimited:
        fleet.telemetry.write(rec.finish("escalated", error="usage limit")); raise
    except Exception as e:  # noqa: BLE001
        fleet.telemetry.write(rec.finish("failed", error=str(e)[:200])); return None, f"judge error: {str(e)[:120]}"
    rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
    try:
        d = parse_json_block(res.text or "")
        items = [int(bool(x)) for x in d.get("items", [])][:len(task.taste_rubric)]
        if not items:
            raise ValueError("no items")
    except (ValueError, TypeError) as e:
        fleet.telemetry.write(rec.finish("failed", error=f"unparseable: {e}")); return None, "judge answer unparseable"
    fleet.telemetry.write(rec.finish("succeeded"))
    score = sum(items) / len(task.taste_rubric)
    return round(score, 3), f"taste {sum(items)}/{len(task.taste_rubric)}: {str(d.get('note', ''))[:120]}"


def score_artifact(sb, task: BenchTask) -> tuple[float, str]:
    """YAML departments' artefact tasks: required files and sections from the department spec (plus the task's own required_files)
    must exist with no placeholders; score = satisfied requirements / all requirements (pass = 1.0)."""
    from mix_agents.departments import DEPARTMENTS_DIR
    from mix_agents.departments.common import load_spec
    from mix_agents.departments.common.evidence import check_artifacts
    spec = load_spec(DEPARTMENTS_DIR / task.department)
    art = dict(spec.get("artifacts") or {})
    if task.required_files:
        art["required_files"] = list(dict.fromkeys(list(art.get("required_files") or []) + list(task.required_files)))
    findings = check_artifacts(Path(sb.root), {"artifacts": art}, [])
    material = [f for f in findings if f["severity"] == "material"]
    total = len(art.get("required_files") or []) + sum(len(v) for v in (art.get("required_headings") or {}).values()) or 1
    score = max(0.0, 1.0 - len(material) / total)
    detail = "artefacts ok" if not material else "; ".join(f"{f['file']} {f['rule']}: {f['message']}" for f in material[:5])
    return round(score, 3), detail


def score_design(sb, fleet, task: BenchTask, arm: str) -> tuple[float, str]:
    """Design-audit score for a workspace: required files present, then the same evidence the Manager uses (layout probe,
    DESIGN.md adherence, auditor). 1.0 only when the audit passes; each material finding costs MATERIAL_PENALTY."""
    from mix_agents.departments.design.audit import collect_design_evidence
    missing = [f for f in task.required_files if not sb.resolve(f).exists()]
    if missing:
        return 0.0, f"missing required files: {missing}"
    ev = collect_design_evidence(sb, {"id": f"bench-{task.id}-{arm}", "parent_id": f"bench-{task.id}"}, fleet, all_pages=True)
    _PENDING_SHOTS[task.id] = [Path(x) for x in (ev.get("shots") or []) if x.endswith(("-desktop.png", "-mobile.png"))]
    material = int(ev.get("audit_material") or 0)
    stray = sum(len(v) for v in (ev.get("stray_colors") or {}).values())
    lay = len(ev.get("layout_findings") or [])
    if ev.get("audit_verdict") == "PASS":
        return 1.0, f"audit PASS (minor {ev.get('audit_minor', 0)}, by {ev.get('tests_run_by')})"
    score = max(0.0, 1.0 - MATERIAL_PENALTY * max(material, 1))
    return round(score, 3), (f"audit FAIL material={material} minor={ev.get('audit_minor', 0)} stray_colours={stray} layout={lay} "
                             f"by {ev.get('tests_run_by')}; " + "; ".join((ev.get("layout_findings") or [])[:2]))[:380]


def _retain_failure(sb, suite: str, task_id: str, arm: str) -> None:
    """Keep the workspace of a failed hidden-test run (minus .git) so the cause can be inspected, never guessed."""
    import shutil
    dest = settings.STATE_DIR / "bench_failures" / suite / f"{task_id}__{arm}"
    try:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(sb.root, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    except OSError:
        pass


# ---- one run ------------------------------------------------------------------------------------------------------------
async def run_one(fleet, policy, task: BenchTask, arm: str, suite: str, *, judge_role: str = "technical_manager") -> BenchResult:
    ts = fleet.telemetry
    since = _last_id(ts)
    sb = Sandbox.temp(prefix=f"mix-bench-{task.id}-{arm}-") if task.scoring in SANDBOXED else None
    t0 = time.monotonic()
    status, out, detail, score = "failed", "", "", 0.0
    taste, taste_detail = None, ""
    try:
        if sb is not None:
            for rel, content in task.setup_files.items():
                p = sb.resolve(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
            if task.setup_files:
                sb.commit_baseline("task setup files")   # so evidence diffs show only what the agent changed
        if arm == "fleet":
            status, out = await _arm_fleet(fleet, policy, task, sb)
        elif arm in ARM_MODELS:
            role, model = ARM_MODELS[arm]
            status, out = await _arm_direct(fleet, role, model, task, sb)
        elif arm == "worker_direct":
            status, out = await asyncio.get_running_loop().run_in_executor(None, lambda: _arm_worker(fleet, task, sb))
        # scoring
        if task.scoring == "hidden_tests":
            passed, failed, fails, output = _run_hidden_tests(sb, task.hidden_tests or "", f"test_hidden_{task.id}.py", task.test_timeout_s)
            score = passed / (passed + failed) if (passed + failed) else 0.0
            detail = f"hidden {passed}/{passed + failed}" + (f" failing={fails[:4]}" if fails else "")
        elif task.scoring == "exact_answer":
            score, detail = _score_exact(out, task.answer or "")
        elif task.scoring == "rubric":
            score, detail = await _judge(fleet, task, out, judge_role)
        elif task.scoring == "design_audit":
            score, detail = await asyncio.get_running_loop().run_in_executor(None, lambda: score_design(sb, fleet, task, arm))
            if task.taste_rubric and score > 0:
                taste, taste_detail = await taste_judge(fleet, task, _PENDING_SHOTS.pop(task.id, []), judge_role)
        elif task.scoring == "artifact":
            score, detail = score_artifact(sb, task)
        if task.scoring not in SANDBOXED and hasattr(ts, "set_score"):
            # Q&A arms: attach the measured score to the answering model's row so the ranker learns from it
            if arm == "fleet":
                ts.set_score(f"bench-{task.id}", score, role="debug_worker" if task.category == "maths" else "front_desk")
            elif arm == "worker_direct":
                ts.set_score(f"bench-{task.id}-worker", score, role="debug_worker")
        rec = _PENDING_WORKER_ROW.pop(task.id, None)
        if rec is not None:   # worker arm, sandboxed: persist the summary row with its measured score (eval-harness contract)
            rec.score = score
            if rec.final_status == "succeeded" and score < 1.0:
                rec.final_status = "failed"
            ts.write(rec)
    except BudgetExceeded as e:
        status, detail = "budget_blocked", str(e)
    except RuntimeLimited as e:
        status, detail = "waiting_runtime", str(e)
    except (ProviderError, NoEligibleCandidate) as e:
        status, detail = "error", str(e)[:300]
        if sb is not None:
            # score what was built anyway: an error late in an objective should not hide 90% of the work
            try:
                if task.scoring == "hidden_tests":
                    passed, failed, fails, output = _run_hidden_tests(sb, task.hidden_tests or "", f"test_hidden_{task.id}.py", task.test_timeout_s)
                    score = passed / (passed + failed) if (passed + failed) else 0.0
                    detail = f"hidden {passed}/{passed + failed} (after error: {str(e)[:120]})"
                else:
                    score, detail = score_design(sb, fleet, task, arm)
                    detail = f"{detail} (after error: {str(e)[:120]})"
            except Exception:  # noqa: BLE001 - scoring is best effort here
                pass
    finally:
        if sb is not None:
            if score < 1.0:
                _retain_failure(sb, suite, task.id, arm)
            sb.remove()
    latency = time.monotonic() - t0
    lines, api, nominal, tf, tc = _account(ts, since)
    passed_flag = (score >= 1.0) if task.scoring in ("hidden_tests", "exact_answer", "design_audit", "artifact") else (score >= 0.8)
    scorer = RUBRIC_SCORER if task.scoring == "rubric" else DESIGN_SCORER if task.scoring == "design_audit" else "artifact-v1" if task.scoring == "artifact" else task.scoring
    tier_used = _PENDING_TIER.pop(task.id, "") if arm == "fleet" else ""
    if arm == "worker_direct" and WORKER_MODEL_OVERRIDE.get("model"):
        arm = f"worker_direct:{WORKER_MODEL_OVERRIDE['model']}"
    return BenchResult(suite=suite, task_id=task.id, category=task.category, arm=arm, score=round(score, 3), passed=bool(passed_flag),
                       status=status, latency_s=round(latency, 1), api_cost_usd=round(api, 6), nominal_subscription_usd=round(nominal, 4),
                       tokens_frontier=tf, tokens_cheap=tc, lines=lines, detail=detail[:400], answer_excerpt=(out or "")[:600], scorer=scorer, tier=tier_used,
                       taste=taste, taste_detail=taste_detail[:200])


def run_bench(fleet, policy, tasks: list[BenchTask], arms: tuple[str, ...] = ARMS, *, results_path: Path, log=print,
              judge_role: str = "technical_manager", suite: str | None = None) -> list[BenchResult]:
    suite = suite or f"bench-{time.strftime('%Y%m%d-%H%M%S')}"
    results: list[BenchResult] = []
    results_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if results_path.exists():   # resume: skip (suite, task, arm) already recorded for this suite
        for line in results_path.read_text().splitlines():
            try:
                d = json.loads(line)
                if d.get("suite") == suite:
                    done.add((d["task_id"], d["arm"]))
            except json.JSONDecodeError:
                continue
    for task in tasks:
        for arm in arms:
            if (task.id, arm) in done:
                continue
            r = asyncio.run(run_one(fleet, policy, task, arm, suite, judge_role=judge_role))
            results.append(r)
            with results_path.open("a") as f:
                f.write(json.dumps({"ts": time.time(), **r.as_dict()}) + "\n")
            log(f"{task.category:11s} {task.id:24s} {arm:14s} {r.status:14s} score={r.score:.2f} {'PASS' if r.passed else 'fail'} "
                f"api=${r.api_cost_usd:.4f} sub~${r.nominal_subscription_usd:.3f} ftok={r.tokens_frontier} ctok={r.tokens_cheap} {r.latency_s:.0f}s  {r.detail[:60]}")
            if r.status == "waiting_runtime":
                log("usage limit reached; stopping this arm's remaining tasks for now (resume later with the same suite id)")
                arms = tuple(a for a in arms if a != arm)
    return results
