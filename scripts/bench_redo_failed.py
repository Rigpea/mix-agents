#!/usr/bin/env python3
"""Print the categories whose latest department benchmark result is not a pass (suites depts*/redo*), for a final redo suite.
  uv run python scripts/bench_redo_failed.py          # e.g. "aiops,docs"
"""
import json
from pathlib import Path

latest: dict[str, dict] = {}
for ln in (Path("state/local/bench_results.jsonl")).read_text().splitlines():
    try:
        r = json.loads(ln)
    except json.JSONDecodeError:
        continue
    if str(r.get("suite", "")).startswith(("depts", "redo")) and r.get("arm") == "fleet":
        latest[r["task_id"]] = r
cats = sorted({r["category"] for r in latest.values() if not (r.get("passed") and r.get("status") == "succeeded")})
print(",".join(cats))
