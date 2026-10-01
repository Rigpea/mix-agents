"""Durable fleet state: task queue and runtime availability.

SQLite via the standard library; no ORM. Two tables:

- tasks: every unit of work, its tier, parent, status, and result pointer
- runtimes: availability of subscription runtimes with the *service-supplied*
  reset timestamp (never estimated). A runtime with unavailable_until in the
  future is skipped by the scheduler; tasks that need it are queued.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY, parent_id TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL,
  title TEXT NOT NULL, task_class TEXT NOT NULL, required_role TEXT NOT NULL,
  status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
  spec TEXT NOT NULL, result TEXT, error TEXT, blocked_on_runtime TEXT
);
CREATE INDEX IF NOT EXISTS tasks_status ON tasks(status);
CREATE TABLE IF NOT EXISTS objectives (
  id TEXT PRIMARY KEY, status TEXT NOT NULL, spec TEXT NOT NULL, plan TEXT, done TEXT, sandbox TEXT, branch TEXT,
  replans INTEGER NOT NULL DEFAULT 0, profile TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runtimes (
  name TEXT PRIMARY KEY, status TEXT NOT NULL, unavailable_until REAL,
  reason TEXT, limit_type TEXT, updated_at REAL NOT NULL
);
"""

TASK_STATUSES = ("queued", "running", "waiting_runtime", "needs_approval", "succeeded", "failed", "escalated", "cancelled")


@dataclass
class Task:
    title: str
    task_class: str              # feature_coding | bug_diagnosis | visual_qa | refactor | review | architecture ...
    required_role: str           # coding_worker | debug_worker | visual_worker | senior | manager | ceo
    spec: dict = field(default_factory=dict)
    parent_id: str | None = None
    id: str = field(default_factory=lambda: f"task-{uuid.uuid4().hex[:10]}")
    status: str = "queued"
    attempts: int = 0
    result: dict | None = None
    error: str | None = None
    blocked_on_runtime: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


@dataclass
class RuntimeStatus:
    name: str
    status: str                       # available | unavailable | unknown_reset
    unavailable_until: float | None   # epoch seconds, from the service; None if unknown
    reason: str | None = None
    limit_type: str | None = None
    updated_at: float = field(default_factory=time.time)

    def is_available(self, now: float | None = None) -> bool:
        now = now or time.time()
        if self.status == "available":
            return True
        if self.status == "unavailable" and self.unavailable_until is not None and now >= self.unavailable_until:
            return True
        return False

    def human(self) -> str:
        if self.is_available():
            return f"{self.name} available"
        if self.unavailable_until is None:
            return f"{self.name} unavailable — exact reset time could not be determined"
        local = datetime.fromtimestamp(self.unavailable_until).astimezone()
        return f"{self.name} unavailable — usage resets at {local.strftime('%-I:%M %p %Z on %b %-d')}"


class TaskStore:
    def __init__(self, path: Path | str = ":memory:"):
        self._path = str(path)
        self._lock = threading.RLock()
        if self._path != ":memory:":
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)

    # ---- tasks --------------------------------------------------------------
    def add(self, task: Task) -> Task:
        with self._lock:
            self._conn.execute(
                "INSERT INTO tasks (id,parent_id,created_at,updated_at,title,task_class,required_role,status,attempts,spec,result,error,blocked_on_runtime)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (task.id, task.parent_id, task.created_at, task.updated_at, task.title, task.task_class, task.required_role,
                 task.status, task.attempts, json.dumps(task.spec), json.dumps(task.result) if task.result is not None else None,
                 task.error, task.blocked_on_runtime))
            self._conn.commit()
        return task

    def get(self, task_id: str) -> Task | None:
        row = self._conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return self._row_to_task(row) if row else None

    def update(self, task: Task) -> None:
        task.updated_at = time.time()
        with self._lock:
            self._conn.execute(
                "UPDATE tasks SET updated_at=?, status=?, attempts=?, spec=?, result=?, error=?, blocked_on_runtime=? WHERE id=?",
                (task.updated_at, task.status, task.attempts, json.dumps(task.spec),
                 json.dumps(task.result) if task.result is not None else None, task.error, task.blocked_on_runtime, task.id))
            self._conn.commit()

    def list(self, status: str | None = None, required_role: str | None = None) -> list[Task]:
        q, args = "SELECT * FROM tasks", []
        conds = []
        if status:
            conds.append("status=?"); args.append(status)
        if required_role:
            conds.append("required_role=?"); args.append(required_role)
        if conds:
            q += " WHERE " + " AND ".join(conds)
        q += " ORDER BY created_at"
        return [self._row_to_task(r) for r in self._conn.execute(q, args).fetchall()]

    def next_runnable(self, available_roles: set[str]) -> Task | None:
        """Oldest queued task whose role is currently available, else None."""
        for t in self.list(status="queued"):
            if t.required_role in available_roles:
                return t
        for t in self.list(status="waiting_runtime"):
            if t.required_role in available_roles:
                return t
        return None

    @staticmethod
    def _row_to_task(r: sqlite3.Row) -> Task:
        return Task(id=r["id"], parent_id=r["parent_id"], created_at=r["created_at"], updated_at=r["updated_at"],
                    title=r["title"], task_class=r["task_class"], required_role=r["required_role"], status=r["status"],
                    attempts=r["attempts"], spec=json.loads(r["spec"]), result=json.loads(r["result"]) if r["result"] else None,
                    error=r["error"], blocked_on_runtime=r["blocked_on_runtime"])

    # ---- runtimes -------------------------------------------------------------
    def set_runtime(self, rs: RuntimeStatus) -> None:
        rs.updated_at = time.time()
        with self._lock:
            self._conn.execute(
                "INSERT INTO runtimes (name,status,unavailable_until,reason,limit_type,updated_at) VALUES (?,?,?,?,?,?)"
                " ON CONFLICT(name) DO UPDATE SET status=excluded.status, unavailable_until=excluded.unavailable_until,"
                " reason=excluded.reason, limit_type=excluded.limit_type, updated_at=excluded.updated_at",
                (rs.name, rs.status, rs.unavailable_until, rs.reason, rs.limit_type, rs.updated_at))
            self._conn.commit()

    def runtime(self, name: str) -> RuntimeStatus:
        r = self._conn.execute("SELECT * FROM runtimes WHERE name=?", (name,)).fetchone()
        if not r:
            return RuntimeStatus(name=name, status="available", unavailable_until=None)
        return RuntimeStatus(name=r["name"], status=r["status"], unavailable_until=r["unavailable_until"],
                             reason=r["reason"], limit_type=r["limit_type"], updated_at=r["updated_at"])

    def runtimes(self) -> list[RuntimeStatus]:
        return [self.runtime(r["name"]) for r in self._conn.execute("SELECT name FROM runtimes").fetchall()]


    # ---- objective checkpoints (resume support) --------------------------------------------------
    def save_objective(self, obj_id: str, *, status: str, spec: dict, plan: list | None = None, done: dict | None = None,
                       sandbox: str | None = None, branch: str | None = None, replans: int = 0, profile: str | None = None) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute("""INSERT INTO objectives (id,status,spec,plan,done,sandbox,branch,replans,profile,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET status=excluded.status, spec=excluded.spec, plan=COALESCE(excluded.plan, objectives.plan),
                  done=COALESCE(excluded.done, objectives.done), sandbox=COALESCE(excluded.sandbox, objectives.sandbox),
                  branch=COALESCE(excluded.branch, objectives.branch), replans=excluded.replans, profile=COALESCE(excluded.profile, objectives.profile),
                  updated_at=excluded.updated_at""",
                (obj_id, status, json.dumps(spec), json.dumps(plan) if plan is not None else None, json.dumps(done) if done is not None else None,
                 sandbox, branch, replans, profile, now, now))
            self._conn.commit()

    def get_objective(self, obj_id: str) -> dict | None:
        r = self._conn.execute("SELECT * FROM objectives WHERE id=?", (obj_id,)).fetchone()
        if not r:
            return None
        return {"id": r["id"], "status": r["status"], "spec": json.loads(r["spec"]), "plan": json.loads(r["plan"]) if r["plan"] else None,
                "done": json.loads(r["done"]) if r["done"] else {}, "sandbox": r["sandbox"], "branch": r["branch"], "replans": r["replans"],
                "profile": r["profile"], "created_at": r["created_at"], "updated_at": r["updated_at"]}

    def list_objectives(self, limit: int = 20) -> list[dict]:
        ids = [r["id"] for r in self._conn.execute("SELECT id FROM objectives ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()]
        return [self.get_objective(i) for i in ids]


class RuntimeAvailability:
    """Policy wrapper: mark unavailable from a service-supplied reset, never guess."""

    def __init__(self, store: TaskStore):
        self.store = store

    def mark_limited(self, name: str, *, resets_at: float | None, limit_type: str | None, reason: str) -> RuntimeStatus:
        rs = RuntimeStatus(name=name, status="unavailable" if resets_at else "unknown_reset",
                           unavailable_until=resets_at, reason=reason, limit_type=limit_type)
        self.store.set_runtime(rs)
        return rs

    def mark_available(self, name: str) -> RuntimeStatus:
        rs = RuntimeStatus(name=name, status="available", unavailable_until=None)
        self.store.set_runtime(rs)
        return rs

    def available(self, name: str, now: float | None = None) -> bool:
        rs = self.store.runtime(name)
        if rs.status == "unavailable" and rs.is_available(now):
            self.mark_available(name)       # reset time reached: reactivate exactly then
            return True
        return rs.is_available(now)

    def refresh_from_service(self, name: str, probe) -> RuntimeStatus:
        """probe() -> RateLimitInfo dict (allowed/allowed_warning) or raises RuntimeLimited(resets_at). Records exactly what
        the service said: available, or unavailable until the service-supplied reset, or unknown_reset."""
        from mix_agents.providers.claude_runtime import RuntimeLimited
        try:
            info = probe()
        except RuntimeLimited as e:
            return self.mark_limited(name, resets_at=e.resets_at, limit_type=e.limit_type, reason=f"probe: {e.detail}")
        return self.mark_available(name) if info is None or info.get("status") in (None, "allowed", "allowed_warning") \
            else self.mark_limited(name, resets_at=info.get("resets_at"), limit_type=info.get("rate_limit_type"), reason="probe")

    def seconds_until_available(self, name: str, now: float | None = None) -> float | None:
        rs = self.store.runtime(name)
        if rs.is_available(now):
            return 0.0
        if rs.unavailable_until is None:
            return None
        return max(0.0, rs.unavailable_until - (now or time.time()))

