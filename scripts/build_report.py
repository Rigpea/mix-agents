#!/usr/bin/env python3
"""Build the report data (JSON) consumed by the report page, and a standalone HTML snapshot.

  uv run python scripts/build_report.py            # writes docs/report/data.json and docs/report/index.html
Everything numeric comes from state/local/bench_results.jsonl, the telemetry store, the ledger and git history.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mix_agents import settings  # noqa: E402
from mix_agents.bench.learn import learned_policy, summarize  # noqa: E402
from mix_agents.telemetry import TelemetryStore  # noqa: E402

OUT = settings.ROOT / "docs" / "report"
TEMPLATE = settings.ROOT / "mix_agents" / "dashboard" / "static" / "report.html"


def report_data() -> dict:
    results_path = settings.STATE_DIR / "bench_results.jsonl"
    s = summarize(results_path, exclude_noted=False)          # tables show everything (caveats attached per run)
    s_learn = summarize(results_path)                          # what the learner actually used (superseded runs excluded)
    s["learning_runs"], s["excluded_runs"] = s_learn["runs"], s_learn["excluded_runs"]
    by_suite = {}
    for suite in s["suites"]:
        by_suite[suite] = summarize(results_path, suite=suite, exclude_noted=False)["by_category"]
    rows = []
    if results_path.exists():
        for line in results_path.read_text().splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            rows.append({k: d.get(k) for k in ("suite", "task_id", "category", "arm", "score", "passed", "status", "latency_s",
                                               "api_cost_usd", "nominal_subscription_usd", "tokens_frontier", "tokens_cheap", "detail")})
    notes_path = settings.CONFIG_DIR / "bench_notes.yaml"
    notes = (yaml.safe_load(notes_path.read_text()) or {}).get("notes", []) if notes_path.exists() else []
    by_key = {(n.get("suite"), n["task_id"], n["arm"]): n["note"] for n in notes}
    for r in rows:
        r["note"] = by_key.get((r["suite"], r["task_id"], r["arm"]))
    ts = TelemetryStore(settings.TELEMETRY_DB)
    git_log = subprocess.run(["git", "log", "--pretty=%h|%ad|%s", "--date=short"], cwd=settings.ROOT, capture_output=True, text=True).stdout
    commits = [dict(zip(("hash", "date", "subject"), l.split("|", 2))) for l in git_log.splitlines() if "|" in l]
    tests = subprocess.run(["uv", "run", "pytest", "-q", "--co"], cwd=settings.ROOT, capture_output=True, text=True).stdout
    n_tests = sum(1 for l in tests.splitlines() if "::" in l) or sum(int(m.group(1)) for m in re.finditer(r"^tests/\S+: (\d+)$", tests, re.M))
    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "bench": {"summary": s, "runs": rows, "by_suite": by_suite},
        "learned_policy": learned_policy(),
        "telemetry_summary": ts.summary(),
        "by_objective": ts.by_objective()[:12],
        "provider_health": _provider_health(ts),
        "findings": [{**f, "date": str(f.get("date", ""))} for f in
                     ((yaml.safe_load((settings.CONFIG_DIR / "bench_findings.yaml").read_text()) or {}).get("findings", [])
                      if (settings.CONFIG_DIR / "bench_findings.yaml").exists() else [])],
        "lessons": ts._rows("SELECT capability, task_class, text, count, origin FROM lessons ORDER BY count DESC LIMIT 12"),
        "commits": commits,
        "test_count": n_tests,
        "budget": {"keys_note": "OpenRouter keys: coding/debug/visual/eval with monthly caps; see fleet.py status"},
    }


def _provider_health(ts) -> list[dict]:
    from mix_agents.routing import CapabilityMap
    from mix_agents.routing.provider_health import ProviderHealth, ProviderHealthPolicy
    cmap = CapabilityMap.load(settings.CONFIG_DIR / "capabilities.yaml")
    health = ProviderHealth(ts, ProviderHealthPolicy.load(settings.CONFIG_DIR / "policies.yaml"))
    out = []
    for model in dict.fromkeys(c.model for static in cmap.capabilities.values() for c in static):
        for row in health.explain(model):
            out.append({"model": model, **row})
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    data = report_data()
    (OUT / "data.json").write_text(json.dumps(data, indent=1, default=str))
    html = TEMPLATE.read_text().replace("/*__EMBEDDED_DATA__*/", "window.__REPORT__ = " + json.dumps(data, default=str) + ";")
    (OUT / "index.html").write_text(html)
    print(f"wrote {OUT / 'index.html'} ({len(html) // 1024} KB) and data.json; bench runs: {data['bench']['summary']['runs']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
