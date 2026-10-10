"""Per-objective sandbox: a git worktree (or plain temp dir) that confines all
worker file access. Workers never see anything outside `root`, never see
.env/.git internals, and never inherit our process environment.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

DENY_NAMES = {".env", ".git", ".ssh", "id_rsa", "id_ed25519", "credentials.json", "secrets", ".secrets", ".aws", ".netrc"}
DENY_SUFFIXES = {".pem", ".key", ".p12"}
MAX_READ_BYTES = 200_000


class SandboxError(RuntimeError):
    pass


def is_test_path(rel: str) -> bool:
    """Test files a test-writing task may create or edit: test_*.py, *_test.py, conftest.py, anything under tests/."""
    name = rel.replace("\\", "/").split("/")[-1]
    parts = rel.replace("\\", "/").split("/")
    return name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py" or "tests" in parts[:-1]


@dataclass
class Sandbox:
    root: Path
    repo: Path | None = None
    branch: str | None = None
    created: bool = False
    base_rev: str | None = None

    # ---- construction --------------------------------------------------------
    @classmethod
    def worktree(cls, repo: Path, task_id: str, worktrees_dir: Path) -> "Sandbox":
        repo = Path(repo).resolve()
        if not (repo / ".git").exists():
            raise SandboxError(f"{repo} is not a git repository")
        root = (worktrees_dir / task_id).resolve()
        branch = f"mix/{task_id}"
        worktrees_dir.mkdir(parents=True, exist_ok=True)
        if root.exists():
            shutil.rmtree(root)
        subprocess.run(["git", "-C", str(repo), "worktree", "prune"], check=False, capture_output=True)
        r = subprocess.run(["git", "-C", str(repo), "worktree", "add", "-b", branch, str(root), "HEAD"], capture_output=True, text=True)
        if r.returncode != 0:
            # branch may exist from a previous run: reuse it
            r = subprocess.run(["git", "-C", str(repo), "worktree", "add", str(root), branch], capture_output=True, text=True)
            if r.returncode != 0:
                raise SandboxError(f"git worktree add failed: {r.stderr.strip()}")
        base = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        return cls(root=root, repo=repo, branch=branch, created=True, base_rev=base)

    @classmethod
    def temp(cls, prefix: str = "mix-sandbox-") -> "Sandbox":
        root = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=mix", "-c", "user.email=mix@local", "commit", "-q", "--allow-empty", "-m", "sandbox"],
                       cwd=root, check=True, capture_output=True)
        base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
        return cls(root=root, created=True, base_rev=base)

    def remove(self, *, force: bool = False) -> None:
        """Remove this workspace. Worktrees are removed without --force (GIT-015: git refuses a dirty tree) unless `force` is
        given, which only the parallel-wave code does for its detached forks AFTER their patch has been captured."""
        if self.repo and self.branch:
            args = ["git", "-C", str(self.repo), "worktree", "remove"] + (["--force"] if force else []) + [str(self.root)]
            r = subprocess.run(args, check=False, capture_output=True, text=True)
            if r.returncode != 0 and not force:
                return                                   # dirty or locked: leave it for `fleet.py git prune` to report
        if self.root.exists() and (force or not (self.repo and self.branch)):
            shutil.rmtree(self.root, ignore_errors=True)

    # ---- path confinement ---------------------------------------------------------
    def resolve(self, rel: str) -> Path:
        if not rel or rel.startswith(("/", "~")) or "\x00" in rel:
            raise SandboxError(f"path must be relative to the sandbox: {rel!r}")
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise SandboxError(f"path escapes sandbox: {rel!r}")
        for part in p.relative_to(self.root).parts:
            if part in DENY_NAMES or Path(part).suffix in DENY_SUFFIXES:
                raise SandboxError(f"access to {part!r} is not allowed")
        return p

    # ---- change tracking ----------------------------------------------------------
    def changed_files(self) -> list[str]:
        r = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=self.root, capture_output=True, text=True)
        out = []
        for line in r.stdout.splitlines():
            if len(line) > 3:
                out.append(line[3:].strip().strip('"'))
        return sorted(out)

    # ---- parallel task isolation -------------------------------------------------------------
    def fork(self, label: str = "task") -> "Sandbox":
        """A private, detached worktree of this sandbox's repository at its current HEAD, for one parallel task.
        Its changes come back as a patch (see patch/apply_patch); remove() detaches it again."""
        root = Path(tempfile.mkdtemp(prefix=f"mix-fork-{label}-")).resolve()
        root.rmdir()   # git wants to create the directory itself
        r = subprocess.run(["git", "-C", str(self.root), "worktree", "add", "--detach", str(root), "HEAD"], capture_output=True, text=True)
        if r.returncode != 0:
            raise SandboxError(f"git worktree add (fork) failed: {r.stderr.strip()}")
        base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
        return Sandbox(root=root, repo=self.root, branch="(detached-fork)", created=True, base_rev=base)

    def patch(self) -> str:
        """This workspace's uncommitted changes (including new files) as a git patch, caches excluded."""
        subprocess.run(["git", "add", "-A", "-N", "--", ".", ":(exclude)**/__pycache__/**", ":(exclude)*.pyc", ":(exclude).pytest_cache/**"],
                       cwd=self.root, check=False, capture_output=True)
        r = subprocess.run(["git", "diff", "--binary", "--no-color", "--", ".", ":(exclude)**/__pycache__/**", ":(exclude)*.pyc", ":(exclude).pytest_cache/**"],
                           cwd=self.root, capture_output=True, text=True)
        return r.stdout

    def apply_patch(self, patch: str) -> bool:
        """Apply a patch produced by patch(); False when it does not apply cleanly (nothing is changed then)."""
        if not patch.strip():
            return True
        chk = subprocess.run(["git", "apply", "--check", "--whitespace=nowarn", "-"], cwd=self.root, input=patch, text=True, capture_output=True)
        if chk.returncode != 0:
            return False
        r = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=self.root, input=patch, text=True, capture_output=True)
        return r.returncode == 0

    def revert(self, paths: list[str]) -> list[str]:
        """Discard the agent's changes to the given paths (tracked files restored from HEAD, untracked ones deleted).
        Returns the paths actually reverted."""
        done = []
        for rel in paths:
            p = self.resolve(rel)
            tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=self.root, capture_output=True).returncode == 0
            if tracked:
                subprocess.run(["git", "checkout", "--", rel], cwd=self.root, capture_output=True)
                done.append(rel)
            elif p.exists():
                p.unlink()
                done.append(rel)
        return done

    def commit_baseline(self, message: str = "baseline") -> str | None:
        """Commit everything currently in the workspace so later diffs/changed_files show only the agent's changes.
        Used by the benchmark after writing a task's starting files. Returns the new base revision."""
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=False, capture_output=True)
        subprocess.run(["git", "-c", "user.name=mix", "-c", "user.email=mix@local", "commit", "-q", "--allow-empty", "-m", message],
                       cwd=self.root, check=False, capture_output=True)
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, capture_output=True, text=True)
        self.base_rev = r.stdout.strip() or self.base_rev
        return self.base_rev

    def diff(self, max_chars: int = 20_000) -> str:
        """The reviewer's diff: documents and code first, data files (json, xml, lock, csv, txt, svg) last and stubbed when large,
        so a budget cut never hides the deliverables behind evidence dumps (2026-10-09: a delivery pass failed eight reviews because
        the diff was cut inside generated JSON before the three documents it was about)."""
        subprocess.run(["git", "add", "-A", "-N"], cwd=self.root, check=False, capture_output=True)  # intent-to-add so new files diff
        r = subprocess.run(["git", "diff", "--no-color"], cwd=self.root, capture_output=True)
        d = r.stdout.decode("utf-8", errors="replace")   # a worker (or the auditor's screenshots) may add binary files
        chunks = [c for c in ("diff --git " + x if i else x for i, x in enumerate(d.split("diff --git "))) if c.strip()]
        data_exts = (".json", ".jsonl", ".xml", ".lock", ".csv", ".txt", ".svg", ".tsv", ".ndjson")
        def key(c: str):
            first = c.splitlines()[0] if c else ""
            name = first.split(" b/")[-1] if " b/" in first else first
            return (name.lower().endswith(data_exts), len(c))
        ordered = []
        for c in sorted(chunks, key=key):
            first = c.splitlines()[0] if c else ""
            name = first.split(" b/")[-1] if " b/" in first else first
            if name.lower().endswith(data_exts) and len(c) > 20_000:
                ordered.append(f"{first}\n... [data file, {len(c)} chars of diff omitted; see the file itself]\n")
            else:
                ordered.append(c)
        out = "".join(ordered)
        return out if len(out) <= max_chars else out[:max_chars] + f"\n... [diff truncated, {len(out)} chars]"

    def clean_env(self) -> dict[str, str]:
        """Minimal environment for subprocesses: no secrets, no inherited vars."""
        from mix_agents import settings as _settings
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.root), "LANG": "C.UTF-8",
                "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "GIT_TERMINAL_PROMPT": "0",
                "PYTHONPATH": f"{self.root}{os.pathsep}{_settings.ROOT}",   # the workspace first (its packages win, even from a subprocess with
                                                                          # another cwd), then the fleet for `python -m mix_agents...` checks
                "PIP_REQUIRE_VIRTUALENV": "1", "PIP_NO_INPUT": "1",
                # caches outside the workspace: with HOME at the workspace root, pip's cache landed in Library/Caches/ inside a
                # worktree and a checkpoint committed it into the product (2026-10-09)
                "PIP_CACHE_DIR": str(_cache_dir("pip")), "XDG_CACHE_HOME": str(_cache_dir("xdg")), "npm_config_cache": str(_cache_dir("npm"))}


def workspace_python(root: Path) -> str:
    """The interpreter the harness uses for a workspace: the project's own virtualenv when it has one (its dependencies live
    there; 2026-10-08: the fleet venv lacked pydantic-settings and 72 of 79 product tests 'failed' while the project's venv
    passed them all), else the fleet's interpreter."""
    import sys
    for cand in (root / ".venv" / "bin" / "python", root / ".venv" / "Scripts" / "python.exe"):
        if cand.exists():
            return str(cand)
    return sys.executable


def ensure_workspace_env(root: Path, *, timeout_s: int = 900) -> str | None:
    """Give a Python project its own virtualenv before the harness runs its tests: `.venv` from pyproject.toml (editable, with the
    `dev` extra when declared) or requirements.txt. Builders have no network, so this is the operator's machine doing it once per
    workspace; a marker records the pyproject hash so it reruns only when dependencies change. Returns the interpreter path or
    None when the project is not a Python project (2026-10-09: a docs-only delivery pass had no venv and the harness ran the
    product's tests with the fleet's interpreter, 33 collection failures, two attempts rejected for 'green' claims)."""
    import hashlib
    import subprocess
    import sys
    root = Path(root)
    py = root / ".venv" / "bin" / "python"
    pyproject, reqs = root / "pyproject.toml", root / "requirements.txt"
    if not (pyproject.exists() or reqs.exists()) or os.environ.get("MIX_NO_PROVISION"):
        return str(py) if py.exists() else None
    src = (pyproject.read_bytes() if pyproject.exists() else b"") + (reqs.read_bytes() if reqs.exists() else b"")
    digest = hashlib.sha256(src).hexdigest()[:16]
    marker = root / ".venv" / ".mix-provisioned"
    if py.exists() and marker.exists() and marker.read_text().strip() == digest:
        return str(py)
    created = not py.exists()
    try:
        if created:
            subprocess.run([sys.executable, "-m", "venv", str(root / ".venv")], check=True, capture_output=True, timeout=120)
        cmd = [str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check"]
        if pyproject.exists():
            extras = "[dev]" if b"dev = [" in pyproject.read_bytes() or b"dev=[" in pyproject.read_bytes() else ""
            cmd += ["-e", f".{extras}"]
        else:
            cmd += ["-r", "requirements.txt"]
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout_s)
        if r.returncode != 0:
            raise subprocess.SubprocessError(r.stderr[-300:])
        marker.write_text(digest)
        return str(py)
    except (subprocess.SubprocessError, OSError):
        if created:
            shutil.rmtree(root / ".venv", ignore_errors=True)    # a half-built venv must never be the interpreter the harness uses
            return None
        return str(py) if py.exists() else None


def _cache_dir(name: str) -> Path:
    """A per-tool cache directory outside every workspace (under the system temp dir)."""
    p = Path(tempfile.gettempdir()) / "mix-agents-caches" / name
    p.mkdir(parents=True, exist_ok=True)
    return p
