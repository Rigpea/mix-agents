"""git_ops: the deterministic, audited, privileged git service (docs/git-department/). Phase 1 verbs: create_workspace,
inspect, checkpoint, commit_task (scoped stage + secret scan + Conventional Commit with trailers), conflict_check,
evidence_report, cleanup. Every verb: read -> policy -> write -> verify -> audit (GIT-021); idempotent by operation_id.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from mix_agents import settings
from mix_agents.git_ops.adapter import GitAdapter
from mix_agents.git_ops.audit import GitAudit, GitOperationResult
from mix_agents.git_ops.checks import (build_message, description_from_title, scan_secrets, scope_for_paths, type_for_task_class,
                                       validate_message)
from mix_agents.git_ops.policy import TIERS, DeniedOperation, VcsPolicy, plan_stage
from mix_agents.git_ops.worktrees import WorkspaceError, WorkspaceManager

__all__ = ["GitOps", "GitOperationResult", "DeniedOperation", "WorkspaceError", "VcsPolicy", "new_operation_id"]


def new_operation_id(prefix: str = "gitop") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class GitOps:
    def __init__(self, *, policy: VcsPolicy | None = None, audit: GitAudit | None = None, adapter: GitAdapter | None = None,
                 worktrees_dir: Path | None = None):
        pol_path = settings.CONFIG_DIR / "policies.yaml"
        self.policy = policy or (VcsPolicy.load(pol_path) if pol_path.exists() else VcsPolicy())
        self.audit = audit or GitAudit()
        self.adapter = adapter or GitAdapter()
        self.workspaces = WorkspaceManager(self.adapter, self.audit, worktrees_dir or settings.STATE_DIR / "worktrees")

    # ---- helpers -------------------------------------------------------------------------------------------------------------------
    def _start(self, operation: str, operation_id: str | None, **ctx) -> GitOperationResult:
        return GitOperationResult(operation_id=operation_id or new_operation_id(), operation=operation, status="running",
                                  tier=TIERS.get(operation, "high"), **ctx)

    def _finish(self, r: GitOperationResult, t0: float, status: str, **kw) -> GitOperationResult:
        for k, v in kw.items():
            setattr(r, k, v)
        r.status, r.duration_s = status, round(time.time() - t0, 3)
        return self.audit.record(r)

    def _replay(self, operation_id: str | None) -> GitOperationResult | None:
        if not operation_id:
            return None
        prev = self.audit.get(operation_id)
        if prev and prev["status"] in ("success", "noop"):
            return GitOperationResult(operation_id=operation_id, operation=prev["operation"], status=prev["status"], task_id=prev["task_id"],
                                      objective_id=prev["objective_id"], repo=prev["repo"], worktree=prev["worktree"], tier=prev["tier"],
                                      previous_ref_sha=prev["before_sha"], resulting_ref_sha=prev["after_sha"], files_changed=prev["files"],
                                      commit_ids=prev["commit_ids"], next_action="replayed from the audit (idempotent)", detail={"replayed": True},
                                      audit_event_id=prev.get("operation_id"))
        return None

    def _owned(self, root: Path) -> bool:
        return self.adapter.is_owned(root) or self.audit.workspace(root) is not None

    # ---- verbs -----------------------------------------------------------------------------------------------------------------------
    def create_workspace(self, repo: Path, objective_id: str, *, owner: str = "manager", operation_id: str | None = None) -> GitOperationResult:
        t0 = time.time()
        r = self._start("create_workspace", operation_id, objective_id=objective_id, repo=str(repo))
        try:
            ws = self.workspaces.create(Path(repo), objective_id, owner=owner)
        except WorkspaceError as e:
            return self._finish(r, t0, "failed", error=str(e), next_action="check that the path is a git repository and the worktrees dir is writable")
        return self._finish(r, t0, "success", worktree=str(ws.root), resulting_ref_sha=ws.base_sha, previous_ref_sha=ws.base_sha,
                            detail={"branch": ws.branch, "reused": ws.reused}, next_action="")

    def inspect(self, root: Path) -> dict:
        root = Path(root)
        st = self.adapter.status_porcelain(root)
        return {"owned": self._owned(root), "dirty": bool(st), "status": st, "head": self.adapter.rev_parse(root),
                "branch": self.adapter.git(root, "symbolic-ref", "--quiet", "--short", "HEAD").out.strip() or "(detached)",
                "trailers": self.adapter.head_trailers(root)}

    def checkpoint(self, root: Path, task: dict, *, operation_id: str | None = None) -> GitOperationResult:
        """Before a task: commit any uncommitted work from earlier tasks as a scoped conventional checkpoint (GIT-004/005/020),
        so the task's own diff is isolated. No-op on a clean tree. Replaces `git add -A` checkpoints."""
        return self._commit(Path(root), task_id=str(task.get("id") or "task"), objective_id=task.get("parent_id"), operation="checkpoint",
                            operation_id=operation_id, type_=self.policy.checkpoint_type, scope=self.policy.checkpoint_scope,
                            description=f"checkpoint before {task.get('id', 'task')}", body=None, allowed=None, noop_when_clean=True)

    def commit_task(self, root: Path, task: dict, *, allowed_paths: list[str] | None = None, body: str | None = None,
                    operation_id: str | None = None) -> GitOperationResult:
        """After the board accepts a task: stage exactly its changed files (minus generated ones, minus anything outside
        allowed_paths), scan for secrets, commit a Conventional Commit with Task-ID / Objective / Mix-Operation trailers."""
        type_ = type_for_task_class(task.get("task_class"))
        return self._commit(Path(root), task_id=str(task.get("id") or "task"), objective_id=task.get("parent_id"), operation="commit",
                            operation_id=operation_id, type_=type_, scope=None, description=description_from_title(task.get("title") or task.get("key") or "task"),
                            body=body, allowed=allowed_paths, noop_when_clean=False)

    def _commit(self, root: Path, *, task_id: str, objective_id: str | None, operation: str, operation_id: str | None, type_: str,
                scope: str | None, description: str, body: str | None, allowed: list[str] | None, noop_when_clean: bool) -> GitOperationResult:
        t0 = time.time()
        if (rep := self._replay(operation_id)) is not None:
            return rep
        r = self._start(operation, operation_id, task_id=task_id, objective_id=objective_id, worktree=str(root))
        if not self._owned(root):
            return self._finish(r, t0, "blocked", error="GIT-003: not a fleet-owned worktree; the Git Manager never writes to the owner's checkout",
                                next_action="run the objective in a worktree created by create_workspace")
        before = self.adapter.rev_parse(root)
        changed = [p for _, p in self.adapter.status_porcelain(root)]
        if not changed:
            if noop_when_clean:
                return self._finish(r, t0, "noop", previous_ref_sha=before, resulting_ref_sha=before, next_action="")
            return self._finish(r, t0, "blocked", previous_ref_sha=before, error="nothing to commit: the task changed no files",
                                next_action="accept the task on the existing files or ask the builder for the change")
        tracked = self.adapter.tracked_set(root)
        stage, excluded, refused = plan_stage(changed, allowed=allowed, tracked_lockfiles={p for p in changed if p in tracked})
        r.detail = {"excluded_generated": excluded, "refused_out_of_scope": refused}
        if not stage:
            return self._finish(r, t0, "blocked", previous_ref_sha=before, error="GIT-004: no file in scope to stage" + (f"; refused: {refused}" if refused else "") +
                                (f"; excluded generated: {excluded}" if excluded else ""), next_action="widen allowed_paths deliberately or fix the task scope")
        self.adapter.unstage_all(root)
        st = self.adapter.stage(root, stage)
        if not st.ok:
            return self._finish(r, t0, "failed", previous_ref_sha=before, error=f"git add failed: {st.err.strip()[:200]}", next_action="inspect the worktree")
        staged = self.adapter.staged_files(root)
        if sorted(staged) != sorted(stage):
            self.adapter.unstage_all(root)
            return self._finish(r, t0, "failed", previous_ref_sha=before, error=f"index differs from the approved set: staged={staged} planned={stage}",
                                next_action="re-run; if it persists the worktree has pending index state the fleet did not create")
        scan = scan_secrets(root, staged=True)
        r.secret_scan = scan
        if scan.get("blocked"):
            self.adapter.unstage_all(root)
            fl = "; ".join(f"{f.get('file')}:{f.get('line')} {f.get('rule')}" for f in scan.get("findings", [])[:6]) or scan.get("error", "scan error")
            return self._finish(r, t0, "blocked", previous_ref_sha=before, files_changed=stage,
                                error=f"GIT-006: secret scan ({scan.get('scanner')}) blocked the commit: {fl}",
                                next_action="remove the secret from the change (load it from the environment), rotate it if it was ever real, then retry; "
                                            "a false positive needs the owner to add its fingerprint to .gitleaksignore")
        trailers = {"Task-ID": task_id, "Objective": objective_id or "", "Mix-Operation": r.operation_id}
        if not self.policy.require_task_trailer:
            trailers.pop("Task-ID", None)
        message = build_message(type_, scope or scope_for_paths(stage), description, body=body, trailers=trailers)
        problems = validate_message(message, require_trailer="Task-ID" if self.policy.require_task_trailer else None)
        if problems:
            self.adapter.unstage_all(root)
            return self._finish(r, t0, "failed", previous_ref_sha=before, error="GIT-005: " + "; ".join(problems), next_action="fix the message builder inputs")
        c = self.adapter.commit(root, message)
        if not c.ok:
            self.adapter.unstage_all(root)
            return self._finish(r, t0, "failed", previous_ref_sha=before, error=f"git commit failed: {(c.err or c.out).strip()[:300]}", next_action="inspect the worktree")
        after = self.adapter.rev_parse(root)
        if not after or after == before or self.adapter.head_trailers(root).get("Mix-Operation") != r.operation_id:
            return self._finish(r, t0, "failed", previous_ref_sha=before, resulting_ref_sha=after, error="post-commit verification failed (HEAD or trailer mismatch)",
                                next_action="inspect the worktree; nothing else was changed")
        self.audit.touch(root)
        return self._finish(r, t0, "success", previous_ref_sha=before, resulting_ref_sha=after, files_changed=stage, commit_ids=[after],
                            detail={**r.detail, "message": message.splitlines()[0]}, next_action="")

    def conflict_check(self, root: Path, patch: str, *, task_id: str | None = None, evidence_dir: Path | None = None,
                       operation_id: str | None = None) -> GitOperationResult:
        """GIT-009: would this patch apply to the worktree? On conflict both sides are preserved (the patch and the current
        files it touches) under the evidence dir and the result says which files; nothing is modified."""
        t0 = time.time()
        r = self._start("conflict_check", operation_id, task_id=task_id, worktree=str(root))
        if not patch.strip():
            return self._finish(r, t0, "noop", next_action="")
        chk = self.adapter.run(["git", "apply", "--check", "--whitespace=nowarn", "-"], cwd=Path(root), input_text=patch)
        if chk.ok:
            return self._finish(r, t0, "success", next_action="")
        files = sorted({l.split(" b/", 1)[1] for l in patch.splitlines() if l.startswith("+++ b/")})
        saved = []
        if evidence_dir:
            d = Path(evidence_dir) / "conflict"; d.mkdir(parents=True, exist_ok=True)
            (d / "incoming.patch").write_text(patch)
            for f in files:
                p = Path(root) / f
                if p.is_file():
                    dst = d / ("current__" + f.replace("/", "__")); dst.write_text(p.read_text(encoding="utf-8", errors="replace")); saved.append(str(dst))
            saved.append(str(d / "incoming.patch"))
        return self._finish(r, t0, "conflict", conflicts=files, error=chk.err.strip()[:400], detail={"preserved": saved},
                            next_action=f"both sides preserved; re-run the task on the current base or open a conflict task for: {', '.join(files)}")

    def evidence_report(self, root: Path, summary: dict, *, objective: str, objective_id: str) -> Path:
        """PR body draft (phase 2 opens the PR with it): tasks, their roles and attempts, integration evidence, board outcomes,
        the commits on the branch. Written outside the worktree."""
        out_dir = settings.STATE_DIR / "git_evidence" / objective_id
        out_dir.mkdir(parents=True, exist_ok=True)
        log = self.adapter.git(Path(root), "log", "--format=%h %s", f"{summary.get('base_sha') or 'HEAD~20'}..HEAD").out if summary.get("base_sha") \
            else self.adapter.git(Path(root), "log", "-20", "--format=%h %s").out
        lines = [f"## {objective.strip().splitlines()[0][:100]}", "", f"Objective `{objective_id}` built by Mix-Agents.", "", "### Tasks"]
        for key, t in (summary.get("tasks") or {}).items():
            lines.append(f"- `{key}`: {t.get('status')} by {t.get('role')} in {t.get('attempts')} attempt(s)" + (f", score {t.get('score')}" if t.get("score") is not None else ""))
        if summary.get("integration"):
            lines += ["", "### Integration evidence", "```", json.dumps(summary["integration"], indent=1), "```"]
        if summary.get("board"):
            lines += ["", "### Board decisions", *[f"- {b}" for b in summary["board"]]]
        if summary.get("git"):
            lines += ["", "### Git operations", *[f"- {g}" for g in summary["git"]]]
        lines += ["", "### Commits", "```", log.strip() or "(none)", "```", "", f"Evidence: `state/local/` (decisions, disputes, audits) · generated {time.strftime('%Y-%m-%d %H:%M')}"]
        path = out_dir / "PR_BODY.md"
        path.write_text("\n".join(lines) + "\n")
        return path

    def cleanup(self, root: Path, *, reason: str = "integrated", operation_id: str | None = None) -> GitOperationResult:
        t0 = time.time()
        r = self._start("cleanup", operation_id, worktree=str(root))
        ok, msg = self.workspaces.remove(Path(root), reason=reason)
        return self._finish(r, t0, "success" if ok else "blocked", error=None if ok else msg, next_action="" if ok else msg)
