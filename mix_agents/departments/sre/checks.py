"""SRE mechanical checks (department.yaml tool): secrets/PII in log statements, outbound HTTP calls without a timeout,
high-cardinality metric labels, alert rules without runbook/severity/for, SLO definitions without an SLI, and a FastAPI app
without /health and /ready routes. Exit 1 = MATERIAL. Usage: python -m mix_agents.departments.sre.checks [root]"""
from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

_SKIP = {".venv", "node_modules", "rubrics", ".git", "_contract"}
LOG_CALL = re.compile(r"\b(?:logger|logging|log)\.(?:debug|info|warning|warn|error|exception|critical)\s*\(|\bprint\s*\(")
SENSITIVE = re.compile(r"\b(password|passwd|secret|token|api_key|apikey|authorization|cookie|set-cookie|ssn|credit_card)\b", re.I)
HTTP_CALL = re.compile(r"\b(?:httpx|requests)\.(?:get|post|put|patch|delete|head|request)\s*\(")
METRIC_CTOR = re.compile(r"\b(?:Counter|Gauge|Histogram|Summary)\s*\(")
BAD_LABEL = re.compile(r"[\"'](user_id|request_id|trace_id|session_id|email|url|path|query)[\"']")
FASTAPI = re.compile(r"\bFastAPI\s*\(")
ROUTE = re.compile(r"@\w+\.(?:get|api_route)\(\s*[\"']([^\"']+)[\"']")


def _py_files(root: Path):
    for p in root.rglob("*.py"):
        if _SKIP & set(p.parts) or "tests" in p.parts:
            continue
        yield p


def _finding(rel: str, line: int, rule: str, msg: str, material: bool = True) -> dict:
    return {"file": rel, "line": line, "rule": rule, "message": msg, "material": material}


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    has_app, routes = False, set()
    for p in _py_files(root):
        rel = str(p.relative_to(root))
        src = p.read_text(encoding="utf-8", errors="replace")
        if FASTAPI.search(src):
            has_app = True
        routes |= set(ROUTE.findall(src))
        for i, line in enumerate(src.splitlines(), 1):
            if LOG_CALL.search(line) and SENSITIVE.search(line) and "redact" not in line.lower() and "***" not in line:
                out.append(_finding(rel, i, "SRE-LOG-SENSITIVE", f"log statement mentions a sensitive field: {line.strip()[:100]}"))
            if HTTP_CALL.search(line) and "timeout" not in line:
                # multi-line calls: look ahead a few lines for timeout=
                window = "\n".join(src.splitlines()[i - 1:i + 4])
                if "timeout" not in window:
                    out.append(_finding(rel, i, "SRE-NO-TIMEOUT", "outbound HTTP call without a timeout"))
            if METRIC_CTOR.search(line):
                window = "\n".join(src.splitlines()[i - 1:i + 3])
                m = BAD_LABEL.search(window)
                if m and ("labelnames" in window or "labels" in window or "[" in window):
                    out.append(_finding(rel, i, "SRE-METRIC-CARDINALITY", f"metric label {m.group(1)!r} is unbounded (per user/request/url)"))
    if has_app:
        if not any(r.rstrip("/") in ("/health", "/healthz", "/livez") for r in routes):
            out.append(_finding(".", 0, "SRE-NO-HEALTH", "FastAPI app without a /health (or /healthz) route"))
        if not any(r.rstrip("/") in ("/ready", "/readyz", "/readiness") for r in routes):
            out.append(_finding(".", 0, "SRE-NO-READY", "FastAPI app without a /ready (or /readyz) route"))
    if yaml is not None:
        for p in list(root.rglob("*.yml")) + list(root.rglob("*.yaml")):
            if _SKIP & set(p.parts) or ".github" in p.parts:
                continue
            rel = str(p.relative_to(root))
            try:
                doc = yaml.safe_load(p.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            if not isinstance(doc, dict):
                continue
            for g in doc.get("groups") or []:
                for r in (g.get("rules") or []) if isinstance(g, dict) else []:
                    if not isinstance(r, dict) or "alert" not in r:
                        continue
                    ann, labels = r.get("annotations") or {}, r.get("labels") or {}
                    name = r["alert"]
                    if not any(k.lower().startswith("runbook") for k in ann):
                        out.append(_finding(rel, 0, "SRE-ALERT-NO-RUNBOOK", f"alert {name} has no runbook annotation"))
                    if "severity" not in labels:
                        out.append(_finding(rel, 0, "SRE-ALERT-NO-SEVERITY", f"alert {name} has no severity label"))
                    if "for" not in r:
                        out.append(_finding(rel, 0, "SRE-ALERT-NO-FOR", f"alert {name} fires without a 'for:' confirmation window"))
                    if not any(k in ann for k in ("summary", "description", "action")):
                        out.append(_finding(rel, 0, "SRE-ALERT-NO-ACTION", f"alert {name} has no summary/description/action annotation"))
            for s in doc.get("slos") or []:
                if not isinstance(s, dict):
                    continue
                name = s.get("name", "?")
                sli = s.get("sli") or {}
                if not isinstance(sli, dict) or not (sli.get("query") or (sli.get("good") and sli.get("valid")) or (sli.get("good") and sli.get("total"))):
                    out.append(_finding(rel, 0, "SRE-SLO-NO-SLI", f"SLO {name} has no SLI definition (query or good/valid events)"))
                obj = s.get("objective", s.get("target"))
                if obj is None or not s.get("window"):
                    out.append(_finding(rel, 0, "SRE-SLO-NO-TARGET", f"SLO {name} has no objective or window"))
                elif float(obj) >= 100 or float(obj) == 1.0:
                    out.append(_finding(rel, 0, "SRE-SLO-100", f"SLO {name} targets 100%: no error budget"))
    return out


def main(argv: list[str]) -> int:
    root = (Path(argv[1]) if len(argv) > 1 else Path(".")).resolve()
    findings = scan(root)
    for f in findings:
        print(f"{'MATERIAL' if f['material'] else 'MINOR'} {f['file']}:{f['line']} {f['rule']}: {f['message']}")
    print(f"sre checks: {sum(f['material'] for f in findings)} material, {sum(not f['material'] for f in findings)} minor")
    return 1 if any(f["material"] for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
