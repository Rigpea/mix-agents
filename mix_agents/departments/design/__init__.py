"""Design department pack (Phase A: roles, prompts, rubrics, catalogue; interview and build loop come in Phases B-C)."""
from __future__ import annotations

from pathlib import Path

import yaml

from mix_agents.departments import Department, register
from mix_agents.departments.design import prompts as P
from mix_agents.departments.engineering import prompts as ENG

HERE = Path(__file__).resolve().parent
RUBRICS_DIR = HERE / "rubrics"
CATALOGUE_DIR = HERE / "catalogue"


def role_prompts() -> dict[str, str]:
    """Design roles plus the shared Claude roles; each worker prompt carries its distilled checklist when vendored."""
    out = {k: ENG.ROLE_PROMPTS[k] for k in ("technical_ceo", "technical_manager", "senior_engineer")}
    for role, text in P.ROLE_PROMPTS.items():
        extra = []
        for name in P.RUBRICS_BY_ROLE.get(role, ()):
            p = RUBRICS_DIR / name
            if p.exists():
                extra.append(p.read_text(encoding="utf-8").strip())
        out[role] = text + ("\n\n" + "\n\n".join(extra) if extra else "")
    return out


DIRECT_BUILD_ENV = "MIX_DESIGN_DIRECT"   # "1": the whole objective goes to codex_builder in the worktree; the design audit and the board judge
                                         # (2026-10-08: the cheap frontend workers ran out of tool rounds twice and failed the audit twice on a
                                         # seven-page app UI, then hit the objective cap; the owner's backend rule applies: GPT builds, the board checks)


def build() -> Department:
    import os
    cfg = yaml.safe_load((HERE / "roles.yaml").read_text(encoding="utf-8"))
    prompts = role_prompts()
    direct = os.environ.get(DIRECT_BUILD_ENV, "").strip() in ("1", "true", "yes")
    if direct:
        prompts["codex_builder"] = (
            "You are the frontend builder (GPT via Codex) working directly in the repository worktree. Read DESIGN.md first and "
            "build to its tokens, type scale, components and Do's and Don'ts; every colour and font comes from it. After every "
            "attempt the harness renders the pages in headless Chrome, probes layout at 390/834/1440 px, checks tokens and runs a "
            "design audit; a rejection returns with those findings. Run the project's tests before finishing. Your sandbox has no network: "
            "never try to download a library, font or icon file; write 'NEEDS-ASSET: <url> -> <relative path>' in your result, use a "
            "marked local placeholder, and carry on; the operator fetches and records it.\n\n" + prompts["design.frontend"])
    return Department(
        name="design", lead_role=cfg["lead_role"], oversight_role=cfg["oversight_role"], role_prompts=prompts,
        plan_roles=(("codex_builder",) + tuple(cfg["plan_roles"])) if direct else tuple(cfg["plan_roles"]),
        worker_roles=tuple(cfg["worker_roles"]), claude_roles=tuple(cfg["claude_roles"]),
        reassign_chain={k: list(v or []) for k, v in cfg["reassign_chain"].items()}, evidence=cfg["evidence"],
        default_worker_role="codex_builder" if direct else cfg["default_worker_role"], escalation_roles=tuple(cfg["worker_roles"]),
        direct_build=direct, direct_task_class="frontend",
        rubrics_dir=RUBRICS_DIR, catalogue_dir=CATALOGUE_DIR, min_rounds=int(cfg.get("min_rounds", 24)),
        min_task_cap_usd=float(cfg.get("min_task_cap_usd", 1.0)),
        prompt_fns={"decompose": P.decompose_prompt, "review": P.review_prompt, "replan": ENG.replan_prompt,
                    "worker": P.worker_prompt_with_feedback, "plan_review": ENG.ceo_plan_review_prompt,
                    "integration": ENG.ceo_integration_prompt},
    )


register("design", build)
