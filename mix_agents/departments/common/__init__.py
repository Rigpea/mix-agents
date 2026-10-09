"""YAML-defined department packs (the remaining departments, 2026-10-07 overnight): one `department.yaml` per department
describes roles, prompts, rubric mapping, plan rules, evidence kind and the checks or artefacts the harness verifies.
The pipeline (board, direct build, git_ops, harness evidence, routing) stays exactly as it is; a department is
configuration plus knowledge, not a new code path.

department.yaml:
  name, description (one line; the front desk routes on it), lead_role, oversight_role, direct_build, direct_task_class,
  evidence: checks | artifact | tests, default_worker_role, plan_roles, worker_roles, auditor_capability (default dept.auditor),
  plan_rules (text replacing the engineering decompose role sentence), planner_rubrics [paths], roles: {role: {prompt, rubrics}},
  tools: [{name, argv, when_file?, advisory?, timeout_s?}]  (evidence=checks; the harness runs each after pytest in the sandbox; a
         missing program is recorded, never a failure; a non-zero exit is MATERIAL unless advisory),
  artifacts: {required_files: [globs], required_headings: {path-glob: [headings]}, min_words: int, forbid: [regexes]}  (evidence=artifact)
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from mix_agents.departments import Department, register
from mix_agents.departments.engineering import prompts as ENG


def _rubric_text(rubrics_dir: Path, names: list[str]) -> str:
    out = []
    for name in names or []:
        p = rubrics_dir / name
        if p.exists():
            out.append(p.read_text(encoding="utf-8").strip())
    return "\n\n".join(out)


def load_spec(dept_dir: Path) -> dict:
    return yaml.safe_load((Path(dept_dir) / "department.yaml").read_text(encoding="utf-8")) or {}


def make_prompt_fns(spec: dict) -> dict:
    name, kind = spec["name"], spec.get("evidence", "tests")
    plan_rules = spec.get("plan_rules") or ""
    worker_preface = spec.get("worker_preface") or ""

    def decompose_prompt(objective: str, context: str | None, max_tasks: int) -> str:
        base = ENG.decompose_prompt(objective, context, max_tasks)
        if plan_rules:
            plan_rules_full = plan_rules.rstrip() + (" The harness provides the department's checks; never create tasks to install, import, "
                                                     "vendor or configure the fleet, the harness or its check commands.")
            return base.replace("Prefer coding_worker for implementation, debug_worker for diagnosis, visual_worker for UI. Use senior_engineer "
                                "only for genuinely hard pieces.", plan_rules_full)
        return base

    def review_prompt(task: dict, worker_output: str, attempt: int, evidence: dict | None = None) -> str:
        ev = ""
        if evidence:
            ev = (f"Files changed: {', '.join(evidence.get('files_changed') or []) or 'none'}\n"
                  f"Tests (run by {evidence.get('tests_run_by', 'harness')} in the workspace): executed={evidence.get('tests_executed', 0)} "
                  f"passed={evidence.get('tests_passed', 0)} failed={evidence.get('tests_failed', 0)}\n"
                  f"{name} audit: verdict={evidence.get('audit_verdict')} material={evidence.get('audit_material', 0)} minor={evidence.get('audit_minor', 0)}\n"
                  + (f"Checks: {json.dumps(evidence.get('checks'))[:1500]}\n" if evidence.get("checks") else "")
                  + (f"Artefact checks: {json.dumps(evidence.get('artifact_findings'))[:1500]}\n" if evidence.get("artifact_findings") else "")
                  + (f"Audit findings (tail):\n{evidence['test_output']}\n" if evidence.get("test_output") else "")
                  + (f"Diff:\n{evidence['diff']}\n" if evidence.get("diff") else "")
                  + ("".join(f"Current contents of {n} (named by the task; unchanged by this attempt):\n{b}\n\n" for n, b in (evidence.get("context_files") or {}).items())
                     + "This attempt changed no files. Judge whether the files above already satisfy the acceptance criteria; if they do, accept (the work exists), "
                       "do not demand a diff.\n" if not evidence.get("files_changed") and evidence.get("context_files") else "")
                  + "\n")
        return (f"Task: {task['title']}\nRole that did it: {task['required_role']} (attempt {attempt})\n"
                f"Instructions given:\n{task['prompt']}\n\n"
                f"Acceptance criteria:\n- " + "\n- ".join(task.get("acceptance_criteria") or ["task completed as instructed"]) + "\n\n"
                f"Worker summary:\n{worker_output}\n\n" + ev +
                (("Judge the diff, the test run, the checks and the audit above, not the worker's summary. The harness ran them itself: failed>0 for "
                  "code this task wrote, a FAIL audit verdict with material findings, or a failed non-advisory check is not acceptable: name the findings "
                  "in feedback so the worker can fix them. Minor findings alone are not grounds for rejection. If this task does not include writing or "
                  "running tests, executed=0 is expected and you judge the diff on its own merits. Never reject for evidence the task was not asked to "
                  "produce. You cannot read files; everything you may judge is in this message.\n") if kind == "checks" else
                 ("Judge the artefact against the acceptance criteria, the department's required structure (artefact checks above) and the audit: a "
                  "missing required section, a placeholder, an unmeasurable claim, or a FAIL audit with material findings is not acceptable; name them in "
                  "feedback. Wording alone is not grounds for rejection. You cannot read files; everything you may judge is in this message.\n") if kind == "artifact" else
                 ("Judge the diff and the test evidence above, not the worker's summary.\n")) +
                "If the worker's behaviour is a reasonable reading of an ambiguous instruction and the acceptance criteria do not settle it, accept and "
                "state the ambiguity in feedback. Review strictly. 'retry' = same role can fix it with your feedback; 'reassign' = this role is not capable; "
                "'escalate' only for the listed reasons.\n"
                f"Answer with ONLY a JSON object of this shape:\n{json.dumps(ENG.REVIEW_SCHEMA, indent=1)}")

    def worker_prompt_with_feedback(task: dict, feedback: str | None, prior_output: str | None, upstream: dict[str, str], workspace_map: str | None = None) -> str:
        text = ENG.worker_prompt_with_feedback(task, feedback, prior_output, upstream, workspace_map)
        from mix_agents import settings as _settings
        harness = (f"The fleet's department checks are provided by the harness at {_settings.ROOT} (already on PYTHONPATH). If "
                   f"'python -m mix_agents...' says the module is missing, run it as 'PYTHONPATH={_settings.ROOT} python -m ...'. Never install, "
                   "vendor, copy or modify the fleet, never pip/uv install anything into its Python environment (declare dependencies in the project "
                   "instead), and never report its absence as a blocker: finish the project work and say what you ran. If a bare "
                   "'python -m pytest' dies with exit 139 before collection inside your sandbox, run it with '-p no:capture' and say so; "
                   "do not change the project's pytest configuration for it and do not create tasks about it. Your sandbox has no network: never "
                   "try to download a library, font or icon file and never ask for a task about it; write one line "
                   "'NEEDS-ASSET: <url> -> <relative path>' in your result, use a clearly marked local placeholder, and carry on; the "
                   "operator fetches it from an allowlisted host and records its hash.")
        return (worker_preface.strip() + "\n" + harness + "\n\n" + text) if worker_preface else (harness + "\n\n" + text)

    return {"decompose": decompose_prompt, "review": review_prompt, "replan": ENG.replan_prompt, "worker": worker_prompt_with_feedback,
            "plan_review": ENG.ceo_plan_review_prompt, "integration": ENG.ceo_integration_prompt}


def build_from_yaml(dept_dir: Path) -> Department:
    dept_dir = Path(dept_dir)
    spec = load_spec(dept_dir)
    rubrics_dir = dept_dir / "rubrics"
    prompts = {k: ENG.ROLE_PROMPTS[k] for k in ("technical_ceo", "technical_manager", "senior_engineer")}
    for role in ("coding_worker", "debug_worker"):
        prompts[role] = ENG.ROLE_PROMPTS[role]
    planner_extra = _rubric_text(rubrics_dir, spec.get("planner_rubrics") or [])
    if planner_extra:
        prompts["technical_manager"] += f"\n\n{spec['name']} department references for planning and evaluation:\n\n" + planner_extra
    for role, r in (spec.get("roles") or {}).items():
        extra = _rubric_text(rubrics_dir, r.get("rubrics") or [])
        prompts[role] = (r.get("prompt") or "").strip() + ("\n\n" + extra if extra else "")
    kind = spec.get("evidence", "tests")
    evidence = kind if kind == "tests" else f"{kind}:{spec['name']}"
    worker_roles = tuple(spec.get("worker_roles") or ())
    return Department(
        name=spec["name"], lead_role=spec.get("lead_role", "technical_manager"), oversight_role=spec.get("oversight_role", "technical_ceo"),
        role_prompts=prompts, plan_roles=tuple(spec.get("plan_roles") or ("codex_builder", "coding_worker", "debug_worker", "senior_engineer")),
        worker_roles=worker_roles, claude_roles=("technical_ceo", "technical_manager", "senior_engineer"),
        reassign_chain={k: list(v or []) for k, v in (spec.get("reassign_chain") or {}).items()}, evidence=evidence,
        default_worker_role=spec.get("default_worker_role", "codex_builder"), escalation_roles=worker_roles, rubrics_dir=rubrics_dir,
        min_rounds=int(spec.get("min_rounds", 16)), min_task_cap_usd=float(spec.get("min_task_cap_usd", 0.5)),
        direct_build=bool(spec.get("direct_build", True)), direct_task_class=str(spec.get("direct_task_class", "feature_coding")),
        description=str(spec.get("description") or ""), prompt_fns=make_prompt_fns(spec),
    )


def register_yaml_pack(dept_dir: Path) -> None:
    spec = load_spec(dept_dir)
    register(spec["name"], lambda d=dept_dir: build_from_yaml(d))
