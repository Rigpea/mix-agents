"""QA mechanical checks the harness runs on changed test files (department.yaml tools): tests that cannot fail, sleeps,
skips/xfails added to pass, empty test bodies. Exit 1 with findings = MATERIAL. Usage: python -m mix_agents.departments.qa.checks [root]"""
from __future__ import annotations

import re
import sys
from pathlib import Path

RULES = (
    ("QA-SLEEP", re.compile(r"\btime\.sleep\(|\basyncio\.sleep\(\s*[1-9]"), "sleep in a test hides timing bugs; use fakes or events"),
    ("QA-SKIP", re.compile(r"@pytest\.mark\.(skip|xfail)\b|pytest\.skip\(|pytest\.xfail\("), "skip/xfail added: a skipped test proves nothing; fix or delete"),
    ("QA-TRUE", re.compile(r"^\s*assert\s+(True|1)\s*$", re.M), "assertion that cannot fail"),
    ("QA-NOASSERT", None, "test function without any assert or pytest.raises"),
    ("QA-RETRY", re.compile(r"for\s+_?\w*\s+in\s+range\(\s*[2-9]\d*\s*\):[\s\S]{0,200}?(try:|except)"), "retry loop around an assertion hides flakiness"),
)


def scan(root: Path, files: list[str] | None = None) -> list[dict]:
    out = []
    paths = [root / f for f in files] if files else [p for p in root.rglob("test_*.py")] + [p for p in root.rglob("*_test.py")]
    for p in paths:
        if not p.is_file() or ".venv" in p.parts or "_dispute" in p.parts or "_contract" in p.parts:
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        rel = str(p.relative_to(root))
        for rule, rx, msg in RULES:
            if rx is None:
                for m in re.finditer(r"^def (test_\w+)\([^)]*\):\n((?:[ \t]+.*\n?)+)", src, flags=re.M):
                    body = m.group(2)
                    if "assert" not in body and "pytest.raises" not in body and "approx" not in body:
                        out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": rule, "message": f"{m.group(1)}: {msg}"})
                continue
            for m in rx.finditer(src):
                out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": rule, "message": msg})
    return out


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(".")
    findings = scan(root.resolve())
    for f in findings:
        print(f"{f['file']}:{f['line']} {f['rule']} {f['message']}")
    print(f"qa checks: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
