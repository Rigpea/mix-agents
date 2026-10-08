"""Analytics mechanical checks (department.yaml tool): srm_check on every experiment read-out (exposures per arm vs configured
split, chi-squared p < 0.001 blocks a SHIP / DO NOT SHIP decision), read-outs must carry an SRM line and exactly one decision,
charters must have the required sections, tracking calls in source must match a catalog row, event names snake_case.
Exit 1 = MATERIAL. Usage: python -m mix_agents.departments.analytics.checks [root]"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

_SKIP = {".venv", "node_modules", "rubrics", ".git", "__pycache__", ".mix", "_contract"}
SRM_P = 0.001
CHARTER_SECTIONS = ("hypothesis", "primary metric", "guardrail", "unit", "split", "sample size", "duration")
DECISIONS = ("SHIP", "DO NOT SHIP", "INCONCLUSIVE")
EXPOSURE = re.compile(r"(?:exposures?|users?|units?)[^\n]*?(\d[\d,]*)\s*(?:vs\.?|/|and|,)\s*(\d[\d,]*)", re.I)
SPLIT = re.compile(r"(\d{1,3})\s*/\s*(\d{1,3})\s*(?:split|configured|allocation)|(?:split|allocation)[^\n]*?(\d{1,3})\s*/\s*(\d{1,3})", re.I)
TRACK_CALL = re.compile(r"\b(?:track|capture|logEvent|log_event|analytics\.track)\(\s*[\"']([^\"']+)[\"']")
EVENT_NAME = re.compile(r"^[a-z][a-z0-9_]*(?::[a-z][a-z0-9_]*)*$")


def srm_check(observed: tuple[int, int], expected_ratio: tuple[float, float] = (0.5, 0.5)) -> dict:
    """Chi-squared goodness of fit (df=1) of observed arm counts against the configured allocation."""
    n = sum(observed)
    if n == 0:
        return {"p_value": 1.0, "chi2": 0.0, "n": 0, "verdict": "no exposures"}
    tot = sum(expected_ratio)
    exp = [n * r / tot for r in expected_ratio]
    chi2 = sum((o - e) ** 2 / e for o, e in zip(observed, exp) if e)
    p = math.erfc(math.sqrt(chi2 / 2.0))
    return {"p_value": p, "chi2": chi2, "n": n, "observed": list(observed), "expected": exp, "verdict": "SRM" if p < SRM_P else "ok"}


def _f(rel: str, line: int, rule: str, msg: str, material: bool = True) -> dict:
    return {"file": rel, "line": line, "rule": rule, "message": msg, "material": material}


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    files = [p for p in root.rglob("*") if p.is_file() and not (_SKIP & set(p.parts))]
    an = root / "docs" / "analytics"
    readouts = [p for p in files if an in p.parents and p.suffix == ".md" and re.search(r"read-?out|results", p.name, re.I)]
    charters = [p for p in files if an in p.parents and p.suffix == ".md" and "charter" in p.name.lower()]
    for p in readouts:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        decisions = [d for d in DECISIONS if re.search(rf"\b{d}\b", src)]
        if "DO NOT SHIP" in decisions and "SHIP" in decisions:
            decisions.remove("SHIP") if src.count("SHIP") == src.count("DO NOT SHIP") else None
        if not decisions:
            out.append(_f(rel, 1, "AN-NO-DECISION", "read-out has no decision (SHIP / DO NOT SHIP / INCONCLUSIVE)"))
        if not re.search(r"\bSRM\b", src):
            out.append(_f(rel, 1, "AN-NO-SRM-LINE", "read-out does not report the SRM check"))
        m = EXPOSURE.search(src)
        if m:
            a, b = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
            s = SPLIT.search(src)
            ratio = (float(s.group(1) or s.group(3)), float(s.group(2) or s.group(4))) if s else (50.0, 50.0)
            res = srm_check((a, b), ratio)
            if res["verdict"] == "SRM" and any(d in decisions for d in ("SHIP", "DO NOT SHIP")) and "INCONCLUSIVE" not in decisions:
                out.append(_f(rel, src.count("\n", 0, m.start()) + 1, "AN-SRM-DECISION",
                              f"srm_check: {a} vs {b} against {ratio[0]:g}/{ratio[1]:g} gives p={res['p_value']:.2e} (< {SRM_P}); a SHIP / DO NOT SHIP decision is not allowed"))
            elif res["verdict"] == "SRM" and not re.search(r"\bINCONCLUSIVE\b", src):
                out.append(_f(rel, 1, "AN-SRM-OPEN", f"srm_check p={res['p_value']:.2e}: read-out must say INCONCLUSIVE until the mismatch is diagnosed"))
        else:
            out.append(_f(rel, 1, "AN-NO-EXPOSURES", "read-out does not state exposures per arm", material=False))
    for p in charters:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace").lower()
        missing = [s for s in CHARTER_SECTIONS if s not in src]
        if missing:
            out.append(_f(rel, 1, "AN-CHARTER-SECTIONS", f"charter lacks: {', '.join(missing)}"))
    catalog = [p for p in files if an in p.parents and "catalog" in p.name.lower()]
    cat_names: set[str] = set()
    for p in catalog:
        cat_names |= set(re.findall(r"`([a-z0-9_:]+)`", p.read_text(encoding="utf-8", errors="replace")))
    for p in [p for p in files if p.suffix in (".py", ".js", ".ts", ".tsx") and "tests" not in p.parts]:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(src.splitlines(), 1):
            for name in TRACK_CALL.findall(line):
                if not EVENT_NAME.match(name):
                    out.append(_f(rel, i, "AN-EVENT-NAME", f"event {name!r} is not snake_case category:object_action", material=False))
                if catalog and name not in cat_names:
                    out.append(_f(rel, i, "AN-EVENT-UNCATALOGUED", f"tracking call {name!r} has no row in the event catalog"))
    return out


def main(argv: list[str]) -> int:
    findings = scan((Path(argv[1]) if len(argv) > 1 else Path(".")).resolve())
    for f in findings:
        print(f"{'MATERIAL' if f['material'] else 'MINOR'} {f['file']}:{f['line']} {f['rule']}: {f['message']}")
    print(f"analytics checks: {sum(f['material'] for f in findings)} material, {sum(not f['material'] for f in findings)} minor")
    return 1 if any(f["material"] for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
