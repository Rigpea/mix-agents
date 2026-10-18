"""TLPP department mechanical checks (department.yaml tool). Exit 1 = MATERIAL.

    python -m mix_agents.departments.tlpp.checks [root]

Scan reports (docs/tlpp/scans/<slug>/report.md) are checked against their export (export.json in the same folder, written by the
scanner tool): the export exists; the market view beside it is fresh; the report's Numbers table matches the export's counts; the
scan ran inside the department caps; every quote in the Evidence section is a quote the export holds, attributed to its handle;
every underserved need named in the report is a need statement the export holds; importance and satisfaction figures are labelled
as estimates when no rating exists.

Pyramid step documents (docs/tlpp/products/<product>/N-<step>.md) are checked for the method's guard rails: need statements written as
features (problem space before solution space), Kano classes without a date, features that cite no need, metrics without a
measurement method, a customer test outside the 5-8 people range, a step 6 or 7 decision that is not one of persevere, pivot,
stop with 'Decision: owner', and placeholders anywhere.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum|someone|\?\?\?)\b", re.I)
FEATURE_WORDS = re.compile(r"\b(button|dropdown|dashboard|api|endpoint|widget|toggle|modal|plugin|integration with|screen|page|export to csv|notification)\b", re.I)
ESTIMATE = re.compile(r"estimat|from online text|sample size zero|no ratings yet", re.I)
DECISION = re.compile(r"\b(persevere|pivot|stop)\b", re.I)
STEP_FILES = {
    "1-target-customer.md": {"sections": ["Hypothesis", "Segments", "Persona", "Screener", "Evidence", "Status", "Open questions"]},
    "2-underserved-needs.md": {"sections": ["Needs", "Importance and satisfaction", "Hierarchy", "Kano", "Rankings", "Underserved needs", "Open questions"]},
    "3-value-proposition.md": {"sections": ["Needs versus alternatives", "Must-haves", "Performance", "Delighters", "Differentiation", "Open questions"]},
    "4-feature-set.md": {"sections": ["Features", "Stories", "Prioritisation", "MVP scope", "Out", "Open questions"]},
    "5-ux-prototype.md": {"sections": ["Fidelity", "Flows", "Design principles", "Prototype plan", "Open questions"]},
    "6-customer-test.md": {"sections": ["Who", "Script", "Measures", "Results", "Learnings", "Decision", "Open questions"]},
    "7-iterate.md": {"sections": ["Fit signal", "Metrics", "Retention", "Business equation", "Experiments", "Decision", "Open questions"]},
}


def _caps() -> dict:
    try:
        import yaml
        spec = yaml.safe_load((Path(__file__).with_name("department.yaml")).read_text(encoding="utf-8")) or {}
        return dict(spec.get("limits") or {})
    except Exception:  # pragma: no cover
        return {}


def _section(src: str, name: str) -> str:
    m = re.search(rf"^##\s+{re.escape(name)}\s*$(.*?)(?=^##\s|\Z)", src, flags=re.M | re.S)
    return m.group(1) if m else ""


def _tables(src: str):
    lines = src.splitlines()
    i = 0
    while i < len(lines) - 1:
        if lines[i].strip().startswith("|") and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            header = [c.strip().lower() for c in lines[i].strip().strip("|").split("|")]
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append((j + 1, [c.strip() for c in lines[j].strip().strip("|").split("|")]))
                j += 1
            yield header, rows
            i = j
            continue
        i += 1


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", s.lower())).strip()


def check_scan_report(root: Path, md: Path, caps: dict) -> list[dict]:
    rel, src = str(md.relative_to(root)), md.read_text(encoding="utf-8", errors="replace")
    out: list[dict] = []

    def f(line, rule, msg, material=True):
        out.append({"file": rel, "line": line, "rule": rule, "message": msg, "material": material})

    export_path = md.with_name("export.json")
    if not export_path.exists():
        f(1, "TLPP-NO-EXPORT", "no export.json in the scan folder; the scanner tool writes it (scanner export <scan-id>)")
        return out
    try:
        ex = json.loads(export_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        f(1, "TLPP-EXPORT-INVALID", f"export is not valid JSON: {e}")
        return out
    counts, scan = ex.get("counts", {}), ex.get("scan", {})
    limits = scan.get("limits", {}) or {}
    market = md.with_name("market.html")
    if not market.exists():
        f(1, "TLPP-MARKET-MISSING", "no market.html in the scan folder; run: python -m mix_agents.departments.tlpp.scanner render .")
    else:
        from mix_agents.departments.tlpp.scanner import export_hash
        m = re.search(r'<meta name="export-hash" content="([0-9a-f]{64})">', market.read_text(encoding="utf-8", errors="replace"))
        if not m or m.group(1) != export_hash(ex):
            f(1, "TLPP-MARKET-STALE", "market.html was generated from an older export; run: python -m mix_agents.departments.tlpp.scanner render .")
    for name in ("people.json", "personas.json", "needs.json"):
        if not md.with_name(name).exists():
            f(1, "TLPP-SPLIT-MISSING", f"{name} is missing from the scan folder; run the render command", material=False)
    # caps: the scan the export records must have been admitted inside the department's caps (a one-time time extension
    # granted by an explicit resume is folded back out: admitted_limits)
    from mix_agents.departments.tlpp.scanner import admitted_limits
    admitted = admitted_limits(limits)
    for key, cap_key in (("people_target", "max_people_per_scan"), ("posts_cap", "max_posts_per_scan"), ("time_cap_seconds", "max_time_seconds_per_scan"),
                         ("api_call_cap", "max_api_calls_per_scan")):
        if caps.get(cap_key) is not None and admitted.get(key) is not None and float(admitted[key]) > float(caps[cap_key]):
            f(1, "TLPP-CAP-EXCEEDED", f"the scan's {key} {admitted[key]} exceeds the department cap {cap_key}={caps[cap_key]}")
    if caps.get("max_cost_usd_per_scan") is not None and limits.get("cost_cap_usd") is not None and float(limits["cost_cap_usd"]) > float(caps["max_cost_usd_per_scan"]):
        f(1, "TLPP-CAP-EXCEEDED", f"the scan's cost cap {limits['cost_cap_usd']} exceeds the department cap {caps['max_cost_usd_per_scan']}")
    allowed = [p.lower() for p in caps.get("platforms") or []]
    for p in scan.get("platforms") or []:
        if allowed and p.lower() not in allowed:
            f(1, "TLPP-CAP-EXCEEDED", f"platform {p} is not in the department's allowed list")
    # numbers: a `| metric | value |` table whose rows name people / personas / needs must match the export
    expected = {"people": counts.get("people"), "personas": counts.get("personas"), "needs": counts.get("needs"), "distinct people": ex.get("report", {}).get("distinct_people")}
    seen = set()
    for header, rows in _tables(src):
        if len(header) >= 2 and header[0] in ("metric", "count", "number", "what"):
            for line, r in rows:
                key = _norm(r[0])
                for name, value in expected.items():
                    if key == name or key.endswith(" " + name) or key.startswith(name + " "):
                        seen.add(name)
                        digits = re.sub(r"[^\d]", "", r[1].split("(")[0]) if len(r) > 1 else ""
                        if value is not None and digits and int(digits) != int(value):
                            f(line, "TLPP-NUMBER-MISMATCH", f"{name}: the report says {r[1]!r}, the export says {value}")
    for name in ("people", "personas", "needs"):
        if name not in seen:
            f(1, "TLPP-NUMBERS-MISSING", f"the Numbers table has no '{name}' row (the export has {expected[name]})")
    # evidence: quotes must exist in the export and be attributed to the handle that said them
    quotes = {}
    for person in ex.get("people", []):
        for q in person.get("quotes", []) or []:
            quotes[_norm(q)[:120]] = person.get("handle", "")
    evidence = _section(src, "Evidence")
    for m in re.finditer(r'[“"]([^”"]{15,})[”"]', evidence):
        quoted = _norm(m.group(1))[:120]
        line = src.count("\n", 0, src.find(m.group(0))) + 1
        hit = next((h for q, h in quotes.items() if quoted and (quoted in q or q in quoted)), None)
        if hit is None:
            f(line, "TLPP-QUOTE-NOT-IN-EXPORT", f"quote not found among the export's quotes: {m.group(1)[:60]!r}")
        elif hit and hit.split(":")[-1] not in evidence[max(0, evidence.find(m.group(0)) - 300): evidence.find(m.group(0)) + len(m.group(0)) + 300]:
            f(line, "TLPP-QUOTE-UNATTRIBUTED", f"quote is not attributed to its handle {hit} nearby: {m.group(1)[:50]!r}")
    if not re.search(r'[“"][^”"]{15,}[”"]', evidence):
        f(1, "TLPP-NO-EVIDENCE", "the Evidence section carries no quoted words from the people found")
    # underserved needs named in the report must be need statements from the export
    statements = {_norm(n.get("statement", "")) for n in ex.get("needs", [])}
    under = _section(src, "Underserved needs")
    named = 0
    for header, rows in _tables(under):
        if header and header[0] in ("need", "statement", "underserved need"):
            for line, r in rows:
                named += 1
                if _norm(r[0]) not in statements and not any(_norm(r[0]) in s or s in _norm(r[0]) for s in statements if s):
                    f(line, "TLPP-NEED-NOT-IN-EXPORT", f"underserved need is not a need statement the scan produced: {r[0][:60]!r}")
    if named == 0:
        f(1, "TLPP-NO-UNDERSERVED", "the Underserved needs section has no table with a 'need' column")
    # importance / satisfaction without ratings are estimates and must say so
    if re.search(r"importance|satisfaction", src, re.I) and not ESTIMATE.search(src):
        f(1, "TLPP-UNLABELLED-ESTIMATE", "importance/satisfaction figures appear without an 'estimated from online text' label (no ratings exist yet)")
    for m in PLACEHOLDER.finditer(src):
        f(src.count("\n", 0, m.start()) + 1, "TLPP-PLACEHOLDER", f"placeholder {m.group(0)!r}")
    return out


def check_step(root: Path, md: Path) -> list[dict]:
    rel, src = str(md.relative_to(root)), md.read_text(encoding="utf-8", errors="replace")
    out: list[dict] = []

    def f(line, rule, msg, material=True):
        out.append({"file": rel, "line": line, "rule": rule, "message": msg, "material": material})

    step = md.name
    for m in PLACEHOLDER.finditer(src):
        f(src.count("\n", 0, m.start()) + 1, "TLPP-PLACEHOLDER", f"placeholder {m.group(0)!r}")
    if step == "2-underserved-needs.md":
        for header, rows in _tables(_section(src, "Needs") + _section(src, "Underserved needs")):
            if header and header[0] in ("need", "statement"):
                for line, r in rows:
                    if FEATURE_WORDS.search(r[0]):
                        f(line, "TLPP-FEATURE-SHAPED-NEED", f"need statement names a solution, not a benefit: {r[0][:60]!r}", material=False)
        if re.search(r"importance|satisfaction", src, re.I) and not ESTIMATE.search(src) and not re.search(r"\bn\s*=\s*\d+|sample size\s*\d+|\d+\s+(respondents|interviews|ratings)", src, re.I):
            f(1, "TLPP-UNLABELLED-ESTIMATE", "importance/satisfaction figures without a sample size or an 'estimated' label")
        kano = _section(src, "Kano")
        if kano.strip() and not re.search(r"\b20\d\d-\d\d-\d\d\b", kano):
            f(1, "TLPP-KANO-NO-DATE", "Kano classes carry no date (classes migrate over time)")
    if step == "4-feature-set.md":
        for header, rows in _tables(_section(src, "Features")):
            if header and header[0] in ("feature", "id"):
                need_col = next((k for k, h in enumerate(header) if h.startswith("need")), None)
                if need_col is None:
                    f(1, "TLPP-FEATURE-NO-NEED-COLUMN", "the Features table has no 'need' column"); break
                for line, r in rows:
                    if need_col >= len(r) or not r[need_col].strip() or r[need_col].strip() in ("-", "none"):
                        f(line, "TLPP-FEATURE-NO-NEED", f"feature cites no need: {r[0][:50]!r}")
    if step == "6-customer-test.md":
        who = _section(src, "Who")
        n = [int(x) for x in re.findall(r"\b(\d{1,2})\s+(?:people|users|customers|participants|interviews)", who, re.I)]
        if not n:
            f(1, "TLPP-TEST-NO-COUNT", "the Who section does not say how many people are tested (5 to 8 per round)")
        elif not any(5 <= k <= 8 for k in n):
            f(1, "TLPP-TEST-COUNT", f"the test round plans {n} people; the method expects 5 to 8 per round (minor if justified)", material=False)
    if step in ("6-customer-test.md", "7-iterate.md"):
        dec = _section(src, "Decision")
        if dec.strip() and not DECISION.search(dec):
            f(1, "TLPP-DECISION", "the Decision section must say persevere, pivot or stop")
        if dec.strip() and "decision: owner" not in dec.lower():
            f(1, "TLPP-DECISION-OWNER", "the Decision section must end with 'Decision: owner' (the fleet recommends, the owner decides)")
    if step == "7-iterate.md":
        for header, rows in _tables(_section(src, "Metrics")):
            if header and header[0] in ("metric", "name"):
                how = next((k for k, h in enumerate(header) if h.startswith(("how", "measure", "method", "source"))), None)
                if how is None:
                    f(1, "TLPP-METRIC-NO-METHOD-COLUMN", "the Metrics table has no measurement-method column"); break
                for line, r in rows:
                    if how >= len(r) or not r[how].strip():
                        f(line, "TLPP-METRIC-NO-METHOD", f"metric without a measurement method: {r[0][:50]!r}")
    return out


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    base = root / "docs" / "tlpp"
    if not base.exists():
        return out
    caps = _caps()
    for md in sorted(base.rglob("*.md")):
        if md.name == "report.md" and md.parent.parent == base / "scans":
            out.extend(check_scan_report(root, md, caps))
        elif md.name in STEP_FILES and md.parent.parent == base / "products":
            out.extend(check_step(root, md))
        elif md.name in ("README.md", "index.md"):
            continue
        else:
            for m in PLACEHOLDER.finditer(md.read_text(encoding="utf-8", errors="replace")):
                out.append({"file": str(md.relative_to(root)), "line": 1, "rule": "TLPP-PLACEHOLDER", "message": f"placeholder {m.group(0)!r}", "material": True})
    return out


def main(argv: list[str]) -> int:
    root = (Path(argv[1]) if len(argv) > 1 else Path(".")).resolve()
    findings = scan(root)
    for x in findings:
        print(f"{'MATERIAL' if x['material'] else 'MINOR'} {x['file']}:{x['line']} {x['rule']}: {x['message']}")
    print(f"tlpp checks: {sum(x['material'] for x in findings)} material, {sum(not x['material'] for x in findings)} minor")
    return 1 if any(x["material"] for x in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
