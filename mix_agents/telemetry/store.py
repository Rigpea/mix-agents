"""SQLite telemetry store with the queries the dashboard and adaptive routing need.

Same write/read_all interface as the JSONL TelemetrySink, plus:
- summary(by=("capability","model")) -> success rate, cost, latency per group
- by_task_class(), by_objective(), recent(n)
Every number comes from recorded executions; nothing is estimated here.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .schema import ExecutionRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS executions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id TEXT, parent_task_id TEXT, agent_id TEXT, agent_role TEXT, capability TEXT, model TEXT, provider TEXT,
  task_class TEXT, started_at REAL, ended_at REAL, latency_s REAL,
  input_tokens INTEGER, cached_tokens INTEGER, output_tokens INTEGER, cost_usd REAL, cost_source TEXT,
  retries INTEGER, tool_calls INTEGER, files_changed TEXT, tests_executed INTEGER, tests_passed INTEGER, tests_failed INTEGER,
  manager_verdict TEXT, manager_score REAL, escalation_reason TEXT, final_status TEXT, runtime_kind TEXT, error TEXT
);
CREATE INDEX IF NOT EXISTS ex_task ON executions(task_id);
CREATE INDEX IF NOT EXISTS ex_parent ON executions(parent_task_id);
CREATE INDEX IF NOT EXISTS ex_cap_model ON executions(capability, model);
"""
COLS = ["task_id", "parent_task_id", "agent_id", "agent_role", "capability", "model", "provider", "task_class", "started_at",
        "ended_at", "latency_s", "input_tokens", "cached_tokens", "output_tokens", "cost_usd", "cost_source", "retries",
        "tool_calls", "files_changed", "tests_executed", "tests_passed", "tests_failed", "manager_verdict", "manager_score",
        "escalation_reason", "final_status", "runtime_kind", "error"]


class TelemetryStore:
    def __init__(self, path: Path | str = ":memory:"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    def write(self, rec: ExecutionRecord) -> None:
        d = json.loads(rec.to_json())
        d["files_changed"] = json.dumps(d.get("files_changed") or [])
        with self._lock:
            self._conn.execute(f"INSERT INTO executions ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                               [d.get(c) for c in COLS])
            self._conn.commit()

    def _rows(self, sql: str, args: tuple = ()) -> list[dict]:
        return [dict(r) for r in self._conn.execute(sql, args).fetchall()]

    def read_all(self) -> list[dict]:
        rows = self._rows("SELECT * FROM executions ORDER BY id")
        for r in rows:
            r["files_changed"] = json.loads(r["files_changed"] or "[]")
        return rows

    def recent(self, n: int = 20) -> list[dict]:
        return self._rows("SELECT * FROM executions ORDER BY id DESC LIMIT ?", (n,))

    def summary(self, by: tuple[str, ...] = ("capability", "model"), task_class: str | None = None) -> list[dict]:
        cols = ", ".join(by)
        where = "WHERE task_class = ?" if task_class else ""
        args = (task_class,) if task_class else ()
        return self._rows(f"""
            SELECT {cols}, COUNT(*) AS runs,
                   SUM(CASE WHEN final_status='succeeded' THEN 1 ELSE 0 END) AS succeeded,
                   ROUND(1.0*SUM(CASE WHEN final_status='succeeded' THEN 1 ELSE 0 END)/COUNT(*), 3) AS success_rate,
                   ROUND(SUM(COALESCE(cost_usd,0)), 6) AS cost_usd, ROUND(AVG(COALESCE(cost_usd,0)), 6) AS avg_cost_usd,
                   ROUND(AVG(latency_s), 3) AS avg_latency_s, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                   SUM(tool_calls) AS tool_calls, SUM(tests_passed) AS tests_passed, SUM(tests_failed) AS tests_failed,
                   AVG(manager_score) AS avg_manager_score
            FROM executions {where} GROUP BY {cols} ORDER BY runs DESC""", args)

    def by_task_class(self) -> list[dict]:
        return self.summary(by=("task_class", "capability", "model"))

    def by_objective(self) -> list[dict]:
        return self._rows("""
            SELECT parent_task_id AS objective_id, COUNT(*) AS runs, ROUND(SUM(COALESCE(cost_usd,0)),6) AS cost_usd,
                   SUM(CASE WHEN final_status='succeeded' THEN 1 ELSE 0 END) AS succeeded,
                   SUM(CASE WHEN runtime_kind='subscription' THEN 1 ELSE 0 END) AS subscription_calls
            FROM executions WHERE parent_task_id IS NOT NULL GROUP BY parent_task_id ORDER BY MAX(id) DESC""")

    def set_verdict(self, task_id: str, verdict: str, score: float | None) -> None:
        """Attach the Manager's verdict to the latest successful execution of a task."""
        with self._lock:
            self._conn.execute("""UPDATE executions SET manager_verdict=?, manager_score=? WHERE id = (
                SELECT id FROM executions WHERE task_id=? AND final_status='succeeded' ORDER BY id DESC LIMIT 1)""",
                               (verdict, score, task_id))
            self._conn.commit()
