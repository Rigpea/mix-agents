"""Performance mechanical checks (department.yaml tool): a performance report under docs/perf/ exists and records a baseline, an
after, percentiles (not averages only) and the environment (commit); a budget test exists (pytest-benchmark / threshold test
under tests/ or a k6 script with thresholds); load scripts target a local or configurable host, never a hard-coded remote
production host. Exit 1 = MATERIAL. Usage: python -m mix_agents.departments.performance.checks [root]"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_SKIP = {".venv", "node_modules", "rubrics", ".git"}
PCT = re.compile(r"\bp(?:50|75|90|95|99)\b|percentile|\bLCP\b|\bINP\b|\bCLS\b", re.I)
AVG_ONLY = re.compile(r"\b(average|avg|mean)\b", re.I)
SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
ENV = re.compile(r"environment|machine|cpu|hardware|python 3|node v|runs?:|iterations", re.I)
BEFORE = re.compile(r"\b(before|baseline)\b", re.I)
AFTER = re.compile(r"\b(after|optimi[sz]ed|result)\b", re.I)
REMOTE = re.compile(r"https?://(?!(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]|\$\{|\{\{|host\.docker\.internal))([\w.-]+)")
BUDGET_TEST = re.compile(r"benchmark|threshold|budget|elapsed|perf_counter|timeit|p95|p99", re.I)


def _f(rel: str, line: int, rule: str, msg: str, material: bool = True) -> dict:
    return {"file": rel, "line": line, "rule": rule, "message": msg, "material": material}


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    reports = [p for p in (root / "docs" / "perf").rglob("*.md")] if (root / "docs" / "perf").exists() else []
    if not reports:
        out.append(_f("docs/perf", 0, "PERF-NO-REPORT", "no performance report under docs/perf/ (baseline, after, environment, percentiles)"))
    for p in reports:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        if not BEFORE.search(src) or not AFTER.search(src):
            out.append(_f(rel, 1, "PERF-NO-BASELINE", "report lacks a before/baseline and an after measurement"))
        if not PCT.search(src):
            out.append(_f(rel, 1, "PERF-AVERAGE-ONLY" if AVG_ONLY.search(src) else "PERF-NO-PERCENTILES", "report has no percentiles (p50/p95/p99 or Web Vitals)"))
        if not SHA.search(src) and not ENV.search(src):
            out.append(_f(rel, 1, "PERF-NO-ENV", "report records neither a commit nor the environment (machine, versions, runs)"))
        if not re.search(r"\b(runs?|iterations|repeats?|samples?)\b\s*[:=]?\s*\d+|\d+\s+(runs|iterations|repeats|samples)", src, re.I):
            out.append(_f(rel, 1, "PERF-SINGLE-RUN", "report does not state how many runs the numbers come from", material=False))
    budget_tests = []
    for p in root.rglob("*.py"):
        if _SKIP & set(p.parts) or "tests" not in p.parts:
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        if BUDGET_TEST.search(src) and ("assert" in src or "benchmark" in src):
            budget_tests.append(p)
    k6 = [p for p in root.rglob("*.js") if "perf" in str(p).lower() and not (_SKIP & set(p.parts))]
    locust = [p for p in root.rglob("locustfile*.py") if not (_SKIP & set(p.parts))]
    for p in k6:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        if "thresholds" not in src:
            out.append(_f(rel, 1, "PERF-K6-NO-THRESHOLDS", "k6 script without thresholds: it cannot fail"))
        else:
            budget_tests.append(p)
        m = REMOTE.search(src)
        if m:
            out.append(_f(rel, src.count("\n", 0, m.start()) + 1, "PERF-REMOTE-TARGET", f"load script targets a hard-coded remote host {m.group(1)}; use localhost or an environment variable"))
    for p in locust:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        m = REMOTE.search(src)
        if m:
            out.append(_f(rel, src.count("\n", 0, m.start()) + 1, "PERF-REMOTE-TARGET", f"load script targets a hard-coded remote host {m.group(1)}"))
    if not budget_tests:
        out.append(_f("tests", 0, "PERF-NO-BUDGET-TEST", "no budget test found (a test asserting a threshold, pytest-benchmark, or a k6 script with thresholds)"))
    return out


def main(argv: list[str]) -> int:
    root = (Path(argv[1]) if len(argv) > 1 else Path(".")).resolve()
    findings = scan(root)
    for f in findings:
        print(f"{'MATERIAL' if f['material'] else 'MINOR'} {f['file']}:{f['line']} {f['rule']}: {f['message']}")
    print(f"performance checks: {sum(f['material'] for f in findings)} material, {sum(not f['material'] for f in findings)} minor")
    return 1 if any(f["material"] for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
