"""Compatibility shim: the engineering department owns these prompts now (mix_agents.departments.engineering.prompts).
Kept so existing imports (`from mix_agents.agents.prompts import ...`) stay valid; see docs/ARCHITECTURE.md (departments)."""
from mix_agents.departments.engineering.prompts import *  # noqa: F401,F403
from mix_agents.departments.engineering.prompts import (ANSWER_SYSTEM, DECOMPOSE_SCHEMA, PLAN_REVIEW_SCHEMA,  # noqa: F401
    REVIEW_SCHEMA, ROLE_PROMPTS, SCREENER_SYSTEM, ceo_integration_prompt, ceo_plan_review_prompt, decompose_prompt,
    replan_prompt, review_prompt, worker_prompt_with_feedback)
