"""Cheap verification pass for answers (explanations, designs) before they are returned.

Measured (improve cycles 14-17): the cheap answer path's misses were material technical errors (a wrong lock level, a
code snippet that deletes a key on any exception) that the lenient "is this complete?" screener accepted. This pass asks
a cheap reviewer for MATERIAL errors using the same definition as the benchmark judge, and if any are found, asks the
answering capability for one revision that fixes exactly those. One or two cheap calls; no frontier tokens.
Used by the chat front desk and the benchmark's pipeline arm, so the benchmark measures the production path.
"""
from __future__ import annotations

from mix_agents.agents.manager import parse_json_block
from mix_agents.budgets import BudgetExceeded
from mix_agents.providers import Message
from mix_agents.providers.base import ProviderError
from mix_agents.routing import NoEligibleCandidate

VERIFY_SYSTEM = ("You are a strict technical reviewer. Read the question and the answer. List MATERIAL errors only: statements an "
                 "engineer acting on them would build or decide something wrong (wrong mechanism, wrong guarantee, wrong "
                 "recommendation, buggy code). Omissions, style, history and alternative valid designs are not errors. Answer with "
                 "ONLY JSON: {\"errors\": [\"<= 20 words each\", ...], \"missing\": [\"<= 12 words each, at most 3\"]}")


def verify_and_revise(router, prompt: str, answer: str, *, task_id: str, task_class: str, answer_capability: str = "front_desk",
                      reviewer_capability: str = "reviewer", max_tokens: int | None = None, source: str = "fleet") -> tuple[str, dict]:
    """Returns (final_answer, info). info: {"errors": [...], "missing": [...], "revised": bool}. Never raises on reviewer
    failure: the original answer is returned with revised=False."""
    info: dict = {"errors": [], "missing": [], "revised": False}
    try:
        res, _ = router.complete(reviewer_capability, [Message("system", VERIFY_SYSTEM),
                                                       Message("user", f"Question:\n{prompt}\n\nAnswer:\n{answer[:12000]}")],
                                 task_id=task_id, task_class="verify", source=source)
        d = parse_json_block(res.content or "")
        info["errors"] = [str(e) for e in (d.get("errors") or []) if str(e).strip()][:6]
        info["missing"] = [str(m) for m in (d.get("missing") or []) if str(m).strip()][:3]
    except (NoEligibleCandidate, ProviderError, ValueError):
        return answer, info
    except BudgetExceeded:
        raise
    if not info["errors"] and not info["missing"]:
        return answer, info
    fix = "\n".join(f"- {e}" for e in info["errors"]) or "- (none)"
    add = "\n".join(f"- {m}" for m in info["missing"]) or "- (none)"
    msgs = [Message("system", "You are a precise expert. Revise your answer to fix exactly the listed material errors and cover the "
                              "listed gaps. Keep everything else intact (do not shorten or drop sections) and return the complete "
                              "corrected answer only."),
            Message("user", f"Question:\n{prompt}\n\nYour previous answer:\n{answer}\n\nMaterial errors found:\n{fix}\n\nMissing:\n{add}")]
    try:
        res2, _ = router.complete(answer_capability, msgs, task_id=task_id, task_class=task_class, max_tokens=max_tokens, source=source)
    except (NoEligibleCandidate, ProviderError):
        return answer, info
    if (res2.content or "").strip():
        info["revised"] = True
        return res2.content, info
    return answer, info
