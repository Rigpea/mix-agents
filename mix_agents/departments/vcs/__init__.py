"""VCS (Git & Release) department pack: the Git Manager role with the distilled checklists (Conventional Commits, SemVer,
Keep a Changelog, GitHub Flow and rulesets, gh, gitleaks, pre-commit, actionlint, Actions secure use, Release Please,
Changesets, git-cliff, Git Town; notes for Pro Git, git-worktree, trunk-based development, GitButler, Renovate) and the
vendored sources pinned in VENDORED.yaml. The enforcement lives in mix_agents/git_ops (docs/git-department/)."""
from __future__ import annotations

from pathlib import Path

import yaml

from mix_agents.departments import Department, register
from mix_agents.departments.engineering import prompts as ENG
from mix_agents.departments.vcs import prompts as P

HERE = Path(__file__).resolve().parent
RUBRICS_DIR = HERE / "rubrics"


def role_prompts() -> dict[str, str]:
    out = {k: ENG.ROLE_PROMPTS[k] for k in ("technical_ceo", "technical_manager", "senior_engineer")}
    for role, text in P.ROLE_PROMPTS.items():
        extra = []
        for name in P.RUBRICS_BY_ROLE.get(role, ()):
            p = RUBRICS_DIR / name
            if p.exists():
                extra.append(p.read_text(encoding="utf-8").strip())
        out[role] = text + ("\n\n" + "\n\n".join(extra) if extra else "")
    return out


def build() -> Department:
    cfg = yaml.safe_load((HERE / "roles.yaml").read_text(encoding="utf-8"))
    return Department(
        name="vcs", lead_role=cfg["lead_role"], oversight_role=cfg["oversight_role"], role_prompts=role_prompts(),
        plan_roles=tuple(cfg.get("plan_roles") or ()), worker_roles=tuple(cfg.get("worker_roles") or ()),
        claude_roles=tuple(cfg["claude_roles"]), reassign_chain={}, evidence=cfg.get("evidence", "tests"),
        default_worker_role=cfg.get("default_worker_role", "git_manager"), rubrics_dir=RUBRICS_DIR,
        prompt_fns={"decompose": ENG.decompose_prompt, "review": ENG.review_prompt, "replan": ENG.replan_prompt,
                    "worker": ENG.worker_prompt_with_feedback, "plan_review": ENG.ceo_plan_review_prompt,
                    "integration": ENG.ceo_integration_prompt},
    )


register("vcs", build)
