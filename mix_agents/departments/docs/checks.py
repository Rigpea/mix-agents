"""Docs mechanical checks: every fenced shell command in Markdown that names a repository script or a `fleet.py`-style entry must
refer to a file that exists; local links resolve; no placeholders; README has a quick start. Exit 1 = MATERIAL.
Usage: python -m mix_agents.departments.docs.checks [root]"""
from __future__ import annotations

import re
import sys
from pathlib import Path

FENCE = re.compile(r"```(?:bash|sh|shell|console|zsh)?\n(.*?)```", re.S)
LINK = re.compile(r"\]\(([^)#:]+)\)")
PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum)\b", re.I)


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    mds = [p for p in root.rglob("*.md") if ".venv" not in p.parts and "node_modules" not in p.parts and "rubrics" not in p.parts]
    for p in mds:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        for m in PLACEHOLDER.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "DOCS-PLACEHOLDER", "message": f"placeholder {m.group(0)!r}"})
        for m in LINK.finditer(src):
            target = m.group(1).strip()
            if target.startswith(("http", "mailto", "/")) or not target:
                continue
            if not (p.parent / target).exists() and not (root / target).exists():
                out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "DOCS-BROKEN-LINK", "message": f"link target missing: {target}"})
        for m in FENCE.finditer(src):
            for line in m.group(1).splitlines():
                line = line.strip().lstrip("$ ").strip()
                for tok in re.findall(r"(?:^|\s)((?:\./|scripts/|src/|tools/)[\w./-]+\.(?:py|sh))", line):
                    if not (root / tok).exists():
                        out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "DOCS-MISSING-SCRIPT", "message": f"documented command references {tok}, which does not exist"})
    readme = root / "README.md"
    if readme.exists():
        body = readme.read_text(encoding="utf-8", errors="replace").lower()
        if not re.search(r"^#+\s*(quick ?start|getting started|usage|install)", body, re.M):
            out.append({"file": "README.md", "line": 1, "rule": "DOCS-NO-QUICKSTART", "message": "README has no Quick start / Getting started / Usage / Install section"})
    return out


def main(argv: list[str]) -> int:
    findings = scan((Path(argv[1]) if len(argv) > 1 else Path(".")).resolve())
    for f in findings:
        print(f"{f['file']}:{f['line']} {f['rule']} {f['message']}")
    print(f"docs checks: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
