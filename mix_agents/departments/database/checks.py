"""Database mechanical checks (department.yaml tools): migration files must have a downgrade, no destructive DDL without an
`# approved-destructive:` marker, no dynamic structure (loops over tables), no string-built SQL in migrations. Exit 1 = MATERIAL.
Usage: python -m mix_agents.departments.database.checks [root]"""
from __future__ import annotations

import re
import sys
from pathlib import Path

DESTRUCTIVE = re.compile(r"op\.drop_(table|column|constraint|index)\(|DROP\s+(TABLE|COLUMN)|ALTER\s+TABLE\s+\S+\s+DROP|TRUNCATE\s", re.I)
DYNAMIC = re.compile(r"^\s*for\s+\w+\s+in\s+.*:\s*$[\s\S]{0,300}?op\.(create|drop|add|alter)", re.M)
STRING_SQL = re.compile(r"op\.execute\(\s*f[\"']|op\.execute\([^)]*%s|\.format\(", re.I)
MIGRATION_DIRS = ("alembic", "migrations", "db/migrations", "prisma/migrations")


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    files: list[Path] = []
    for d in MIGRATION_DIRS:
        p = root / d
        if p.exists():
            files += [f for f in p.rglob("*.py") if f.name != "env.py"] + list(p.rglob("*.sql"))
    for f in files:
        rel = str(f.relative_to(root)); src = f.read_text(encoding="utf-8", errors="replace")
        if f.suffix == ".py" and "def upgrade" in src and "def downgrade" not in src:
            out.append({"file": rel, "line": 1, "rule": "DB-NO-DOWNGRADE", "message": "migration has no downgrade(); every migration must be reversible or justify why"})
        if f.suffix == ".py" and re.search(r"def downgrade\(\)[^\n]*:\s*\n\s*(pass|raise NotImplementedError)", src):
            out.append({"file": rel, "line": 1, "rule": "DB-EMPTY-DOWNGRADE", "message": "downgrade() is a stub"})
        for m in DESTRUCTIVE.finditer(src):
            line = src.count("\n", 0, m.start()) + 1
            window = src[max(0, m.start() - 400):m.start()]
            if "# approved-destructive:" not in window:
                out.append({"file": rel, "line": line, "rule": "DB-DESTRUCTIVE", "message": "destructive change without an '# approved-destructive: <owner, date, backup>' marker (expand -> migrate -> contract)"})
        for m in DYNAMIC.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "DB-DYNAMIC", "message": "migration structure built in a loop; migrations must be explicit"})
        for m in STRING_SQL.finditer(src):
            out.append({"file": rel, "line": src.count("\n", 0, m.start()) + 1, "rule": "DB-STRING-SQL", "message": "string-built SQL in a migration; use bound parameters or literal DDL"})
    return out


def main(argv: list[str]) -> int:
    findings = scan((Path(argv[1]) if len(argv) > 1 else Path(".")).resolve())
    for f in findings:
        print(f"{f['file']}:{f['line']} {f['rule']} {f['message']}")
    print(f"db checks: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
