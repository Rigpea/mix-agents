"""API contract checks (department.yaml tool): export the FastAPI app's OpenAPI document, lint it with Spectral (errors are
material), run Schemathesis conformance checks through the backend department's runner (violations are material), and flag
undocumented error responses (a route raising HTTPException(status) whose operation does not document that status).
Exit 1 = MATERIAL. Usage: python -m mix_agents.departments.api.checks [root]"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from mix_agents.departments.backend.audit import export_openapi, find_app_target, schemathesis_run, spectral_lint

_RAISES = re.compile(r"HTTPException\(\s*(?:status_code\s*=\s*)?(\d{3})")


def undocumented_statuses(root: Path, spec: dict) -> list[str]:
    """Routes in app code raising HTTPException(NNN) where the OpenAPI operation lacks that response: best-effort by file scan."""
    documented = set()
    for path, ops in (spec.get("paths") or {}).items():
        for method, op in ops.items():
            if isinstance(op, dict):
                for code in (op.get("responses") or {}):
                    documented.add(str(code))
    raised = set()
    for p in root.rglob("*.py"):
        if ".venv" in p.parts or "tests" in p.parts or "_contract" in p.parts:
            continue
        raised |= set(_RAISES.findall(p.read_text(encoding="utf-8", errors="replace")))
    missing = sorted(c for c in raised if c not in documented and c != "422")
    return [f"HTTPException({c}) raised somewhere but no operation documents a {c} response" for c in missing]


def main(argv: list[str]) -> int:
    root = (Path(argv[1]) if len(argv) > 1 else Path(".")).resolve()
    target = find_app_target(root)
    if not target:
        print("api checks: no FastAPI app found (app.main:app, main:app, ...); nothing to check")
        return 0
    out = root / "_api_check_openapi.json"
    findings: list[str] = []
    try:
        exp = export_openapi(root, target, out)
        if not exp.get("ok"):
            print(f"openapi export failed: {exp.get('error')}")
            return 1
        print(f"openapi: {exp['paths']} paths, {exp['operations']} operations from {target}")
        spec = json.loads(out.read_text())
        sp = spectral_lint(out)
        if sp.get("ok"):
            print(f"spectral: {sp.get('errors')} errors, {sp.get('warnings')} warnings")
            findings += [f"spectral error {f['rule']}: {f['message']} @ {f['path']}" for f in sp.get("findings", []) if f["severity"] == "error"]
        else:
            print(f"spectral: {sp.get('skipped')}")
        st = schemathesis_run(root, target, out, max_examples=10)
        if st.get("skipped"):
            print(f"schemathesis: {st['skipped']}")
        else:
            print(f"schemathesis: {st.get('passed')} operations passed, {st.get('failed')} failed")
            if not st.get("ok"):
                findings.append(f"schemathesis: {st.get('failed')} operation(s) violate the documented contract\n" + (st.get("output") or "")[-600:])
        findings += undocumented_statuses(root, spec)
    finally:
        out.unlink(missing_ok=True)
    for f in findings:
        print(f"MATERIAL {f}")
    print(f"api checks: {len(findings)} material finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
