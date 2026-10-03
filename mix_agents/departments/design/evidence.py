"""Browse design evidence (audits and screenshots) written by the build loop and the benchmark, for the dashboard."""
from __future__ import annotations

import re
from pathlib import Path

from mix_agents import settings


def evidence_root() -> Path:
    return settings.STATE_DIR / "design_evidence"


def _summary(audit: Path) -> dict:
    text = audit.read_text(encoding="utf-8", errors="replace") if audit.exists() else ""
    m = re.search(r"Verdict: (PASS|FAIL) \(material (\d+), minor (\d+)\); auditor: ([\w-]+)", text)
    return {"verdict": m.group(1) if m else None, "material": int(m.group(2)) if m else None, "minor": int(m.group(3)) if m else None,
            "by": m.group(4) if m else None, "mtime": audit.stat().st_mtime if audit.exists() else None}


def list_evidence(limit: int = 60) -> list[dict]:
    """[{objective, tasks: [{task, attempts: [{name, audit, shots, verdict...}]}]}], newest objectives first."""
    root = evidence_root()
    if not root.exists():
        return []
    out = []
    objs = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    for obj in objs:
        tasks = []
        for task in sorted((p for p in obj.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime):
            attempts = []
            dirs = sorted((p for p in task.iterdir() if p.is_dir() and p.name.startswith("attempt-")), key=lambda p: int(p.name.split("-")[1]))
            if (task / "audit.md").exists():
                dirs.insert(0, task)
            for d in dirs:
                shots = sorted(str(s.relative_to(root)) for s in (d / "shots").glob("*.png")) if (d / "shots").exists() else []
                attempts.append({"name": d.name if d is not task else "single", "audit": str((d / "audit.md").relative_to(root)) if (d / "audit.md").exists() else None,
                                 "shots": shots, **_summary(d / "audit.md")})
            tasks.append({"task": task.name, "attempts": attempts})
        out.append({"objective": obj.name, "tasks": tasks, "mtime": obj.stat().st_mtime})
    return out


def resolve_file(rel: str) -> Path | None:
    """A file inside the evidence root, or None when the path escapes it or does not exist."""
    root = evidence_root().resolve()
    try:
        p = (root / rel).resolve()
    except OSError:
        return None
    if root not in p.parents or not p.is_file() or p.suffix.lower() not in (".md", ".png"):
        return None
    return p
