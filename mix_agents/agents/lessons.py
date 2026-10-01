"""Lessons: turn reviewer rejections and eval failures into prompt guidance.

The Manager's rejection feedback and the harness's hidden-test failures are
stored per (capability, task_class). The most frequent ones are injected
into the worker's system prompt for the next task of that kind, so what the
fleet learned in review actually changes what workers do next.
"""
from __future__ import annotations


def lessons_block(telemetry, capability: str, task_class: str | None, k: int = 5) -> str:
    if not hasattr(telemetry, "top_lessons"):
        return ""
    rows = telemetry.top_lessons(capability, task_class, k)
    if not rows:
        return ""
    lines = [f"- ({r['count']}x) {r['text']}" for r in rows]
    return ("\n\nLessons from previous reviews and evaluations of this kind of task. Avoid repeating these mistakes:\n"
            + "\n".join(lines))


def record_rejection(telemetry, capability: str, task_class: str | None, feedback: str, origin: str = "review") -> None:
    if hasattr(telemetry, "add_lesson") and feedback:
        telemetry.add_lesson(capability, task_class, feedback, origin=origin)
