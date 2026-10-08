"""Workspace lifecycle (GIT-002, GIT-003, GIT-015): one objective -> one worktree on `mix/<objective-id>`, registered with its
owner and base SHA; cleanup only when the tree is clean and the branch is integrated (merged into the default branch) or the
owner forces a listed candidate through the CLI after seeing why it is not."""
from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from mix_agents.git_ops.adapter import GitAdapter
from mix_agents.git_ops.audit import GitAudit
from mix_agents.git_ops.policy import is_generated, valid_branch_name


YOUNG_WORKTREE_S = 30 * 60


class WorkspaceError(RuntimeError):
    pass


@dataclass
class Workspace:
    root: Path
    repo: Path
    branch: str
    base_sha: str | None
    reused: bool


class WorkspaceManager:
    def __init__(self, adapter: GitAdapter, audit: GitAudit, worktrees_dir: Path):
        self.adapter, self.audit, self.dir = adapter, audit, Path(worktrees_dir)
        for p in self.audit.owned_paths():
            self.adapter.mark_owned(p)

    def _dirty_paths(self, root: Path) -> list[str]:
        """Uncommitted paths that matter for GIT-015: generated files (GIT-020) are not work and never block cleanup."""
        return [p for _, p in self.adapter.status_porcelain(root) if not is_generated(p)]

    def _drop_generated(self, root: Path) -> list[str]:
        """Delete untracked generated files (caches, bytecode) so git's own `worktree remove` does not refuse a clean tree for them."""
        dropped = []
        for code, rel in self.adapter.status_porcelain(root):
            if code.strip() == "??" and is_generated(rel):
                p = (root / rel)
                try:
                    if p.is_file():
                        p.unlink(); dropped.append(rel)
                except OSError:
                    pass
        for d in sorted((q for q in root.rglob("__pycache__") if q.is_dir()), key=lambda q: -len(str(q))):
            shutil.rmtree(d, ignore_errors=True)
        return dropped

    def create(self, repo: Path, objective_id: str, *, owner: str = "manager") -> Workspace:
        repo = Path(repo).resolve()
        if not (repo / ".git").exists():
            raise WorkspaceError(f"{repo} is not a git repository")
        branch = f"mix/{objective_id}"
        if not valid_branch_name(branch):
            raise WorkspaceError(f"bad branch name {branch!r}")
        root = (self.dir / objective_id).resolve()
        self.dir.mkdir(parents=True, exist_ok=True)
        reused = False
        if root.exists():
            if (root / ".git").exists() and not self.adapter.is_dirty(root) or not any(root.iterdir()):
                shutil.rmtree(root)                      # a clean leftover of the same objective: recreate from the branch
            else:
                # GIT-003: never delete work in a tree we did not just verify as clean; reuse it as the resumed workspace
                self.adapter.mark_owned(root)
                base = self.adapter.rev_parse(root)
                self.audit.register_workspace(worktree=root, repo=repo, branch=branch, objective_id=objective_id, owner=owner, base_sha=base)
                return Workspace(root=root, repo=repo, branch=branch, base_sha=base, reused=True)
        self.adapter.worktree_prune(repo)
        r = self.adapter.worktree_add(repo, root, branch, "HEAD", new_branch=True)
        if not r.ok:
            r = self.adapter.worktree_add(repo, root, branch, new_branch=False)    # branch exists from an earlier run: reuse it
            reused = True
            if not r.ok:
                raise WorkspaceError(f"git worktree add failed: {r.err.strip()[:300]}")
        self.adapter.mark_owned(root)
        base = self.adapter.rev_parse(root)
        self.audit.register_workspace(worktree=root, repo=repo, branch=branch, objective_id=objective_id, owner=owner, base_sha=base)
        return Workspace(root=root, repo=repo, branch=branch, base_sha=base, reused=reused)

    # ---- cleanup -----------------------------------------------------------------------------------------------------------------
    def candidates(self, objective_status: dict[str, str] | None = None) -> list[dict]:
        """Every registered workspace with the facts that decide its cleanup: exists, dirty, merged into the default branch,
        objective status (from the task store when given). `removable` is True only when GIT-015 holds."""
        out = []
        objective_status = objective_status or {}
        for w in self.audit.workspaces():
            root, repo = Path(w["worktree"]), Path(w["repo"])
            exists = root.exists()
            dirty = bool(self._dirty_paths(root)) if exists and (root / ".git").exists() else False
            default = self.adapter.default_branch(repo) if repo.exists() else None
            merged = self.adapter.is_merged(repo, w["branch"], default) if default and repo.exists() else False
            status = objective_status.get(w.get("objective_id") or "", "unknown")
            reason = []
            if not exists:
                reason.append("directory missing (prune only)")
            if dirty:
                reason.append("uncommitted changes")
            if not merged and not w.get("integrated"):
                reason.append(f"branch not merged into {default or 'default'}")
            if status not in ("succeeded", "unknown"):
                reason.append(f"objective {status}")
            # 2026-10-08: a worktree created seconds earlier (clean, zero commits, objective not yet recorded) was pruned under a
            # running builder; a young tree with an unknown objective is not removable either
            young = exists and (time.time() - (root / ".git").stat().st_mtime < YOUNG_WORKTREE_S) if exists and (root / ".git").exists() else False
            if status == "unknown" and young:
                reason.append("worktree younger than 30 min with no objective record")
            removable = (exists and not dirty and (merged or bool(w.get("integrated")))
                         and status not in ("running", "queued", "pending") and not (status == "unknown" and young))
            out.append({**w, "exists": exists, "dirty": dirty, "default_branch": default, "merged": merged, "objective_status": status,
                        "removable": removable, "blocked_by": reason})
        return out

    def remove(self, root: Path, *, reason: str) -> tuple[bool, str]:
        """GIT-015: remove a registered worktree without --force; git refuses dirty trees. Returns (removed, message)."""
        w = self.audit.workspace(root)
        if not w:
            return False, "not a registered fleet workspace (GIT-003: untouched)"
        repo = Path(w["repo"])
        default = self.adapter.default_branch(repo) if repo.exists() else None
        merged = self.adapter.is_merged(repo, w["branch"], default) if default and repo.exists() else False
        if not merged and not w.get("integrated"):
            return False, f"GIT-015: branch {w['branch']} is not merged into {default or 'the default branch'}; the work is not integrated"
        if Path(root).exists():
            if self._dirty_paths(Path(root)):
                return False, "uncommitted changes in the worktree; commit or discard them first"
            self._drop_generated(Path(root))
            r = self.adapter.worktree_remove(repo, Path(root))
            if not r.ok:
                return False, f"git worktree remove refused: {r.err.strip()[:200]}"
        self.adapter.worktree_prune(repo)
        self.audit.mark(Path(root), removed=True, note=reason)
        return True, f"removed ({reason})"

    def prune_missing(self) -> list[str]:
        """Registry entries whose directory is gone: prune git's administrative data and mark them removed."""
        done = []
        for w in self.audit.workspaces():
            root = Path(w["worktree"])
            if not root.exists():
                repo = Path(w["repo"])
                if repo.exists():
                    self.adapter.worktree_prune(repo)
                self.audit.mark(root, removed=True, note="directory missing; pruned")
                done.append(str(root))
        return done

    def adopt_existing(self, worktrees_dir: Path | None = None, repo_hint: Path | None = None) -> list[str]:
        """Register worktrees that exist on disk from before the registry (state/local/worktrees/*): repo from `.git` file, branch
        from HEAD, owner 'legacy'. They become cleanup candidates under the same rules."""
        d = Path(worktrees_dir or self.dir)
        adopted = []
        if not d.exists():
            return adopted
        for root in sorted(p for p in d.iterdir() if p.is_dir()):
            if self.audit.workspace(root):
                continue
            gitfile = root / ".git"
            if not gitfile.is_file():
                continue
            try:
                gitdir = gitfile.read_text().strip().split("gitdir: ", 1)[1]
            except (OSError, IndexError):
                continue
            repo = Path(gitdir).resolve()
            while repo.name != ".git" and repo.parent != repo:
                repo = repo.parent
            repo = repo.parent if repo.name == ".git" else (repo_hint or repo)
            branch = self.adapter.git(root, "symbolic-ref", "--quiet", "--short", "HEAD").out.strip() or "(detached)"
            self.adapter.mark_owned(root)
            self.audit.register_workspace(worktree=root, repo=repo, branch=branch, objective_id=root.name, owner="legacy", base_sha=self.adapter.rev_parse(root))
            adopted.append(str(root))
        return adopted
