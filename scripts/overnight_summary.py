#!/usr/bin/env python3
"""Markdown table of the latest fleet result per department benchmark task (suites depts*/redo*), for the overnight log.
  uv run python scripts/overnight_summary.py
"""
import json
from pathlib import Path

rows: dict[str, dict] = {}
history: dict[str, list[dict]] = {}
for ln in Path("state/local/bench_results.jsonl").read_text().splitlines():
    try:
        r = json.loads(ln)
    except json.JSONDecodeError:
        continue
    if str(r.get("suite", "")).startswith(("depts", "redo")) and r.get("arm") == "fleet":
        rows[r["task_id"]] = r
        history.setdefault(r["task_id"], []).append(r)
print("| Department | Task | Latest suite | Status | Score | Minutes | API $ | Runs | Detail |")
print("|---|---|---|---|---|---|---|---|---|")
for tid, r in sorted(rows.items(), key=lambda kv: (kv[1].get("category", ""), kv[0])):
    ok = "PASS" if (r.get("passed") and r.get("status") == "succeeded") else "FAIL"
    print(f"| {r.get('category')} | {tid} | {r.get('suite')} | {r.get('status')} ({ok}) | {r.get('score')} | {round((r.get('latency_s') or 0) / 60)} | "
          f"{(r.get('api_cost_usd') or 0):.3f} | {len(history[tid])} | {(r.get('detail') or '')[:70]} |")
passed = sum(1 for r in rows.values() if r.get("passed") and r.get("status") == "succeeded")
print(f"\n{passed}/{len(rows)} department tasks passing on their latest run.")
