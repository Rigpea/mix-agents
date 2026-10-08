"""The only module that runs `git` / `gh`. argv lists, never shell strings; a clean environment; the constitution checked on
every call (policy.check_denied); every write bracketed by reads (GIT-021) by the callers in git_ops/__init__.py.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from mix_agents.git_ops.policy import check_denied

COMMITTER = ("-c", "user.name=mix-agents", "-c", "user.email=mix-agents@local")


@dataclass
class Run:
    argv: list[str]
    code: int
    out: str
    err: str

    @property
    def ok(self) -> bool:
        return self.code == 0


class GitAdapter:
    def __init__(self, *, timeout_s: float = 120.0, owned: set[Path] | None = None):
        self.timeout_s = timeout_s
        self.owned: set[Path] = {Path(p).resolve() for p in (owned or set())}   # worktrees the fleet created (registry)
        self.log: list[Run] = []

    def mark_owned(self, path: Path) -> None:
        self.owned.add(Path(path).resolve())

    def is_owned(self, cwd: Path) -> bool:
        cwd = Path(cwd).resolve()
        return any(cwd == o or o in cwd.parents for o in self.owned)

    @staticmethod
    def _env() -> dict[str, str]:
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8",
                "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1",
                "GH_CONFIG_DIR": os.environ.get("GH_CONFIG_DIR", os.path.join(os.environ.get("HOME", "/tmp"), ".config", "gh"))}

    def run(self, argv: list[str], *, cwd: Path, timeout_s: float | None = None, input_text: str | None = None) -> Run:
        check_denied(list(argv), owned_worktree=self.is_owned(cwd))
        try:
            r = subprocess.run(list(argv), cwd=str(cwd), env=self._env(), capture_output=True, text=True, timeout=timeout_s or self.timeout_s,
                               input=input_text)
            run = Run(list(argv), r.returncode, r.stdout, r.stderr)
        except subprocess.TimeoutExpired:
            run = Run(list(argv), 124, "", f"timed out after {timeout_s or self.timeout_s}s")
        except OSError as e:
            run = Run(list(argv), 127, "", str(e))
        self.log.append(run)
        return run

    # ---- reads ------------------------------------------------------------------------------------------------------------------
    def git(self, cwd: Path, *args: str, **kw) -> Run:
        return self.run(["git", *args], cwd=cwd, **kw)

    def status_porcelain(self, cwd: Path) -> list[tuple[str, str]]:
        r = self.git(cwd, "status", "--porcelain", "--untracked-files=all")
        out = []
        for line in r.out.splitlines():
            if len(line) > 3:
                out.append((line[:2], line[3:].strip().strip('"')))
        return out

    def is_dirty(self, cwd: Path) -> bool:
        return bool(self.status_porcelain(cwd))

    def rev_parse(self, cwd: Path, ref: str = "HEAD") -> str | None:
        r = self.git(cwd, "rev-parse", "--verify", "--quiet", ref)
        return r.out.strip() or None if r.ok else None

    def head_message(self, cwd: Path) -> str:
        return self.git(cwd, "log", "-1", "--format=%B").out

    def head_trailers(self, cwd: Path) -> dict[str, str]:
        out: dict[str, str] = {}
        for line in self.head_message(cwd).splitlines():
            if ":" in line and not line.startswith(" ") and line.split(":", 1)[0].replace("-", "").isalnum():
                k, v = line.split(":", 1)
                if k[:1].isupper():
                    out[k.strip()] = v.strip()
        return out

    def tracked(self, cwd: Path, rel: str) -> bool:
        return self.git(cwd, "ls-files", "--error-unmatch", "--", rel).ok

    def tracked_set(self, cwd: Path) -> set[str]:
        return set(self.git(cwd, "ls-files").out.splitlines())

    def staged_files(self, cwd: Path) -> list[str]:
        return [l for l in self.git(cwd, "diff", "--cached", "--name-only").out.splitlines() if l]

    def staged_diff(self, cwd: Path) -> str:
        return self.git(cwd, "diff", "--cached", "--no-color").out

    def default_branch(self, repo: Path) -> str:
        r = self.git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        if r.ok and r.out.strip():
            return r.out.strip().split("/", 1)[-1]
        for cand in ("main", "master"):
            if self.rev_parse(repo, f"refs/heads/{cand}"):
                return cand
        r = self.git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
        return r.out.strip() or "main"

    def is_merged(self, repo: Path, branch: str, into: str) -> bool:
        r = self.git(repo, "branch", "--merged", into, "--format=%(refname:short)")
        return branch in {l.strip() for l in r.out.splitlines()}

    def worktrees(self, repo: Path) -> list[dict]:
        r = self.git(repo, "worktree", "list", "--porcelain")
        out, cur = [], {}
        for line in r.out.splitlines():
            if not line.strip():
                if cur:
                    out.append(cur); cur = {}
                continue
            k, _, v = line.partition(" ")
            cur[k] = v or True
        if cur:
            out.append(cur)
        return out

    # ---- writes (callers verify before and after) ---------------------------------------------------------------------------------
    def stage(self, cwd: Path, paths: list[str]) -> Run:
        if not paths:
            return Run(["git", "add"], 0, "", "")
        return self.git(cwd, "add", "--", *paths)

    def unstage_all(self, cwd: Path) -> Run:
        return self.git(cwd, "reset", "-q", "--", ".")          # index only; the working tree is untouched

    def commit(self, cwd: Path, message: str) -> Run:
        return self.run(["git", *COMMITTER, "commit", "-q", "-F", "-"], cwd=cwd, input_text=message)

    def worktree_add(self, repo: Path, path: Path, branch: str, base: str = "HEAD", *, new_branch: bool) -> Run:
        args = ["worktree", "add"] + (["-b", branch, str(path), base] if new_branch else [str(path), branch])
        return self.git(repo, *args)

    def worktree_remove(self, repo: Path, path: Path) -> Run:
        return self.git(repo, "worktree", "remove", str(path))     # never --force (GIT-015); a dirty tree is refused by git

    def worktree_prune(self, repo: Path) -> Run:
        return self.git(repo, "worktree", "prune")

    def update_ref(self, cwd: Path, ref: str, sha: str) -> Run:
        return self.git(cwd, "update-ref", ref, sha)
