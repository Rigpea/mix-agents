"""Deterministic checks: Conventional Commit messages (GIT-005), the message builder with the fleet's trailers, and the secret
scan (GIT-006: gitleaks on the staged diff, with an honest fallback when gitleaks is absent).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

TYPES = ("feat", "fix", "refactor", "test", "docs", "chore", "build", "ci", "perf", "revert", "style")
_HEADER = re.compile(r"^(?P<type>[a-z]+)(\((?P<scope>[a-z0-9._/-]+)\))?(?P<bang>!)?: (?P<desc>\S.*)$")
_TRAILER = re.compile(r"^[A-Z][A-Za-z0-9-]*: .+$")

TASK_CLASS_TYPES = {
    "feature_coding": "feat", "backend_api": "feat", "frontend": "feat", "design": "feat", "long_coding": "feat",
    "bug_diagnosis": "fix", "debugging": "fix", "test_writing": "test", "refactor": "refactor", "docs": "docs", "documentation": "docs",
    "architecture": "docs", "chore": "chore", "ci": "ci", "build": "build", "perf": "perf",
}


def type_for_task_class(task_class: str | None) -> str:
    return TASK_CLASS_TYPES.get((task_class or "").lower(), "feat")


def scope_for_paths(paths: list[str]) -> str | None:
    """The common top-level directory of the staged files (e.g. `ledger`, `app`), or None for root-level changes."""
    tops = {p.replace("\\", "/").split("/")[0] for p in paths if "/" in p.replace("\\", "/")}
    if len(tops) == 1:
        top = tops.pop()
        return top if re.fullmatch(r"[a-z0-9._-]+", top) else None
    return None


def description_from_title(title: str) -> str:
    d = re.sub(r"\s+", " ", (title or "").strip()).rstrip(".")
    d = d[:1].lower() + d[1:] if d[:1].isupper() and not d[:2].isupper() else d
    return d[:72] if len(d) <= 72 else d[:69].rstrip() + "..."


def build_message(type_: str, scope: str | None, description: str, *, body: str | None = None, breaking: bool = False,
                  trailers: dict[str, str] | None = None) -> str:
    head = f"{type_}({scope})" if scope else type_
    head += ("!" if breaking else "") + ": "
    room = 72 - len(head)                       # the 72-char rule applies to the whole header, prefix included (measured 2026-10-07: 75 chars failed a commit)
    desc = description.rstrip(".")
    if len(desc) > room:
        cut = desc[:max(room, 8)]
        desc = (cut.rsplit(" ", 1)[0] if " " in cut[8:] else cut).rstrip(" ,;:-")     # cut at a word boundary; no trailing period (CC rule)
    head += desc
    parts = [head]
    if body and body.strip():
        parts.append(body.strip())
    tr = "\n".join(f"{k}: {v}" for k, v in (trailers or {}).items() if v)
    if tr:
        parts.append(tr)
    return "\n\n".join(parts) + "\n"


def validate_message(message: str, *, require_trailer: str | None = "Task-ID") -> list[str]:
    """Problems with a commit message against Conventional Commits 1.0.0 and the fleet's trailer rule; [] when valid."""
    problems: list[str] = []
    lines = message.rstrip("\n").split("\n")
    head = lines[0] if lines else ""
    m = _HEADER.match(head)
    if not m:
        problems.append("header must be `type(scope)!: description` (Conventional Commits 1.0.0)")
    else:
        if m.group("type") not in TYPES:
            problems.append(f"unknown type {m.group('type')!r}; use one of {', '.join(TYPES)}")
        if len(head) > 72:
            problems.append(f"header is {len(head)} chars; keep it at 72 or fewer")
        if m.group("desc").endswith("."):
            problems.append("description must not end with a period")
    if len(lines) > 1 and lines[1].strip():
        problems.append("a blank line must separate the header from the body")
    footer_block = []
    for block in "\n".join(lines[1:]).strip().split("\n\n"):
        footer_block = block.split("\n")
    trailers = {l.split(":", 1)[0]: l.split(":", 1)[1].strip() for l in footer_block if _TRAILER.match(l)}
    if require_trailer and require_trailer not in trailers:
        problems.append(f"missing `{require_trailer}:` trailer")
    if "BREAKING CHANGE" in message and "BREAKING CHANGE: " not in message and not (m and m.group("bang")):
        problems.append("breaking changes need `!` in the header or a `BREAKING CHANGE: ` footer")
    return problems


# ---- secrets ------------------------------------------------------------------------------------------------------------------------
_FALLBACK_RULES = (
    ("generic-api-key", re.compile(r"""(?i)(api[_-]?key|secret|password|passwd|token)\s*[:=]\s*["']?[A-Za-z0-9+/_\-]{16,}["']?""")),
    ("private-key", re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
)


def scan_secrets(root: Path, *, staged: bool = True, timeout_s: int = 120) -> dict:
    """GIT-006 gate. gitleaks on the staged changes when installed (exit 0 clean, 1 leaks, 126 config error -> blocked too);
    otherwise a pattern fallback over the staged diff, recorded as `scanner: fallback`. Never raises."""
    exe = shutil.which("gitleaks")
    if exe:
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "report.json"
            args = [exe, "git", "--no-banner", "--redact", "--report-format", "json", "--report-path", str(report), "--exit-code", "1"]
            if staged:
                args += ["--pre-commit", "--staged"]
            try:
                r = subprocess.run(args, cwd=str(root), capture_output=True, text=True, timeout=timeout_s)
            except (subprocess.TimeoutExpired, OSError) as e:
                return {"scanner": "gitleaks", "ok": False, "blocked": True, "error": f"gitleaks failed to run: {e}", "findings": []}
            findings = []
            try:
                for f in json.loads(report.read_text() or "[]"):
                    findings.append({"rule": f.get("RuleID"), "file": f.get("File"), "line": f.get("StartLine"), "fingerprint": f.get("Fingerprint"),
                                     "match": (f.get("Match") or "")[:80], "description": f.get("Description")})
            except (OSError, json.JSONDecodeError):
                pass
            if r.returncode == 0:
                return {"scanner": "gitleaks", "ok": True, "blocked": False, "findings": []}
            if r.returncode == 1:
                return {"scanner": "gitleaks", "ok": False, "blocked": True, "findings": findings, "exit": 1}
            return {"scanner": "gitleaks", "ok": False, "blocked": True, "findings": findings, "exit": r.returncode, "error": (r.err if hasattr(r, 'err') else r.stderr)[-300:]}
    # fallback: patterns over the staged diff's added lines
    diff = subprocess.run(["git", "diff", "--cached", "--no-color"] if staged else ["git", "diff", "--no-color", "HEAD"], cwd=str(root),
                          capture_output=True, text=True).stdout
    findings = []
    file_ = None
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            file_ = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            for rule, rx in _FALLBACK_RULES:
                if rx.search(line):
                    findings.append({"rule": rule, "file": file_, "line": None, "match": line[1:81].strip(), "fingerprint": None})
    return {"scanner": "fallback", "ok": not findings, "blocked": bool(findings), "findings": findings}
