"""AI-ops mechanical checks (department.yaml tool): eval datasets under evals/ are well-formed (every item has id, input and
expected or rubric; ids unique), run records (evals/runs/*.json[l] or docs/evals/*.md) carry dataset, model, cost and date,
no secret-looking strings in prompts, datasets, configs or traces, a budget/cost limit is declared somewhere a call can see
it, model calls in source are not made without a budget reference (minor). Exit 1 = MATERIAL.
Usage: python -m mix_agents.departments.aiops.checks [root]"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

_SKIP = {".venv", "node_modules", "rubrics", ".git", "__pycache__", ".mix", "_contract"}
SECRET = re.compile(r"(sk-[A-Za-z0-9]{20,}|sk-or-v1-[0-9a-f]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
RUN_FIELDS = ("dataset", "model", "cost", "date")
BUDGET = re.compile(r"\b(max_cost|cost_cap|budget|max_usd|spend_limit)\b", re.I)
MODEL_CALL = re.compile(r"\.(chat\.completions\.create|messages\.create|responses\.create|generate_content)\(")


def _f(rel: str, line: int, rule: str, msg: str, material: bool = True) -> dict:
    return {"file": rel, "line": line, "rule": rule, "message": msg, "material": material}


def _load_items(p: Path):
    text = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix == ".jsonl":
        items = []
        for ln in text.splitlines():
            ln = ln.strip()
            if ln:
                items.append(json.loads(ln))
        return items
    if p.suffix == ".json":
        doc = json.loads(text)
    elif yaml is not None:
        doc = yaml.safe_load(text)
    else:
        return []
    if isinstance(doc, dict):
        doc = doc.get("items") or doc.get("tests") or doc.get("cases") or []
    return doc if isinstance(doc, list) else []


def scan(root: Path) -> list[dict]:
    out: list[dict] = []
    files = [p for p in root.rglob("*") if p.is_file() and not (_SKIP & set(p.parts))]
    evals_dir = root / "evals"
    datasets = [p for p in files if evals_dir in p.parents and p.suffix in (".yaml", ".yml", ".json", ".jsonl") and "runs" not in p.parts]
    for p in datasets:
        rel = str(p.relative_to(root))
        try:
            items = _load_items(p)
        except Exception as e:  # noqa: BLE001
            out.append(_f(rel, 1, "AIOPS-DATASET-UNREADABLE", f"cannot parse dataset: {e}"))
            continue
        if not items:
            out.append(_f(rel, 1, "AIOPS-DATASET-EMPTY", "dataset has no items"))
            continue
        ids = []
        for i, it in enumerate(items, 1):
            if not isinstance(it, dict):
                out.append(_f(rel, i, "AIOPS-ITEM-SHAPE", "item is not a mapping")); continue
            ids.append(it.get("id"))
            if not it.get("id") or not ("input" in it or "vars" in it or "prompt" in it):
                out.append(_f(rel, i, "AIOPS-ITEM-FIELDS", "item lacks id or input"))
            if not any(k in it for k in ("expected", "assert", "asserts", "assertions", "rubric", "expected_output")):
                out.append(_f(rel, i, "AIOPS-ITEM-NO-ASSERTION", f"item {it.get('id')!r} has no expected value, assertion or rubric"))
        if len(set(ids)) != len(ids):
            out.append(_f(rel, 1, "AIOPS-DUPLICATE-IDS", "duplicate item ids"))
    runs = [p for p in files if (evals_dir / "runs") in p.parents and p.suffix in (".json", ".jsonl")]
    for p in runs:
        rel = str(p.relative_to(root))
        try:
            recs = _load_items(p) if p.suffix == ".jsonl" else [json.loads(p.read_text(encoding="utf-8"))]
        except Exception as e:  # noqa: BLE001
            out.append(_f(rel, 1, "AIOPS-RUN-UNREADABLE", f"cannot parse run record: {e}")); continue
        for i, r in enumerate(recs, 1):
            if not isinstance(r, dict):
                continue
            flat = json.dumps(r).lower()
            missing = [k for k in RUN_FIELDS if k not in flat]
            if missing:
                out.append(_f(rel, i, "AIOPS-RUN-FIELDS", f"run record lacks {', '.join(missing)}"))
    text_files = [p for p in files if p.suffix in (".py", ".yaml", ".yml", ".json", ".jsonl", ".md", ".txt", ".toml", ".env.example")]
    budget_seen = False
    for p in text_files:
        rel = str(p.relative_to(root))
        src = p.read_text(encoding="utf-8", errors="replace")
        if BUDGET.search(src):
            budget_seen = True
        for i, line in enumerate(src.splitlines(), 1):
            if SECRET.search(line) and "example" not in line.lower() and "redacted" not in line.lower():
                out.append(_f(rel, i, "AIOPS-SECRET", "secret-looking string in a prompt, dataset, config or trace"))
    src_calls = []
    for p in [p for p in files if p.suffix == ".py" and "tests" not in p.parts]:
        src = p.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(src.splitlines(), 1):
            if MODEL_CALL.search(line):
                src_calls.append((str(p.relative_to(root)), i))
    if src_calls and not budget_seen:
        out.append(_f(src_calls[0][0], src_calls[0][1], "AIOPS-NO-BUDGET", "model calls exist but no budget / cost cap is declared anywhere"))
    return out


def main(argv: list[str]) -> int:
    findings = scan((Path(argv[1]) if len(argv) > 1 else Path(".")).resolve())
    for f in findings:
        print(f"{'MATERIAL' if f['material'] else 'MINOR'} {f['file']}:{f['line']} {f['rule']}: {f['message']}")
    print(f"aiops checks: {sum(f['material'] for f in findings)} material, {sum(not f['material'] for f in findings)} minor")
    return 1 if any(f["material"] for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
