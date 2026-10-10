"""The Git Constitution as code (docs/git-department/GIT_CONSTITUTION.md): tiers, denied commands, generated-file exclusions,
path scope and the per-repository pre-authorisations. Nothing here runs git; the adapter asks this module before every call.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class DeniedOperation(RuntimeError):
    """A git invocation the constitution forbids (GIT-008 and friends). There is no override flag in code."""

    def __init__(self, rule: str, argv: list[str], why: str):
        super().__init__(f"{rule}: {why} (argv: {' '.join(argv)})")
        self.rule, self.argv, self.why = rule, argv, why


# ---- tiers (GIT_CONSTITUTION "Risk tiers") -----------------------------------------------------------------------------------
TIERS: dict[str, str] = {
    "create_workspace": "low", "inspect": "low", "stage": "low", "scan_secrets": "low", "commit": "low", "checkpoint": "low",
    "checks": "low", "freshness": "low", "cleanup": "low", "conflict_check": "low", "evidence_report": "low",
    "squash_for_pr": "medium", "push_branch": "medium", "open_pr": "medium",
    "merge": "high", "propose_release": "low", "release": "high", "revert": "high",
}
HUMAN_APPROVAL_TIERS = {"high"}
PREAUTH_TIERS = {"medium"}

# ---- GIT-020: generated and environment files never enter a commit -------------------------------------------------------------
GENERATED_EXCLUDES: tuple[str, ...] = (
    "Library/**", ".cache/**", "Library", ".cache",   # a builder's HOME-relative caches (pip, npm) must never be committed (2026-10-09)
    "__pycache__/*", "*/__pycache__/*", "*.pyc", "*.pyo", ".pytest_cache/*", "*/.pytest_cache/*", ".mypy_cache/*", ".ruff_cache/*",
    ".venv/*", "venv/*", "node_modules/*", "*/node_modules/*", "dist/*", "build/*", ".DS_Store", "*/.DS_Store",
    "_dispute/*", "_contract/*", "_backend_check_openapi.json", "design/shots/*", "design/audits/*", ".env", "*.log",
    ".coverage", "htmlcov/*", "*.egg-info/*",
)
# lockfiles are kept only when the repository already tracks them (decided per commit by the stage planner)
LOCKFILES: tuple[str, ...] = ("uv.lock", "poetry.lock", "Pdm.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock")


def is_generated(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    return any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, "*/" + pat) for pat in GENERATED_EXCLUDES)


def is_lockfile(rel: str) -> bool:
    return rel.replace("\\", "/").split("/")[-1] in LOCKFILES


# ---- GIT-008: denied git invocations (checked on argv, never on shell strings) --------------------------------------------------
def _has(argv: list[str], *flags: str) -> bool:
    return any(a in flags for a in argv)


def check_denied(argv: list[str], *, owned_worktree: bool) -> None:
    """Raise DeniedOperation for anything the constitution forbids. `owned_worktree`: the cwd is a worktree the fleet created
    for a task (registry). Even there, history rewriting and force pushes are denied."""
    if not argv or argv[0] not in ("git", "gh"):
        return
    a = argv[1:]
    # skip global options like -C <path> / -c k=v
    i = 0
    while i < len(a) and a[i] in ("-C", "-c", "--git-dir", "--work-tree"):
        i += 2
    a = a[i:]
    if not a:
        return
    sub = a[0]
    if argv[0] == "git":
        if sub == "push" and (_has(a, "--force", "-f", "--force-with-lease", "--force-if-includes") or any(x.startswith("+") for x in a[1:])):
            raise DeniedOperation("GIT-008", argv, "force push is never performed by the fleet")
        if sub == "push" and _has(a, "--delete", "-d") or (sub == "push" and any(x.startswith(":") for x in a[2:])):
            raise DeniedOperation("GIT-008", argv, "deleting remote refs is a high-tier operation outside this adapter")
        if sub == "reset" and _has(a, "--hard", "--merge", "--keep") and not owned_worktree:
            raise DeniedOperation("GIT-008", argv, "reset --hard on a tree the fleet does not own")
        if sub == "reset" and _has(a, "--hard") and owned_worktree:
            raise DeniedOperation("GIT-008", argv, "reset --hard discards uncommitted work; use revert or a scoped restore")
        if sub == "clean" and any(x.startswith("-") and ("f" in x or "d" in x or "x" in x) for x in a[1:]):
            raise DeniedOperation("GIT-008", argv, "git clean -f/-d/-x is forbidden")
        if sub in ("filter-branch", "filter-repo", "replace"):
            raise DeniedOperation("GIT-012", argv, "history rewriting is forbidden")
        if sub == "rebase":
            raise DeniedOperation("GIT-012", argv, "rebase rewrites history; the fleet merges the base in instead (phase 2)")
        if sub in ("commit",) and _has(a, "--amend"):
            raise DeniedOperation("GIT-012", argv, "amend rewrites history")
        if sub == "branch" and _has(a, "-D") :
            raise DeniedOperation("GIT-008", argv, "force-deleting branches is forbidden")
        if sub == "worktree" and len(a) > 1 and a[1] == "remove" and _has(a, "--force", "-f"):
            raise DeniedOperation("GIT-015", argv, "worktree remove --force; cleanup requires a clean, integrated tree")
        if sub in ("checkout", "restore") and (_has(a, ".") or _has(a, "--", ".")) and not owned_worktree:
            raise DeniedOperation("GIT-003", argv, "blanket restore on a tree the fleet does not own")
        if sub == "add" and (_has(a, "-A", "--all", ".") ) :
            raise DeniedOperation("GIT-004", argv, "indiscriminate staging; stage explicit paths")
        if sub == "update-ref" and _has(a, "-d"):
            raise DeniedOperation("GIT-008", argv, "deleting refs")
    if argv[0] == "gh":
        if sub == "repo" and len(a) > 1 and a[1] == "delete":
            raise DeniedOperation("GIT-008", argv, "repository deletion")
        if sub == "pr" and len(a) > 1 and a[1] == "merge" and _has(a, "--admin"):
            raise DeniedOperation("GIT-010", argv, "admin merge bypasses protections")


# ---- repository policy ---------------------------------------------------------------------------------------------------------
@dataclass
class VcsPolicy:
    protected: list[str] = field(default_factory=lambda: ["main", "master"])
    remote_writes: list[str] = field(default_factory=list)       # repositories pre-authorised for medium-tier operations (owner: none for week 1)
    auto_merge: str = "off"
    require_task_trailer: bool = True
    scanner: str = "gitleaks"                                     # gitleaks | fallback
    checkpoint_type: str = "chore"
    checkpoint_scope: str = "mix"

    @classmethod
    def load(cls, path: Path) -> "VcsPolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("vcs") or {}
        return cls(protected=list(d.get("protected") or ["main", "master"]), remote_writes=list(d.get("remote_writes") or []),
                   auto_merge=str(d.get("auto_merge", "off")), require_task_trailer=bool(d.get("require_task_trailer", True)),
                   scanner=str(d.get("scanner", "gitleaks")), checkpoint_type=str(d.get("checkpoint_type", "chore")),
                   checkpoint_scope=str(d.get("checkpoint_scope", "mix")))

    def requires_human_approval(self, operation: str) -> bool:
        return TIERS.get(operation, "high") in HUMAN_APPROVAL_TIERS

    def remote_preauthorised(self, repo_slug: str | None) -> bool:
        return bool(repo_slug) and repo_slug in self.remote_writes


def plan_stage(changed: list[str], *, allowed: list[str] | None, tracked_lockfiles: set[str]) -> tuple[list[str], list[str], list[str]]:
    """GIT-004 / GIT-020: (stage, excluded_generated, refused_out_of_scope). `allowed` None = the task's own changed files."""
    stage, excluded, refused = [], [], []
    for rel in changed:
        if is_generated(rel) or (is_lockfile(rel) and rel not in tracked_lockfiles):
            excluded.append(rel); continue
        if allowed is not None and not any(fnmatch.fnmatch(rel, pat) or rel == pat or rel.startswith(pat.rstrip("/") + "/") for pat in allowed):
            refused.append(rel); continue
        stage.append(rel)
    return stage, excluded, refused


_SAFE_BRANCH = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")


def valid_branch_name(name: str) -> bool:
    return bool(_SAFE_BRANCH.match(name)) and ".." not in name and not name.endswith("/") and not name.startswith("-")
