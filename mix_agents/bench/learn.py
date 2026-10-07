"""Turn benchmark results into pipeline policy (the loop that makes benchmarks matter).

learn_policy(results_path) reads every recorded bench run and writes config/learned_policy.yaml:

  task_classes:
    <task_class>:
      fleet_pass_rate, worker_pass_rate, fable_pass_rate, opus_pass_rate   (measured)
      prefer_role: senior_engineer   # only when cheap workers fail where frontier succeeds by a clear margin
      answer_tier: cheap | frontier  # for Q&A classes: route answers to Opus when the cheap path measurably fails
      evidence: n runs

Rules are deliberately conservative and data-driven:
  - at least MIN_RUNS runs per (class, arm) before any override
  - override only when the pipeline/cheap arm trails the best frontier arm by >= MARGIN pass-rate points
  - an override is removed again when later data closes the gap
The Manager reads prefer_role when validating plans; the front desk / bench Q&A path reads answer_tier.
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path

import yaml

from mix_agents import settings

RUBRIC_CATEGORIES = {"design", "explanation"}
QA_CLASSES = {"design", "explanation", "maths_reasoning"}
FLIP_BACK_MARGIN = 0.10   # hysteresis: a class routed to the frontier returns to cheap only when the gap is <= MARGIN - this


def _fleet_tier(r: dict) -> str:
    t = r.get("tier") or ""
    if t:
        return t
    # older rows without the tag: a frontier-answered fleet run carries nominal subscription cost; the cheap path never does
    return "frontier" if (r.get("nominal_subscription_usd") or 0) > 0 else "cheap"
MIN_RUNS = 3
MARGIN = 0.25
POLICY_PATH = settings.CONFIG_DIR / "learned_policy.yaml"
_cache: dict = {"mtime": None, "data": {}}


def learned_policy(path: Path = POLICY_PATH) -> dict:
    try:
        m = path.stat().st_mtime
    except FileNotFoundError:
        return {}
    if _cache["mtime"] != m:
        _cache["mtime"], _cache["data"] = m, (yaml.safe_load(path.read_text()) or {})
    return _cache["data"]


NOTES_PATH = settings.CONFIG_DIR / "bench_notes.yaml"


def excluded_runs(notes_path: Path = NOTES_PATH) -> set[tuple]:
    """(suite, task_id, arm) of recorded runs whose caveat says exclude_from_learning: true. Such runs stay in the
    results file and the report (with their caveat); they are superseded by a re-run and must not drive policy."""
    if not notes_path.exists():
        return set()
    notes = (yaml.safe_load(notes_path.read_text()) or {}).get("notes", [])
    return {(n.get("suite"), n["task_id"], n["arm"]) for n in notes if n.get("exclude_from_learning")}


def summarize(results_path: Path, suite: str | None = None, *, exclude_noted: bool = True) -> dict:
    """Aggregate recorded runs: per (category, arm) and per (task_class, arm). Runs flagged exclude_from_learning in
    config/bench_notes.yaml are skipped when exclude_noted is True (the default, used for learning)."""
    rows = []
    skip = excluded_runs(NOTES_PATH) if exclude_noted else set()
    n_excluded = 0
    if results_path.exists():
        for line in results_path.read_text().splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if suite and d.get("suite") != suite:
                continue
            if (d.get("suite"), d.get("task_id"), d.get("arm")) in skip:
                n_excluded += 1
                continue
            rows.append(d)
    if exclude_noted:
        # Rubric scoring changed (coverage only -> coverage minus material errors). Within a category, compare only runs
        # scored the same way: once any run carries the newest scorer tag, older untagged rubric runs are set aside.
        newest = {}
        for r in rows:
            if r.get("scorer", "").startswith("coverage-errors"):
                newest[r["category"]] = max(newest.get(r["category"], ""), r["scorer"])
        kept = []
        for r in rows:
            cat = r["category"]
            if cat in newest and r.get("scorer", "") != newest[cat] and r.get("category") in RUBRIC_CATEGORIES:
                n_excluded += 1
                continue
            kept.append(r)
        rows = kept
    by_cat: dict[tuple, list] = defaultdict(list)
    by_class: dict[tuple, list] = defaultdict(list)
    task_class_of = {}
    for r in rows:
        by_cat[(r["category"], r["arm"])].append(r)
        tc = r.get("task_class") or _task_class_for(r["task_id"])
        task_class_of[r["task_id"]] = tc
        by_class[(tc, r["arm"])].append(r)
        if r["arm"] == "fleet" and tc in QA_CLASSES and _fleet_tier(r) == "cheap":
            # the cheap path's own record, independent of what the learned policy routed the fleet arm to; this is
            # what answer_tier decisions must be based on, otherwise frontier-routed passes flip the policy back
            by_class[(tc, "fleet_cheap")].append(r)

    def agg(rs):
        n = len(rs)
        return {"runs": n, "pass_rate": round(sum(1 for r in rs if r["passed"]) / n, 3) if n else None,
                "avg_score": round(sum(r["score"] for r in rs) / n, 3) if n else None,
                "avg_api_usd": round(sum(r["api_cost_usd"] for r in rs) / n, 5) if n else None,
                "avg_nominal_usd": round(sum(r["nominal_subscription_usd"] for r in rs) / n, 4) if n else None,
                "avg_frontier_tokens": round(sum(r["tokens_frontier"] for r in rs) / n) if n else None,
                "avg_cheap_tokens": round(sum(r["tokens_cheap"] for r in rs) / n) if n else None,
                "avg_latency_s": round(sum(r["latency_s"] for r in rs) / n, 1) if n else None,
                "statuses": dict(sorted(((s, sum(1 for r in rs if r["status"] == s)) for s in {r["status"] for r in rs})))}
    return {"runs": len(rows), "excluded_runs": n_excluded, "suites": sorted({r["suite"] for r in rows}),
            "by_category": {f"{c}|{a}": agg(rs) for (c, a), rs in sorted(by_cat.items())},
            "by_task_class": {f"{c}|{a}": agg(rs) for (c, a), rs in sorted(by_class.items())}}


def _task_class_for(task_id: str) -> str:
    f = settings.CONFIG_DIR / "bench_tasks" / f"{task_id}.yaml"
    if f.exists():
        return (yaml.safe_load(f.read_text()) or {}).get("task_class", "unspecified")
    return "unspecified"


def learn_policy(results_path: Path, out_path: Path = POLICY_PATH, log=print) -> dict:
    s = summarize(results_path)
    previous = (yaml.safe_load(out_path.read_text()) or {}) if out_path.exists() else {}
    classes: dict[str, dict] = {}
    keys = {k.split("|")[0] for k in s["by_task_class"]}
    for tc in sorted(keys):
        g = {arm: s["by_task_class"].get(f"{tc}|{arm}") for arm in ("fleet", "worker_direct", "fable_direct", "opus_direct", "gpt_direct", "gpt_astra_direct")}
        entry = {f"{arm}_pass_rate": (v or {}).get("pass_rate") for arm, v in g.items()}
        entry["evidence_runs"] = sum((v or {}).get("runs", 0) for v in g.values())
        frontier = [v["pass_rate"] for arm, v in g.items() if arm in ("fable_direct", "opus_direct", "gpt_direct", "gpt_astra_direct")
                    and v and v["runs"] >= MIN_RUNS and v["pass_rate"] is not None]
        best_frontier = max(frontier) if frontier else None
        fleet = g["fleet"]
        qa = tc in QA_CLASSES
        basis = s["by_task_class"].get(f"{tc}|fleet_cheap") if qa else fleet
        if basis and basis["runs"] >= MIN_RUNS and best_frontier is not None and basis["pass_rate"] is not None:
            gap = best_frontier - basis["pass_rate"]
            if qa:
                prev_tier = ((previous.get("task_classes") or {}).get(tc) or {}).get("answer_tier")
                if prev_tier == "frontier":
                    entry["answer_tier"] = "cheap" if gap <= MARGIN - FLIP_BACK_MARGIN else "frontier"
                else:
                    entry["answer_tier"] = "frontier" if gap >= MARGIN else "cheap"
                entry["cheap_path_runs"] = basis["runs"]
                entry["cheap_path_pass_rate"] = basis["pass_rate"]
            else:
                entry["prefer_role"] = "senior_engineer" if gap >= MARGIN else None
            entry["gap_vs_best_frontier"] = round(gap, 3)
        classes[tc] = {k: v for k, v in entry.items() if v is not None}
    policy = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "min_runs": MIN_RUNS, "margin": MARGIN,
              "source": str(results_path), "task_classes": classes}
    out_path.write_text(yaml.safe_dump(policy, sort_keys=False))
    _cache["mtime"] = None
    for tc, e in classes.items():
        if e.get("prefer_role") or e.get("answer_tier") == "frontier":
            log(f"learned: {tc} -> {e.get('prefer_role') or 'answer_tier=' + e['answer_tier']} (gap {e.get('gap_vs_best_frontier')})")
    return policy
