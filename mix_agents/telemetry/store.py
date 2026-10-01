"""SQLite telemetry store with the queries the dashboard and adaptive routing need.

Same write/read_all interface as the JSONL TelemetrySink, plus:
- summary(by=("capability","model")) -> success rate, cost, latency per group
- by_task_class(), by_objective(), recent(n)
Every number comes from recorded executions; nothing is estimated here.
"""
from __future__ import annotations

import time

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
  manager_verdict TEXT, manager_score REAL, escalation_reason TEXT, final_status TEXT, runtime_kind TEXT, error TEXT,
  source TEXT DEFAULT 'fleet', score REAL, nominal_cost_usd REAL
);
CREATE TABLE IF NOT EXISTS activity (
  task_id TEXT PRIMARY KEY, objective_id TEXT, role TEXT, model TEXT, status TEXT, detail TEXT,
  started_at REAL, updated_at REAL, tool_calls INTEGER DEFAULT 0, cost_usd REAL
);
CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY AUTOINCREMENT, capability TEXT, task_class TEXT, text TEXT, count INTEGER NOT NULL DEFAULT 1,
  origin TEXT, updated_at REAL, UNIQUE(capability, task_class, text)
);
CREATE INDEX IF NOT EXISTS ex_task ON executions(task_id);
CREATE INDEX IF NOT EXISTS ex_parent ON executions(parent_task_id);
CREATE INDEX IF NOT EXISTS ex_cap_model ON executions(capability, model);
"""
COLS = ["task_id", "parent_task_id", "agent_id", "agent_role", "capability", "model", "provider", "task_class", "started_at",
        "ended_at", "latency_s", "input_tokens", "cached_tokens", "output_tokens", "cost_usd", "cost_source", "retries",
        "tool_calls", "files_changed", "tests_executed", "tests_passed", "tests_failed", "manager_verdict", "manager_score",
        "escalation_reason", "final_status", "runtime_kind", "error", "source", "score", "nominal_cost_usd"]


SUCCESS_SCORE = 0.8   # a measured score below this is a failure for routing purposes (same bar as the benchmark's rubric pass)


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
            have = {r[1] for r in self._conn.execute("PRAGMA table_info(executions)").fetchall()}
            for col, decl in (("source", "TEXT DEFAULT 'fleet'"), ("score", "REAL"), ("nominal_cost_usd", "REAL")):
                if col not in have:
                    self._conn.execute(f"ALTER TABLE executions ADD COLUMN {col} {decl}")
            self._conn.commit()

    def write(self, rec: ExecutionRecord) -> None:
        d = json.loads(rec.to_json())
        d["files_changed"] = json.dumps(d.get("files_changed") or [])
        with self._lock:
            self._conn.execute(f"INSERT INTO executions ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                               [d.get(c) for c in COLS])
            self._conn.commit()

    def _rows(self, sql: str, args: tuple = ()) -> list[dict]:
        return [dict(r) for r in self._conn.execute(sql, args).fetchall()]

    def provider_stats(self, model: str, *, window_s: int = 7 * 86400) -> list[dict]:
        """Per-host latency for one model (API rows only, every source incl. tool rounds). Host names are stored as
        'openrouter/<Host>'; the gateway prefix is stripped so the result can be passed back as provider.ignore."""
        rows = self._rows("""SELECT provider, COUNT(*) AS n, AVG(latency_s) AS avg_latency_s, MAX(latency_s) AS max_latency_s,
                                    AVG(COALESCE(cost_usd,0)) AS avg_cost_usd
                             FROM executions WHERE model=? AND runtime_kind='api' AND provider IS NOT NULL
                               AND started_at >= ? GROUP BY provider""", (model, time.time() - window_s))
        out = []
        for r in rows:
            name = (r["provider"] or "").split("/", 1)[-1]
            if not name or name == "openrouter":
                continue
            out.append({"provider": name, "n": r["n"], "avg_latency_s": round(r["avg_latency_s"] or 0.0, 2),
                        "max_latency_s": round(r["max_latency_s"] or 0.0, 1), "avg_cost_usd": round(r["avg_cost_usd"] or 0.0, 6)})
        return sorted(out, key=lambda x: x["avg_latency_s"])

    def read_all(self) -> list[dict]:
        rows = self._rows("SELECT * FROM executions ORDER BY id")
        for r in rows:
            r["files_changed"] = json.loads(r["files_changed"] or "[]")
        return rows

    def recent(self, n: int = 20) -> list[dict]:
        return self._rows("SELECT * FROM executions ORDER BY id DESC LIMIT ?", (n,))

    def summary(self, by: tuple[str, ...] = ("capability", "model"), task_class: str | None = None,
                include_rounds: bool = False) -> list[dict]:
        """Per-group outcomes. Per-round tool-loop rows are excluded by default so one task = one run."""
        cols = ", ".join(by)
        conds, args = [], []
        if task_class:
            conds.append("task_class = ?"); args.append(task_class)
        if not include_rounds:
            conds.append("COALESCE(source,'fleet') != 'round'")
        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        args = tuple(args)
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

    def set_verdict(self, task_id: str, verdict: str, score: float | None, role: str | None = None) -> None:
        """Attach the Manager's verdict to the latest successful execution of the task BY THE EXECUTING ROLE.

        The Manager's own review call is recorded under the same task id, so the row must be selected by
        role (and never a per-round row), otherwise the verdict lands on the reviewer's row and the
        executing model's statistics never see rejections."""
        cond = "task_id=? AND final_status='succeeded' AND COALESCE(source,'fleet') != 'round'"
        args: list = [task_id]
        if role:
            cond += " AND agent_role=?"; args.append(role)
        else:
            cond += " AND runtime_kind='api'"
        with self._lock:
            self._conn.execute(f"""UPDATE executions SET manager_verdict=?, manager_score=? WHERE id = (
                SELECT id FROM executions WHERE {cond} ORDER BY id DESC LIMIT 1)""", (verdict, score, *args))
            self._conn.commit()

    def set_score(self, task_id: str, score: float, role: str | None = None) -> None:
        """Attach a measured score (hidden tests / exact answer / rubric) to the latest non-round row of a task,
        optionally restricted to the executing role, so benchmark outcomes count in the adaptive ranking."""
        cond = "task_id=? AND COALESCE(source,'fleet') != 'round'"
        args: list = [task_id]
        if role:
            cond += " AND agent_role=?"; args.append(role)
        with self._lock:
            self._conn.execute(f"""UPDATE executions SET score=? WHERE id = (
                SELECT id FROM executions WHERE {cond} ORDER BY id DESC LIMIT 1)""", (score, *args))
            self._conn.commit()

    # ---- data for adaptive routing ---------------------------------------------------------------
    def model_stats(self, capability: str | None, task_class: str | None = None) -> dict[str, dict]:
        """Per-model outcome counts for ranking. A run counts as a success only if it finished, was not
        rejected by the Manager (verdict retry/reassign), and any measured score is >= SUCCESS_SCORE (the benchmark's
        rubric pass bar; hidden-test and exact-answer runs score 0/1 or a fraction). Per-round tool-loop
        rows (source='round') are excluded."""
        where = "WHERE source IN ('fleet','eval','bench') AND runtime_kind='api'"
        args: list = []
        if capability:   # None = this task class under ANY capability label (a model's skill on a class transfers)
            where += " AND capability=?"; args.append(capability)
        if task_class:
            where += " AND task_class=?"; args.append(task_class)
        rows = self._rows(f"""
            SELECT model, COUNT(*) AS n,
                   SUM(CASE WHEN final_status='succeeded' AND COALESCE(manager_verdict,'accept') NOT IN ('retry','reassign')
                                 AND COALESCE(score,1.0) >= {SUCCESS_SCORE} THEN 1 ELSE 0 END) AS successes,
                   AVG(COALESCE(cost_usd,0)) AS avg_cost_usd, AVG(latency_s) AS avg_latency_s, AVG(score) AS avg_score
            FROM executions {where} GROUP BY model""", tuple(args))
        return {r["model"]: r for r in rows}

    # ---- lessons: review rejections and eval failures that shape future prompts ------------------------
    def add_lesson(self, capability: str, task_class: str | None, text: str, origin: str = "review") -> None:
        text = " ".join((text or "").split())[:300]
        if not text:
            return
        import time as _t
        with self._lock:
            self._conn.execute("""INSERT INTO lessons (capability, task_class, text, count, origin, updated_at) VALUES (?,?,?,1,?,?)
                ON CONFLICT(capability, task_class, text) DO UPDATE SET count=count+1, updated_at=excluded.updated_at""",
                               (capability, task_class or "", text, origin, _t.time()))
            self._conn.commit()

    def top_lessons(self, capability: str, task_class: str | None = None, k: int = 5) -> list[dict]:
        rows = self._rows("""SELECT capability, task_class, text, count, origin FROM lessons
                             WHERE capability=? AND (task_class=? OR task_class='') ORDER BY count DESC, updated_at DESC LIMIT ?""",
                          (capability, task_class or "", k))
        return rows

    # ---- live activity (what each agent is doing right now) ----------------------------------------
    def set_activity(self, task_id: str, *, role: str, model: str | None, status: str, detail: str = "",
                     objective_id: str | None = None, tool_calls: int = 0, cost_usd: float | None = None) -> None:
        import time as _t
        now = _t.time()
        with self._lock:
            self._conn.execute("""INSERT INTO activity (task_id, objective_id, role, model, status, detail, started_at, updated_at, tool_calls, cost_usd)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(task_id) DO UPDATE SET role=excluded.role, model=COALESCE(excluded.model, activity.model),
                  status=excluded.status, detail=excluded.detail, updated_at=excluded.updated_at,
                  objective_id=COALESCE(excluded.objective_id, activity.objective_id),
                  tool_calls=excluded.tool_calls, cost_usd=COALESCE(excluded.cost_usd, activity.cost_usd)""",
                               (task_id, objective_id, role, model, status, detail[:300], now, now, tool_calls, cost_usd))
            self._conn.commit()

    def activities(self, since_s: float = 3600) -> list[dict]:
        import time as _t
        return self._rows("SELECT * FROM activity WHERE updated_at >= ? ORDER BY (status='running') DESC, updated_at DESC",
                          (_t.time() - since_s,))
