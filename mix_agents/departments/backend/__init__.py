"""Backend department pack: services, APIs, data layers, auth, jobs and operations, built against the owner's resources
(FastAPI Best Practices, Zalando API guidelines, OWASP ASVS, the Full Stack FastAPI Template, the System Design Primer, MADR,
Superpowers, Spectral, Schemathesis, Testcontainers, the SRE Workbook, OpenTelemetry, Twelve-Factor, Monolith First, Stripe
idempotency). Same shape as the design department: roles.yaml, prompts, distilled checklists appended to the role prompts,
vendored sources pinned in VENDORED.yaml, and department evidence collected by the harness (audit.py)."""
from __future__ import annotations

from pathlib import Path

import yaml

from mix_agents.departments import Department, register
from mix_agents.departments.backend import prompts as P
from mix_agents.departments.engineering import prompts as ENG

HERE = Path(__file__).resolve().parent
RUBRICS_DIR = HERE / "rubrics"


def _rubric_text(names: tuple[str, ...]) -> str:
    out = []
    for name in names:
        p = RUBRICS_DIR / name
        if p.exists():
            out.append(p.read_text(encoding="utf-8").strip())
    return "\n\n".join(out)


def role_prompts() -> dict[str, str]:
    """Backend roles plus the shared Claude roles; the lead also carries the architecture and pattern checklists for planning."""
    out = {k: ENG.ROLE_PROMPTS[k] for k in ("technical_ceo", "technical_manager", "senior_engineer")}
    planner_extra = _rubric_text(P.PLANNER_RUBRICS)
    if planner_extra:
        out["technical_manager"] = out["technical_manager"] + "\n\nBackend department references for planning and evaluation:\n\n" + planner_extra
    for role, text in P.ROLE_PROMPTS.items():
        extra = _rubric_text(P.RUBRICS_BY_ROLE.get(role, ()))
        out[role] = text + ("\n\n" + extra if extra else "")
    for role in ("coding_worker", "debug_worker"):
        out[role] = ENG.ROLE_PROMPTS[role]
    return out


def build() -> Department:
    cfg = yaml.safe_load((HERE / "roles.yaml").read_text(encoding="utf-8"))
    return Department(
        name="backend", lead_role=cfg["lead_role"], oversight_role=cfg["oversight_role"], role_prompts=role_prompts(),
        plan_roles=tuple(cfg["plan_roles"]), worker_roles=tuple(cfg["worker_roles"]), claude_roles=tuple(cfg["claude_roles"]),
        reassign_chain={k: list(v or []) for k, v in cfg["reassign_chain"].items()}, evidence=cfg["evidence"],
        default_worker_role=cfg["default_worker_role"], escalation_roles=tuple(cfg["worker_roles"]),
        rubrics_dir=RUBRICS_DIR, min_rounds=int(cfg.get("min_rounds", 16)), min_task_cap_usd=float(cfg.get("min_task_cap_usd", 0.5)),
        direct_build=bool(cfg.get("direct_build", False)), direct_task_class=str(cfg.get("direct_task_class", "backend_api")),
        prompt_fns={"decompose": P.decompose_prompt, "review": P.review_prompt, "replan": ENG.replan_prompt,
                    "worker": P.worker_prompt_with_feedback, "plan_review": ENG.ceo_plan_review_prompt,
                    "integration": ENG.ceo_integration_prompt},
    )


register("backend", build)
