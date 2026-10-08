"""Durable state of the Git Manager (GIT-014, GIT-002/015): the operation audit and the workspace registry, in SQLite under
state/local/git_ops.sqlite3. Every operation id is unique; replay looks here first (idempotency)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from mix_agents import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS git_operations (
  operation_id TEXT PRIMARY KEY, ts REAL NOT NULL, duration_s REAL, task_id TEXT, objective_id TEXT, repo TEXT, worktree TEXT,
  operation TEXT NOT NULL, tier TEXT, status TEXT NOT NULL, before_sha TEXT, after_sha TEXT, files TEXT, commit_ids TEXT,
  error TEXT, approval_proof TEXT, next_action TEXT, detail TEXT
);
CREATE INDEX IF NOT EXISTS git_ops_obj ON git_operations(objective_id);
CREATE TABLE IF NOT EXISTS git_workspaces (
  worktree TEXT PRIMARY KEY, repo TEXT NOT NULL, branch TEXT NOT NULL, objective_id TEXT, owner TEXT, base_sha TEXT,
  created_at REAL NOT NULL, last_used REAL NOT NULL, integrated INTEGER NOT NULL DEFAULT 0, removed_at REAL, note TEXT
);
"""


@dataclass
class GitOperationResult:
    operation_id: str
    operation: str
    status: str                                   # success | blocked | needs_review | conflict | failed | noop
    task_id: str | None = None
    objective_id: str | None = None
    repo: str | None = None
    worktree: str | None = None
    tier: str = "low"
    previous_ref_sha: str | None = None
    resulting_ref_sha: str | None = None
    files_changed: list[str] = field(default_factory=list)
    commit_ids: list[str] = field(default_factory=list)
    pr_url: str | None = None
    checks: list[dict] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    secret_scan: dict = field(default_factory=dict)
    approval_proof: str | None = None
    next_action: str = ""
    error: str | None = None
    detail: dict = field(default_factory=dict)
    audit_event_id: str | None = None
    duration_s: float = 0.0

    def as_dict(self) -> dict:
        return asdict(self)

    def human(self) -> str:
        s = f"git {self.operation}: {self.status}"
        if self.commit_ids:
            s += f" {', '.join(c[:10] for c in self.commit_ids)}"
        if self.error:
            s += f" ({self.error[:160]})"
        if self.next_action:
            s += f" -> {self.next_action}"
        return s


def default_path() -> Path:
    import os
    return Path(os.environ["MIX_GIT_OPS_DB"]) if os.environ.get("MIX_GIT_OPS_DB") else settings.STATE_DIR / "git_ops.sqlite3"


class GitAudit:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    # ---- operations ------------------------------------------------------------------------------------------------------------
    def record(self, r: GitOperationResult) -> GitOperationResult:
        r.audit_event_id = r.audit_event_id or f"gitev-{int(time.time() * 1000)}"
        with self._lock:
            self._conn.execute("""INSERT OR REPLACE INTO git_operations (operation_id, ts, duration_s, task_id, objective_id, repo, worktree, operation, tier,
                status, before_sha, after_sha, files, commit_ids, error, approval_proof, next_action, detail) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (r.operation_id, time.time(), r.duration_s, r.task_id, r.objective_id, r.repo, r.worktree, r.operation, r.tier, r.status,
                 r.previous_ref_sha, r.resulting_ref_sha, json.dumps(r.files_changed), json.dumps(r.commit_ids), r.error, r.approval_proof,
                 r.next_action, json.dumps({**r.detail, "secret_scan": r.secret_scan, "conflicts": r.conflicts}, default=str)))
            self._conn.commit()
        return r

    def get(self, operation_id: str) -> dict | None:
        row = self._conn.execute("SELECT * FROM git_operations WHERE operation_id=?", (operation_id,)).fetchone()
        return self._row(row) if row else None

    def recent(self, last: int = 20, *, objective_id: str | None = None) -> list[dict]:
        if objective_id:
            rows = self._conn.execute("SELECT * FROM git_operations WHERE objective_id=? ORDER BY ts DESC LIMIT ?", (objective_id, last)).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM git_operations ORDER BY ts DESC LIMIT ?", (last,)).fetchall()
        return [self._row(r) for r in reversed(rows)]

    @staticmethod
    def _row(r) -> dict:
        d = dict(r)
        for k in ("files", "commit_ids", "detail"):
            try:
                d[k] = json.loads(d[k]) if d.get(k) else ([] if k != "detail" else {})
            except json.JSONDecodeError:
                pass
        return d

    # ---- workspaces -------------------------------------------------------------------------------------------------------------
    def register_workspace(self, *, worktree: Path, repo: Path, branch: str, objective_id: str | None, owner: str, base_sha: str | None) -> None:
        now = time.time()
        with self._lock:
            self._conn.execute("""INSERT INTO git_workspaces (worktree, repo, branch, objective_id, owner, base_sha, created_at, last_used)
                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(worktree) DO UPDATE SET last_used=excluded.last_used, removed_at=NULL, owner=excluded.owner""",
                (str(Path(worktree).resolve()), str(Path(repo).resolve()), branch, objective_id, owner, base_sha, now, now))
            self._conn.commit()

    def touch(self, worktree: Path) -> None:
        with self._lock:
            self._conn.execute("UPDATE git_workspaces SET last_used=? WHERE worktree=?", (time.time(), str(Path(worktree).resolve())))
            self._conn.commit()

    def mark(self, worktree: Path, *, integrated: bool | None = None, removed: bool = False, note: str | None = None) -> None:
        with self._lock:
            if integrated is not None:
                self._conn.execute("UPDATE git_workspaces SET integrated=? WHERE worktree=?", (1 if integrated else 0, str(Path(worktree).resolve())))
            if removed:
                self._conn.execute("UPDATE git_workspaces SET removed_at=? WHERE worktree=?", (time.time(), str(Path(worktree).resolve())))
            if note is not None:
                self._conn.execute("UPDATE git_workspaces SET note=? WHERE worktree=?", (note, str(Path(worktree).resolve())))
            self._conn.commit()

    def workspaces(self, *, include_removed: bool = False) -> list[dict]:
        q = "SELECT * FROM git_workspaces" + ("" if include_removed else " WHERE removed_at IS NULL") + " ORDER BY created_at"
        return [dict(r) for r in self._conn.execute(q).fetchall()]

    def workspace(self, worktree: Path) -> dict | None:
        r = self._conn.execute("SELECT * FROM git_workspaces WHERE worktree=?", (str(Path(worktree).resolve()),)).fetchone()
        return dict(r) if r else None

    def owned_paths(self) -> set[Path]:
        return {Path(w["worktree"]) for w in self.workspaces()}
