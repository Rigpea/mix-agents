"""Security checks a builder can run before finishing (the same tools the harness runs from department.yaml): bandit on the
project's own code, gitleaks on the tree, pip-audit when a requirements.txt exists (advisory), the fleet's static scan.
Exit 1 = a material finding. Usage: python -m mix_agents.departments.security.checks [root]"""
from __future__ import annotations

import sys
from pathlib import Path

from mix_agents.departments.common import load_spec
from mix_agents.departments.common.evidence import run_tool


def main(argv: list[str]) -> int:
    root = (Path(argv[1]) if len(argv) > 1 else Path(".")).resolve()
    spec = load_spec(Path(__file__).resolve().parent)
    changed = [str(p.relative_to(root)) for p in root.rglob("*.py") if ".venv" not in p.parts and "node_modules" not in p.parts]
    material = 0
    for tool in spec.get("tools") or []:
        r = run_tool(root, tool, changed=changed)
        tail = (r.get("output") or "").strip().splitlines()[-1:] or [r.get("reason", "")]
        print(f"{tool['name']}: {r['status']} {('(advisory)' if tool.get('advisory') else '')} {tail[0][:160] if tail else ''}")
        material += bool(r.get("material"))
    print(f"security checks: {material} material finding(s)")
    return 1 if material else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
