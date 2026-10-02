"""Engineering department: the original fleet. Loading it reproduces the pre-department behaviour exactly."""
from __future__ import annotations

from mix_agents.departments import Department, register
from mix_agents.departments.engineering import prompts as P

WORKER_ROLES = ("coding_worker", "debug_worker", "visual_worker", "eval_worker")
CLAUDE_ROLES = ("technical_ceo", "technical_manager", "senior_engineer")
PLAN_ROLES = ("coding_worker", "debug_worker", "visual_worker", "senior_engineer")
REASSIGN_CHAIN = {"coding_worker": ["senior_engineer"], "debug_worker": ["coding_worker", "senior_engineer"],
                  "visual_worker": ["coding_worker", "senior_engineer"], "eval_worker": [], "senior_engineer": []}


def build() -> Department:
    return Department(
        name="engineering", lead_role="technical_manager", oversight_role="technical_ceo",
        role_prompts=dict(P.ROLE_PROMPTS), plan_roles=PLAN_ROLES, worker_roles=WORKER_ROLES, claude_roles=CLAUDE_ROLES,
        reassign_chain={k: list(v) for k, v in REASSIGN_CHAIN.items()}, evidence="tests",
        default_worker_role="coding_worker", escalation_roles=("coding_worker", "debug_worker", "visual_worker"),
        prompt_fns={"decompose": P.decompose_prompt, "review": P.review_prompt, "replan": P.replan_prompt,
                    "worker": P.worker_prompt_with_feedback, "plan_review": P.ceo_plan_review_prompt,
                    "integration": P.ceo_integration_prompt},
    )


register("engineering", build)
