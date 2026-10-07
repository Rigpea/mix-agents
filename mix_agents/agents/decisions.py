"""Persistent log of every board evaluation: what was evaluated, what each seat said, how it was resolved.

Owner's requirement 2026-10-07: "make sure evaluations are also being saved somewhere and we know what each evaluation is
evaluating". The telemetry rows (runtime_kind=board) carry the outcome counts; this JSONL carries the content:

  {"ts", "stage": plan | evaluate | sign_off | answer, "objective_id", "task_id", "subject": <what was judged>,
   "seats": {role: <that seat's position>}, "rounds", "outcome", "note", "final": <what was decided>}

One line per decision, append-only, under state/local (git-ignored). `fleet.py decisions` prints the recent ones.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from mix_agents import settings

DEFAULT_PATH = settings.STATE_DIR / "board_decisions.jsonl"


def default_path() -> Path:
    """MIX_DECISIONS_PATH overrides the location (the test suite points it at a temp dir so fakes never pollute the real log)."""
    import os
    return Path(os.environ["MIX_DECISIONS_PATH"]) if os.environ.get("MIX_DECISIONS_PATH") else DEFAULT_PATH


def _trim(v: Any, n: int = 1500) -> Any:
    if isinstance(v, str):
        return v if len(v) <= n else v[:n] + f"... [{len(v) - n} more chars]"
    if isinstance(v, dict):
        return {k: _trim(x, n) for k, x in v.items()}
    if isinstance(v, list):
        return [_trim(x, n) for x in v[:40]]
    return v


class DecisionLog:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else default_path()
        self._lock = threading.Lock()

    def write(self, *, stage: str, outcome: str, rounds: int, seats: dict[str, Any], subject: Any, final: Any,
              objective_id: str | None = None, task_id: str | None = None, note: str = "") -> dict:
        row = {"ts": time.time(), "stage": stage, "objective_id": objective_id, "task_id": task_id, "subject": _trim(subject),
               "seats": _trim(seats), "rounds": rounds, "outcome": outcome, "note": note, "final": _trim(final)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True, default=str) + "\n")
        return row

    def read(self, last: int = 20, *, objective_id: str | None = None, stage: str | None = None) -> list[dict]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if objective_id and d.get("objective_id") != objective_id:
                continue
            if stage and d.get("stage") != stage:
                continue
            rows.append(d)
        return rows[-last:]


def describe(d: dict) -> str:
    """One readable paragraph per decision for the CLI."""
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(d.get("ts", 0)))
    head = f"{when}  {d['stage']:9s} {d['outcome']:13s} rounds={d.get('rounds', 0)}  obj={d.get('objective_id') or '-'}  task={d.get('task_id') or '-'}"
    subj = d.get("subject")
    if isinstance(subj, dict):
        subj_s = "; ".join(f"{k}: {str(v)[:160]}" for k, v in subj.items())
    else:
        subj_s = str(subj)[:300]
    lines = [head, f"    evaluating: {subj_s}"]
    for role, pos in (d.get("seats") or {}).items():
        lines.append(f"    {role:18s} {str(pos)[:300]}")
    if d.get("note"):
        lines.append(f"    note: {d['note'][:200]}")
    lines.append(f"    final: {str(d.get('final'))[:300]}")
    return "\n".join(lines)
