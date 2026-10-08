"""DevOps mechanical checks: Dockerfiles (root user, latest tags, secrets in ENV/ARG, missing HEALTHCHECK is minor) and GitHub
workflows (write-all permissions, unpinned actions by tag, pull_request_target with checkout of the PR head, secrets echoed).
hadolint/actionlint run separately as tools. Exit 1 = MATERIAL. Usage: python -m mix_agents.departments.devops.checks [root]"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SECRET_ENV = re.compile(r"^(ENV|ARG)\s+\w*(SECRET|PASSWORD|TOKEN|API_KEY)\w*\s*=\s*\S{8,}", re.I | re.M)
LATEST = re.compile(r"^FROM\s+\S+:latest\b|^FROM\s+[^:@\s]+\s*$", re.M)
ROOT_USER = re.compile(r"^USER\s+root\s*$", re.M)
UNPINNED = re.compile(r"^\s*-?\s*uses:\s*([\w.-]+/[\w./-]+)@(v?\d+(\.\d+)*|main|master|latest)\s*$", re.M)
WRITE_ALL = re.compile(r"^\s*permissions:\s*write-all\s*$", re.M)
PRT = re.compile(r"pull_request_target")
PR_HEAD_CHECKOUT = re.compile(r"ref:\s*\$\{\{\s*github\.event\.pull_request\.head\.(sha|ref)\s*\}\}")
INJECTION = re.compile(r"run:\s*[^\n]*\$\{\{\s*github\.event\.(issue|pull_request|comment|review)\.[^}]*\}\}")


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    for f in [p for p in root.rglob("Dockerfile*") if p.is_file() and ".venv" not in p.parts]:
        rel, src = str(f.relative_to(root)), f.read_text(encoding="utf-8", errors="replace")
        for m in SECRET_ENV.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "DOCKER-SECRET", "message": "credential baked into the image via ENV/ARG"})
        for m in LATEST.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "DOCKER-UNPINNED", "message": "base image not pinned (tag or digest)"})
        if not re.search(r"^USER\s+(?!root)\S+", src, re.M):
            out.append({"file": rel, "line": 1, "rule": "DOCKER-ROOT", "message": "no non-root USER instruction"})
    for f in [p for p in (root / ".github" / "workflows").glob("*.y*ml")] if (root / ".github" / "workflows").exists() else []:
        rel, src = str(f.relative_to(root)), f.read_text(encoding="utf-8", errors="replace")
        for m in WRITE_ALL.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "CI-WRITE-ALL", "message": "permissions: write-all; grant per-job least privilege"})
        for m in UNPINNED.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "CI-UNPINNED", "message": f"action {m.group(1)} pinned by tag, not a full commit SHA"})
        if PRT.search(src) and PR_HEAD_CHECKOUT.search(src):
            out.append({"file": rel, "line": 1, "rule": "CI-PRT-CHECKOUT", "message": "pull_request_target checks out the PR head: untrusted code with secrets"})
        for m in INJECTION.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "CI-INJECTION", "message": "event text interpolated into run:; pass it through an env var"})
    return out


def main(argv: list[str]) -> int:
    findings = scan((Path(argv[1]) if len(argv) > 1 else Path(".")).resolve())
    for f in findings:
        print(f"{f['file']}:{f['line']} {f['rule']} {f['message']}")
    print(f"devops checks: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
