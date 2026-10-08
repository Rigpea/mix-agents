"""Delivery mechanical checks (department.yaml tool): every plan under docs/delivery/ has a Tasks table whose rows carry an owner,
a known department, an evidence kind and a state; the dependency graph is acyclic and names only existing tasks; rows marked done
cite evidence; no placeholders; WIP per owner (minor). Exit 1 = MATERIAL. Usage: python -m mix_agents.departments.delivery.checks [root]"""
from __future__ import annotations

import re
import sys
from pathlib import Path

STATES = {"ready", "in_progress", "blocked", "in_review", "done", "dropped", "later"}
PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum|someone|\?\?\?)\b", re.I)
EVIDENCE_REF = re.compile(r"(\.md|\.py|\.json|\.jsonl|\.txt|/|#\d+|run[- ]?\w*[:=]?\s*\w+|verdict|tests?\s*\d|passed|commit\s+[0-9a-f]{7,})", re.I)
WIP_LIMIT = 2


def _known_departments() -> set[str]:
    try:
        from mix_agents.departments import department_names
        return set(department_names()) | {"owner", "fleet"}
    except Exception:  # pragma: no cover
        return set()


def _tables(src: str):
    """Yield (heading, header_cells, rows[(line_no, cells)]) for every pipe table in a markdown file."""
    lines = src.splitlines()
    heading, i = "", 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
        if line.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            header = [c.strip().lower() for c in line.strip().strip("|").split("|")]
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append((j + 1, [c.strip() for c in lines[j].strip().strip("|").split("|")]))
                j += 1
            yield heading, header, rows
            i = j
            continue
        i += 1


def _col(header: list[str], *names: str) -> int | None:
    for n in names:
        for k, h in enumerate(header):
            if h == n or h.startswith(n):
                return k
    return None


def _cycle(graph: dict[str, list[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> list[str] | None:
        state[n] = 1; stack.append(n)
        for m in graph.get(n, []):
            if state.get(m) == 1:
                return stack[stack.index(m):] + [m]
            if state.get(m) is None:
                c = visit(m)
                if c:
                    return c
        stack.pop(); state[n] = 2
        return None

    for n in list(graph):
        if state.get(n) is None:
            c = visit(n)
            if c:
                return c
    return None


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    depts = _known_departments()
    base = root / "docs" / "delivery"
    files = sorted(base.rglob("*.md")) if base.exists() else []

    def f(rel, line, rule, msg, material=True):
        out.append({"file": rel, "line": line, "rule": rule, "message": msg, "material": material})

    for p in files:
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        for m in PLACEHOLDER.finditer(src):
            f(rel, src.count("\n", 0, m.start()) + 1, "DEL-PLACEHOLDER", f"placeholder {m.group(0)!r}")
        if not p.name.startswith("plan"):
            continue
        tables = [(h, hdr, rows) for h, hdr, rows in _tables(src) if _col(hdr, "id") is not None and _col(hdr, "owner") is not None]
        if not tables:
            f(rel, 1, "DEL-NO-TASK-TABLE", "plan has no Tasks table with id and owner columns")
            continue
        for heading, hdr, rows in tables:
            ci, co, cd, cdep, cev, cst = (_col(hdr, "id"), _col(hdr, "owner"), _col(hdr, "department", "dept"), _col(hdr, "depends", "deps", "dependencies"),
                                          _col(hdr, "evidence"), _col(hdr, "state", "status"))
            ids = {r[ci].strip().strip("`") for _, r in rows if len(r) > ci and r[ci].strip()}
            graph: dict[str, list[str]] = {}
            wip: dict[str, int] = {}
            for line, r in rows:
                get = lambda c: (r[c].strip() if c is not None and c < len(r) else "")
                tid = get(ci).strip("`")
                if not tid:
                    continue
                owner = get(co)
                if not owner or PLACEHOLDER.search(owner) or owner in ("-", "?"):
                    f(rel, line, "DEL-OWNER", f"task {tid} has no owner")
                dept = get(cd).lower()
                if cd is None:
                    f(rel, line, "DEL-NO-DEPARTMENT-COLUMN", "Tasks table has no department column"); break
                if depts and dept and dept not in depts:
                    f(rel, line, "DEL-DEPT-UNKNOWN", f"task {tid}: department {dept!r} is not registered ({', '.join(sorted(depts))})")
                if not dept:
                    f(rel, line, "DEL-DEPT-UNKNOWN", f"task {tid} has no department")
                ev = get(cev)
                if cev is None or not ev or ev in ("-", "?"):
                    f(rel, line, "DEL-EVIDENCE-KIND", f"task {tid} has no evidence kind")
                st = get(cst).lower().replace(" ", "_").replace("-", "_")
                if cst is None or st not in STATES:
                    f(rel, line, "DEL-STATE", f"task {tid}: state {st!r} is not one of {sorted(STATES)}")
                if st == "done" and not EVIDENCE_REF.search(ev):
                    f(rel, line, "DEL-DONE-UNVERIFIED", f"task {tid} is done but its evidence cell cites no run, verdict, path or commit: {ev!r}")
                if st == "in_progress":
                    wip[owner] = wip.get(owner, 0) + 1
                deps = [d.strip().strip("`") for d in re.split(r"[,;\s]+", get(cdep)) if d.strip() and d.strip() not in ("-", "none", "—")]
                graph[tid] = deps
                for d in deps:
                    if d not in ids:
                        f(rel, line, "DEL-DEP-UNKNOWN", f"task {tid} depends on {d!r}, which is not in the table")
            cyc = _cycle({k: [d for d in v if d in ids] for k, v in graph.items()})
            if cyc:
                f(rel, 1, "DEL-CYCLE", "dependency cycle: " + " -> ".join(cyc))
            for owner, n in wip.items():
                if n > WIP_LIMIT:
                    f(rel, 1, "DEL-WIP", f"{owner} has {n} tasks in progress (limit {WIP_LIMIT})", material=False)
    return out


def main(argv: list[str]) -> int:
    root = (Path(argv[1]) if len(argv) > 1 else Path(".")).resolve()
    findings = scan(root)
    for x in findings:
        print(f"{'MATERIAL' if x['material'] else 'MINOR'} {x['file']}:{x['line']} {x['rule']}: {x['message']}")
    print(f"delivery checks: {sum(x['material'] for x in findings)} material, {sum(not x['material'] for x in findings)} minor")
    return 1 if any(x["material"] for x in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
