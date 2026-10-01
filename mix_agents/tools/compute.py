"""Computed answers for quantitative questions (maths, counting, probabilities).

Measured (improve cycle 7): the cheap answer path guessed a Collatz count wrong and the screener cannot check arithmetic.
answer_with_compute() gives the answering model a throwaway sandbox with write_file + run_command (python only) so it
computes the result and reports it, then removes the sandbox. Used by the chat front desk and the benchmark's pipeline
arm for task_class maths_reasoning, so the benchmark measures the production path.
"""
from __future__ import annotations

from mix_agents.providers import Message
from mix_agents.tools.sandbox import Sandbox
from mix_agents.tools.worker_tools import ToolRunner

COMPUTE_SYSTEM = ("You answer quantitative questions by COMPUTING, not guessing. You have write_file and run_command in an empty "
                  "scratch workspace: write a short Python script (or use python3 -c) that computes the result exactly, run it, and "
                  "check the output. Then give brief reasoning and end with a final line exactly of the form 'ANSWER: <value>' with no markdown "
                  "formatting around it. "
                  "If the question is not computable, say so and answer from reasoning.")


def answer_with_compute(router, prompt: str, *, task_id: str, task_class: str = "maths_reasoning", capability: str = "debug_worker",
                        max_tokens: int = 8192, max_rounds: int = 6, source: str = "fleet", parent_task_id: str | None = None):
    """Returns (text, record). The scratch sandbox is removed afterwards even on error."""
    sb = Sandbox.temp(prefix="mix-compute-")
    try:
        tr = ToolRunner(sb, allowed={"write_file", "run_command"}, default_timeout=60)
        res, rec = router.complete_with_tools(capability, [Message("system", COMPUTE_SYSTEM), Message("user", prompt)],
                                              tools=tr.specs(), tool_executor=tr.call, task_id=task_id, task_class=task_class,
                                              parent_task_id=parent_task_id, max_tokens=max_tokens, max_rounds=max_rounds, source=source)
        return (res.content or ""), rec
    finally:
        sb.remove()
