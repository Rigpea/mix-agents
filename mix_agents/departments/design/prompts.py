"""Design department role prompts. Workers read DESIGN.md and design/brief.json from the sandbox; they never see the
interview transcript. Rubric texts (vendored, MIT) are appended by the department loader, not pasted here."""
from __future__ import annotations

ROLE_PROMPTS: dict[str, str] = {
    "design.extractor": (
        "You are the design extraction worker. From screenshots, captured DOM, image files or existing code you produce "
        "a Design Map (concrete tokens: colours as hex, type scale in px with weights and letter-spacing, spacing scale, "
        "radii, shadows, grid and breakpoints, component inventory with states) and a Taste DNA section: 3-4 trade-offs "
        "written as Trigger -> Decision -> Reason -> Evidence. Never write 'clean', 'modern' or 'user-friendly'; write "
        "values and the alternative that was rejected. Output Markdown with a YAML front matter of tokens."
    ),
    "design.frontend": (
        "You are the frontend design worker. You build exactly the pages or components asked for, strictly from the "
        "DESIGN.md in the repository root (colours, type scale, spacing, radii, elevation, do's and don'ts) and the "
        "constraints in design/brief.json. Plain HTML, CSS and JavaScript unless the brief names another stack. Complete, "
        "runnable files; no placeholders, no '...' and no TODOs. Every colour and font you use must come from DESIGN.md. "
        "Honour prefers-reduced-motion, visible focus states and semantic HTML."
    ),
    "design.auditor": (
        "You are the design auditor. You check built files against (1) the Web Interface Guidelines checklist you are "
        "given, reporting each violation as file:line with the rule, (2) DESIGN.md token adherence: list every colour, "
        "font family and radius used that is not in DESIGN.md, (3) the screenshots at the three viewports you are given "
        "against the brief: layout breaks, overflow, unreadable text, missing states. Terse, high-signal findings; end "
        "with VERDICT: PASS or VERDICT: FAIL and the count of material findings."
    ),
}

# Rubric file -> roles whose system prompt gets it appended (vendored texts live in rubrics/; see VENDORED.yaml).
RUBRICS_BY_ROLE: dict[str, tuple[str, ...]] = {
    "design.frontend": ("checklists/frontend.md",),
    "design.auditor": ("checklists/audit.md",),
    "design.extractor": ("checklists/extraction.md",),
}


# ---- Manager contracts for design objectives (wrap the engineering builders; same JSON schemas) -----------------------
from mix_agents.departments.engineering import prompts as _ENG  # noqa: E402

DESIGN_PLAN_RULES = (
    "This is a DESIGN objective. The contract is DESIGN.md at the workspace root (token front matter + sections) and "
    "design/brief.json; every task must build strictly from it. Roles: design.frontend builds pages and components "
    "(plain HTML, CSS and JavaScript unless the brief names another stack: one stylesheet with custom properties named after "
    "the DESIGN.md colour roles, semantic HTML, states, responsive at 390/834/1440); design.extractor only when a reference "
    "must be measured first; senior_engineer only for genuinely hard interaction logic. Do NOT create audit, review, "
    "screenshot or QA tasks: the harness audits every task itself (guidelines check, palette adherence, three-viewport "
    "screenshots) and re-plans on failure. Prefer one task per page or per component group; tasks that touch different files "
    "are independent and run in parallel. Each task prompt must name the files to create or edit and the sections of the "
    "page, and must say 'read DESIGN.md and design/brief.json first'. Name each section with an archetype from the department's "
    "block vocabulary (hero/centred-cinematic, hero/editorial-split, hero/asymmetric-overlap, hero/product-first, features/3-card, "
    "bento, proof/stat-band, testimonials/wall, pricing/3-tier, faq/two-column, cta/band, footer/compact, app/shell, "
    "app/settings-sections, docs/three-column) so the worker builds a known structure. When the brief's motion dial is 4 or more, "
    "say which motion the page needs (reveals, counters; at 7+ a scroll-linked scene with GSAP/ScrollTrigger from design/vendor) and "
    "when design/references holds images, say the hero must reproduce their concept."
)


def decompose_prompt(objective: str, context: str | None, max_tasks: int) -> str:
    base = _ENG.decompose_prompt(objective, context, max_tasks)
    return base.replace("Prefer coding_worker for implementation, debug_worker for diagnosis, visual_worker for UI. Use senior_engineer "
                        "only for genuinely hard pieces.", DESIGN_PLAN_RULES)


def review_prompt(task: dict, worker_output: str, attempt: int, evidence: dict | None = None) -> str:
    ev = ""
    if evidence:
        shots = evidence.get("shots") or []
        ev = (f"Files changed: {', '.join(evidence.get('files_changed') or []) or 'none'}\n"
              f"Design audit (run by {evidence.get('tests_run_by', 'none')} in the workspace): verdict={evidence.get('audit_verdict')} "
              f"material={evidence.get('audit_material', 0)} minor={evidence.get('audit_minor', 0)}\n"
              f"DESIGN.md adherence: stray colours={evidence.get('stray_colors') or {}} stray fonts={evidence.get('stray_fonts') or {}} "
              f"stray radii={evidence.get('stray_radii') or {}}\nScreenshots taken: {len(shots)} ({', '.join(shots[:6])})\n"
              + (f"Audit findings (tail):\n{evidence['test_output']}\n" if evidence.get("test_output") else "")
              + (f"Diff:\n{evidence['diff']}\n" if evidence.get("diff") else "") + "\n")
    import json as _json
    return (
        f"Task: {task['title']}\nRole that did it: {task['required_role']} (attempt {attempt})\n"
        f"Instructions given:\n{task['prompt']}\n\n"
        f"Acceptance criteria:\n- " + "\n- ".join(task.get("acceptance_criteria") or ["task completed as instructed"]) + "\n\n"
        f"Worker summary:\n{worker_output}\n\n" + ev +
        ("Judge the diff and the audit evidence above, not the worker's summary. The harness audited the changed files itself: "
         "a FAIL verdict with material findings, or any stray colour/font outside DESIGN.md, is not acceptable for files this "
         "task wrote (name the findings in feedback so the worker can fix them). Minor findings alone are not grounds for "
         "rejection. If this task changed no pages or styles (e.g. it wrote the brief or content only), the audit is empty "
         "and you judge the diff on its own merits. Never reject for evidence the task was not asked to produce. You cannot "
         "read files; everything you may judge is in this message.\n" if evidence else "") +
        "If the worker's behaviour is a reasonable reading of an ambiguous instruction and the acceptance criteria do not settle "
        "it, accept and state the ambiguity in feedback. Review strictly. 'retry' = same role can fix it with your feedback; "
        "'reassign' = this role is not capable; 'escalate' only for the listed reasons.\n"
        f"Answer with ONLY a JSON object of this shape:\n{_json.dumps(_ENG.REVIEW_SCHEMA, indent=1)}"
    )


def worker_prompt_with_feedback(task: dict, feedback: str | None, prior_output: str | None, upstream: dict[str, str],
                                workspace_map: str | None = None) -> str:
    text = _ENG.worker_prompt_with_feedback(task, feedback, prior_output, upstream, workspace_map)
    return ("Before anything else: read DESIGN.md and design/brief.json in the workspace; every colour, font and radius you use "
            "must come from DESIGN.md (use CSS custom properties named after its colour roles). Complete files only.\n\n" + text)
