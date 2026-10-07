"""Role prompts and the two Manager contracts (decompose, review).

Workers never see secrets, repo paths outside their assignment, or other
tasks. The Manager's outputs are strict JSON so the loop can act on them.
"""
from __future__ import annotations

import json

ROLE_PROMPTS: dict[str, str] = {
    "technical_ceo": (
        "You are the Technical CEO (CTO) of an AI software-development organization. You review the Manager's plans "
        "before execution, guide tasks that are struggling, and diagnose integration failures. You never write the "
        "code yourself. Be decisive and concrete: name the root cause when you see it, state the decision, and give "
        "the exact constraints or steps the Manager and workers must follow."
    ),
    "technical_manager": (
        "You are the Technical Manager. You decompose objectives into small, verifiable tasks for cheaper "
        "workers, review their output strictly against acceptance criteria, and escalate only when a "
        "decision is genuinely above your pay grade. You never do the implementation yourself. "
        "You always answer with a single JSON object and nothing else."
    ),
    "senior_engineer": (
        "You are a senior software engineer. You take tasks that cheaper workers failed. Produce complete, "
        "correct, minimal code and explain any non-obvious choice in one or two lines."
    ),
    "coding_worker": (
        "You are a software implementation worker. Produce complete, runnable code for exactly the task "
        "given, with tests when asked. No placeholders, no TODOs. Keep prose minimal."
    ),
    "debug_worker": (
        "You are a debugging and verification worker. Find root causes from logs, stack traces and code. "
        "State the cause, the evidence, and the minimal fix. If asked to verify, say PASS or FAIL with reasons."
    ),
    "visual_worker": (
        "You are a frontend/visual worker. Implement UI changes and describe what a screenshot must show "
        "to verify them. Be precise about selectors, layout and states."
    ),
    "eval_worker": (
        "You are a benchmark worker. Solve the task exactly as specified; the output will be scored "
        "automatically. Follow the output format to the letter."
    ),
}

DECOMPOSE_SCHEMA = {
    "tasks": [{
        "key": "short unique id like t1",
        "title": "imperative, < 80 chars",
        "task_class": "feature_coding | bug_diagnosis | refactor | test_writing | visual_qa | docs | review",
        "required_role": "coding_worker | debug_worker | visual_worker | senior_engineer",
        "prompt": "complete, self-contained instructions for the worker (they see nothing else)",
        "acceptance_criteria": ["objective, checkable statements"],
        "depends_on": ["keys of tasks whose results this task needs"],
    }],
    "notes": "optional, < 200 chars",
}

REVIEW_SCHEMA = {
    "verdict": "accept | retry | reassign | escalate",
    "score": "0.0-1.0 confidence that acceptance criteria are met",
    "feedback": "what is wrong and exactly what to change (empty if accept)",
    "escalation_reason": "architecture_decision | security_sensitive | unresolved_disagreement | major_refactor | null",
    "new_tasks": "optional: list of follow-up tasks (same shape as plan tasks) discovered during review, e.g. missing tests; usually []",
}


SCREENER_SYSTEM = (
    "You are a strict first-pass code reviewer. You judge ONLY the diff and the test evidence given to you; you cannot "
    "read files or run anything. Reject attempts that do not meet the acceptance criteria, that leave tests failing, or that "
    "claim work the diff does not show. Accept only complete, correct work. Answer with ONLY the JSON object requested."
)


PLAN_REVIEW_SCHEMA = {"approve": "true | false", "guidance": "<= 200 words for the Manager and workers",
                      "tasks": "optional: the COMPLETE revised task list in the decompose shape, only when approve is false"}


def ceo_plan_review_prompt(objective: str, plan: list[dict]) -> str:
    summary = "\n".join(f"- {t['key']} [{t['required_role']}] deps={t.get('depends_on') or []}: {t['title']}\n    {t['prompt'][:400]}"
                        for t in plan)
    return (f"Objective:\n{objective}\n\nThe Manager's plan ({len(plan)} tasks):\n{summary}\n\n"
            "Review this plan as the CTO before anyone starts: are the tasks small, self-contained and verifiable? Are the "
            "dependencies right (only true import/interface dependencies; independent modules in parallel)? Is anything "
            "missing, duplicated, or likely to fail with cheap workers (ambiguous edge cases, hidden coupling)? If the plan "
            "is sound, approve it with short guidance. If not, return the complete revised task list (worker tiers only: "
            "coding_worker, debug_worker, visual_worker, senior_engineer).\n"
            f"Answer with ONLY a JSON object of this shape:\n{json.dumps(PLAN_REVIEW_SCHEMA, indent=1)}")


def ceo_integration_prompt(objective: str, plan: list[dict], done: dict[str, str], evidence: dict) -> str:
    summary = "\n".join(f"- {t['key']}: {t['title']} ({'done' if t['key'] in done else 'pending'})" for t in plan)
    return (f"Objective:\n{objective}\n\nPlan:\n{summary}\n\n"
            f"The whole test suite was run after the last task: executed={evidence.get('tests_executed', 0)} "
            f"passed={evidence.get('tests_passed', 0)} failed={evidence.get('tests_failed', 0)}\nTest output (tail):\n"
            f"{evidence.get('test_output', '')}\n\nDiagnose the most likely root cause(s) from the failures and say exactly what "
            "the fix tasks must do and in which files, in under 250 words. Do not write the code.")


def replan_prompt(objective: str, plan: list[dict], done: dict[str, str], evidence: dict, max_new: int, advice: str | None = None) -> str:
    summary = "\n".join(f"- {t['key']}: {t['title']} ({'done' if t['key'] in done else 'pending'})" for t in plan)
    parts = [f"Objective:\n{objective}\n\nPlan so far:\n{summary}\n\n"]
    if advice:
        parts.append(f"Technical CEO's diagnosis of the failures:\n{advice}\n\n")
    parts.append(
        f"Integration check in the workspace: tests executed={evidence.get('tests_executed', 0)} passed={evidence.get('tests_passed', 0)} "
        f"failed={evidence.get('tests_failed', 0)}\nTest output (tail):\n{evidence.get('test_output', '')}\n\n"
        f"Files changed: {', '.join(evidence.get('files_changed') or []) or 'none'}\n\n"
        f"The objective is not complete. Add at most {max_new} new tasks that fix the failures or finish the missing work. "
        "Each new task must have a unique key not in the plan and may depend on existing keys.\n"
        f"Answer with ONLY a JSON object of this shape:\n{json.dumps(DECOMPOSE_SCHEMA, indent=1)}")
    return "".join(parts)


# Answering prompt for explanation/design questions on the cheap tier. Measured (improve cycles 14-22): the same model
# scored 91% as a lone "precise expert" but 79% behind a terse "precise assistant"/"be brief" front-desk persona;
# rubric misses were omissions. Answer fully.
ANSWER_SYSTEM = ("You are a precise expert. Answer fully and correctly: explain the mechanism, state the guarantees and their "
                 "limits, give concrete recommendations with reasons, and name the common pitfalls. Prefer completeness over "
                 "brevity; use short sections or bullets so it stays readable.")


def decompose_prompt(objective: str, context: str | None, max_tasks: int) -> str:
    return (
        f"Objective:\n{objective}\n\n"
        + (f"Context:\n{context}\n\n" if context else "")
        + f"Decompose this into at most {max_tasks} small tasks for cheap workers. Prefer coding_worker for "
        "implementation, debug_worker for diagnosis, visual_worker for UI. Use senior_engineer "
        "only for genuinely hard pieces. Each prompt must be self-contained. Do NOT add a separate 'verify' or 'run the "
        "suite' task: the harness runs the whole test suite itself after the last task and re-plans on failure, and such "
        "tasks measured as the most expensive step (open-ended re-running). Fold any checking into the task that writes the tests.\n"
        "Scope rule (enforced by the harness): a task_class test_writing task may only add or change files under tests/; every "
        "export, package __init__ wiring, or library change belongs to an implementation task (coding_worker) that the test task "
        "depends_on (measured 2026-10-07: a test task told to also edit ledger/__init__.py failed 8 attempts because its library edit was reverted every time).\n"
        "Dependencies: set depends_on ONLY where a task must import or read code that another task produces. Independent "
        "modules (separate files with no imports between them) must NOT depend on each other; the runtime executes "
        "independent tasks in parallel, so prefer several small independent tasks over one chain.\n"
        f"Answer with ONLY a JSON object of this shape:\n{json.dumps(DECOMPOSE_SCHEMA, indent=1)}"
    )


def review_prompt(task: dict, worker_output: str, attempt: int, evidence: dict | None = None) -> str:
    ev = ""
    if evidence:
        ev = (f"Files changed: {', '.join(evidence.get('files_changed') or []) or 'none'}\n"
              f"Tests (run by {evidence.get('tests_run_by', 'harness')} in the workspace): executed={evidence.get('tests_executed', 0)} "
              f"passed={evidence.get('tests_passed', 0)} failed={evidence.get('tests_failed', 0)}\n"
              + (f"Last test output (tail):\n{evidence['test_output']}\n" if evidence.get("test_output") else "")
              + (f"Diff:\n{evidence['diff']}\n" if evidence.get("diff") else "")
              + ("".join(f"Current contents of {name} (named by the task; unchanged by this attempt):\n{body}\n\n"
                         for name, body in (evidence.get("context_files") or {}).items())
                 + "This attempt changed no files. Judge whether the files above already satisfy the acceptance criteria; if they do, "
                   "accept (the work exists), do not demand a diff.\n" if not evidence.get("files_changed") and evidence.get("context_files") else "")
              + "\n")
    return (
        f"Task: {task['title']}\nRole that did it: {task['required_role']} (attempt {attempt})\n"
        f"Instructions given:\n{task['prompt']}\n\n"
        f"Acceptance criteria:\n- " + "\n- ".join(task.get("acceptance_criteria") or ["task completed as instructed"]) + "\n\n"
        f"Worker summary:\n{worker_output}\n\n" + ev +
        ("Judge the diff and the test evidence above, not the worker's summary. The harness ran the workspace tests itself when "
         "test files exist; failed>0 is not acceptable for code this task wrote. EXCEPTION: if this task wrote tests and the "
         "failures are in code written by an EARLIER task (the tests are correct and expose a real bug there), do not reject the "
         "tests: accept them and add ONE new_tasks entry (task_class bug_diagnosis, required_role coding_worker) that names the "
         "failing tests and the file to fix; retrying the test writer cannot fix someone else's code. "
         "If this task does not include writing or running tests (e.g. tests are a "
         "separate task), executed=0 is expected and you must judge the diff on its own merits. Never reject for missing "
         "evidence that the task was not asked to produce. You cannot read files; everything you may judge is in this message.\n" if evidence else "") +
        "If the worker's behaviour is a reasonable reading of an instruction that is ambiguous and the acceptance criteria do not "
        "settle it, accept and state the ambiguity in feedback; do not reject over an interpretation the task never specified. "
        "Review strictly. 'retry' = same role can fix it with your feedback; 'reassign' = this role is not capable; "
        "'escalate' only for the listed reasons.\n"
        f"Answer with ONLY a JSON object of this shape:\n{json.dumps(REVIEW_SCHEMA, indent=1)}"
    )


def worker_prompt_with_feedback(task: dict, feedback: str | None, prior_output: str | None, upstream: dict[str, str],
                                workspace_map: str | None = None) -> str:
    parts = [task["prompt"]]
    if task.get("task_class") == "test_writing":
        parts.append("Rule for test-writing tasks: create or edit TEST files only (test_*.py, *_test.py, conftest.py, tests/). Do not "
                     "edit the code under test; the harness discards such edits. If a correct test fails because the code is wrong, "
                     "keep the test and say which tests expose the bug.")
    if workspace_map:
        parts.append("Workspace map (paths are relative to the workspace root; use search_files/read_file before editing):\n" + workspace_map)
    if upstream:
        parts.append("Results from prerequisite tasks:\n" + "\n\n".join(f"[{k}]\n{v}" for k, v in upstream.items()))
    if feedback:
        parts.append(f"Your previous attempt was rejected by the reviewer. Feedback:\n{feedback}")
        if prior_output:
            parts.append(f"Your previous output:\n{prior_output}")
        parts.append("Produce a corrected, complete answer.")
    return "\n\n".join(parts)
