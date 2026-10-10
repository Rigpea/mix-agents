#!/usr/bin/env python3
"""Fleet CLI.

  uv run python scripts/fleet.py status                      # budget, keys, runtimes, recent tasks
  uv run python scripts/fleet.py task '{"required_role": "coding_worker", "prompt": "..."}'
  uv run python scripts/fleet.py objective "Add X with tests" [--repo /path] [--temp]
  uv run python scripts/fleet.py schedule [--once]           # resume queued / waiting_runtime work
  uv run python scripts/fleet.py decisions [--last N] [--objective ID] [--stage plan|evaluate|sign_off|answer]   # every board evaluation, in full
  uv run python scripts/fleet.py disputes [--last N] [--objective ID]   # disagreements settled by experiment: hypotheses, procedure, results, conclusion
  uv run python scripts/fleet.py git status|log|prune        # Git Manager: fleet workspaces, operation audit, cleanup (GIT-015 preconditions)
  uv run python scripts/fleet.py report [--task-class X]     # measured success / cost / latency per model
  uv run python scripts/fleet.py eval --capability coding_worker [--models a,b] [--tasks id1,id2]
  uv run python scripts/fleet.py routing                     # current adaptive candidate order + the stats behind it
  uv run python scripts/fleet.py lessons [--capability X]    # what reviews/evals taught the workers
  uv run python scripts/fleet.py dashboard [--port 8765]     # command center (reads real telemetry)
  uv run python scripts/fleet.py reliability [--live N]      # offline fault scenarios (+ N live objectives with invariant checks)
  uv run python scripts/fleet.py chat [--repo PATH] [-p "one prompt"]   # the entry point: prompt, get a reply + per-LLM receipt
  uv run python scripts/fleet.py bench [--arms a,b] [--categories c,d] [--tasks id,..] [--suite NAME]   # 4-arm benchmark
  uv run python scripts/fleet.py learn                       # turn benchmark results into config/learned_policy.yaml
  uv run python scripts/fleet.py improve [--sample N]        # one evaluate->learn->verify cycle (run on a schedule)
  uv run python scripts/fleet.py report-build                # rebuild docs/report (data.json + standalone index.html)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import time
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run from a checkout without installing

from google.adk.runners import InMemoryRunner
from google.genai import types

from mix_agents import settings
from mix_agents.agents.manager import Policy
from mix_agents.orchestrator.agents import build_fleet_director
from mix_agents.orchestrator.app import build_fleet_context
from mix_agents.orchestrator.scheduler import Scheduler, SchedulerPolicy, runner_dispatch, runtime_probe


def _fleet_and_runner():
    fleet = build_fleet_context()
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    director = build_fleet_director(fleet, policy=policy)
    return fleet, InMemoryRunner(agent=director, app_name="mix_agents")


async def _submit(req: dict) -> dict:
    fleet, runner = _fleet_and_runner()
    s = await runner.session_service.create_session(app_name="mix_agents", user_id="cli")
    async for ev in runner.run_async(user_id="cli", session_id=s.id,
                                     new_message=types.Content(role="user", parts=[types.Part(text=json.dumps(req))])):
        for p in (ev.content.parts if ev.content else []):
            if p.text and ev.author in ("fleet_director", "manager"):
                print(f"[{ev.author}] {p.text[:160]}")
    s = await runner.session_service.get_session(app_name="mix_agents", user_id="cli", session_id=s.id)
    return s.state.get("objective_result") or s.state.get("task_result") or {}


def cmd_status(_: argparse.Namespace) -> int:
    fleet = build_fleet_context()
    g = fleet.router.guard.status()
    print(f"budget: spent ${g['spent_usd']:.4f} of ${g['hard_cap_usd']:.2f} "
          f"(per-task cap ${g['per_task_cap_usd']:.2f}, per-objective cap ${g['per_objective_cap_usd']:.2f})")
    from mix_agents.budgets.openrouter_keys import KeyCredit
    kc = KeyCredit(settings.secret)
    for env in ("OPENROUTER_KEY_CODING", "OPENROUTER_KEY_DEBUG", "OPENROUTER_KEY_VISUAL", "OPENROUTER_KEY_EVAL"):
        info = kc.info(env)
        if info:
            print(f"key {env:22s} limit ${info.get('limit')}  remaining ${info.get('limit_remaining')}  "
                  f"used this month ${info.get('usage_monthly')}")
    for rs in fleet.store.runtimes():
        print("runtime:", rs.human())
    for role, rt in fleet.runtimes.items():          # one ChatGPT login = one window; the first Codex seat that answers reports it
        if getattr(rt, "provider", "") != "codex":
            continue
        try:
            ws = rt.window_status()
        except Exception as e:  # noqa: BLE001
            print(f"codex ({role}): window unavailable: {e}"); continue
        if not ws:
            print(f"codex ({role}): no window data yet"); continue
        for w in ws.get("windows") or []:
            when = datetime.fromtimestamp(w["resets_at"]).strftime("%Y-%m-%d %H:%M") if w.get("resets_at") else "?"
            print(f"codex window ({ws.get('plan_type')}): {w['kind']} used {w['used_percent']}% (local cap {ws.get('cap_percent')}%), resets {when}")
        if ws.get("banked_resets"):
            print(f"codex banked resets available: {ws['banked_resets']} (never consumed automatically)")
        break
    tasks = fleet.store.list()[-10:]
    print(f"tasks ({len(fleet.store.list())} total, last {len(tasks)}):")
    for t in tasks:
        when = datetime.fromtimestamp(t.updated_at).strftime("%m-%d %H:%M")
        print(f"  {t.id}  {t.status:16s} {t.required_role:18s} {when}  {t.title[:50]}")
    return 0


def cmd_decisions(a: argparse.Namespace) -> int:
    """Every board evaluation, in full: what was evaluated, each seat's position, rounds, outcome, final (state/local/board_decisions.jsonl)."""
    from mix_agents.agents.decisions import DecisionLog, describe
    rows = DecisionLog().read(last=a.last, objective_id=a.objective, stage=a.stage)
    if not rows:
        print("no board decisions recorded yet (file: state/local/board_decisions.jsonl)"); return 0
    for d in rows:
        print(describe(d)); print()
    print(f"{len(rows)} decisions shown; file: {DecisionLog().path}")
    return 0


def cmd_disputes(a: argparse.Namespace) -> int:
    """Disagreements settled by experiment: hypotheses, judge's design review, runs, raw results, conclusion (state/local/disputes.jsonl)."""
    from mix_agents.agents.disputes import DisputeLog, describe
    rows = DisputeLog().read(last=a.last, objective_id=a.objective)
    if not rows:
        print("no disputes recorded yet (file: state/local/disputes.jsonl)"); return 0
    for d in rows:
        print(describe(d)); print()
    print(f"{len(rows)} disputes shown; file: {DisputeLog().path}")
    return 0


def cmd_asset(a: argparse.Namespace) -> int:
    from mix_agents.tools.assets import fetch_asset
    r = fetch_asset(a.url, Path(a.repo), a.path)
    print(f"fetched {r['path']} ({r['bytes']} bytes, sha256 {r['sha256'][:16]}...) from {a.url}; recorded in {r['record']}; commit it in the project")
    return 0


def cmd_git(a: argparse.Namespace) -> int:
    """Git Manager (phase 1): status of fleet workspaces, the operation audit, and cleanup with GIT-015 preconditions."""
    from mix_agents.git_ops import GitOps
    g = GitOps()
    if a.git_cmd == "status":
        adopted = g.workspaces.adopt_existing()
        if adopted:
            print(f"adopted {len(adopted)} pre-registry worktree(s) into the registry")
        st = {}
        try:
            from mix_agents.orchestrator.app import STATE_DB
            from mix_agents.state import TaskStore
            st = {o["id"]: o["status"] for o in TaskStore(STATE_DB).list_objectives(limit=200)}
        except Exception:  # noqa: BLE001
            pass
        rows = g.workspaces.candidates(st)
        if not rows:
            print("no fleet workspaces registered"); return 0
        print(f"{'worktree':62s} {'branch':24s} {'objective':14s} {'clean':5s} {'merged':6s} {'removable':9s} blocked_by")
        for w in rows:
            print(f"{w['worktree'][-62:]:62s} {w['branch'][:24]:24s} {w['objective_status'][:14]:14s} {'yes' if not w['dirty'] else 'NO':5s} "
                  f"{'yes' if w['merged'] else 'no':6s} {'yes' if w['removable'] else 'no':9s} {'; '.join(w['blocked_by'])}")
        return 0
    if a.git_cmd == "log":
        rows = g.audit.recent(a.last, objective_id=a.objective)
        if not rows:
            print("no git operations recorded"); return 0
        for r in rows:
            when = datetime.fromtimestamp(r["ts"]).strftime("%Y-%m-%d %H:%M:%S")
            print(f"{when}  {r['operation']:16s} {r['status']:9s} {r['tier']:6s} task={r.get('task_id') or '-':14s} obj={str(r.get('objective_id') or '-')[:16]:16s} "
                  f"{(r.get('after_sha') or '')[:10]:10s} {', '.join(r.get('commit_ids') or [])[:0]}{(r.get('error') or r.get('next_action') or '')[:90]}")
        print(f"{len(rows)} operations; db: {g.audit.path}")
        return 0
    if a.git_cmd == "prune":
        g.workspaces.adopt_existing()
        pruned = g.workspaces.prune_missing()
        for p_ in pruned:
            print(f"pruned registry entry (directory gone): {p_}")
        st = {}
        try:
            from mix_agents.orchestrator.app import STATE_DB
            from mix_agents.state import TaskStore
            st = {o["id"]: o["status"] for o in TaskStore(STATE_DB).list_objectives(limit=200)}
        except Exception:  # noqa: BLE001
            pass
        removed = kept = 0
        for w in g.workspaces.candidates(st):
            if w["removable"]:
                r = g.cleanup(Path(w["worktree"]), reason="merged into the default branch; clean tree")
                print(f"{'removed' if r.status == 'success' else 'kept   '} {w['worktree']} {r.error or ''}")
                removed += r.status == "success"
            else:
                kept += 1
                print(f"kept    {w['worktree']} ({'; '.join(w['blocked_by'])})")
        print(f"removed {removed}, kept {kept} (GIT-015: only clean, integrated worktrees are removed)")
        return 0
    return 1


def cmd_task(a: argparse.Namespace) -> int:
    r = asyncio.run(_submit(json.loads(a.json)))
    print(json.dumps({k: v for k, v in r.items() if k not in ("diff",)}, indent=1, default=str)[:3000])
    return 0 if r.get("status") == "succeeded" else 1


def cmd_objective(a: argparse.Namespace) -> int:
    # "@path" reads the objective from a file so the text never sits in the process argument list
    # (a long objective in argv is visible to every process matcher; an operator's pkill -f once
    # killed a running step because the objective quoted the command being matched).
    text = a.objective
    if text.startswith("@"):
        text = Path(text[1:]).read_text().strip()
    req = {"objective": text}
    if a.repo:
        req["repo"] = a.repo
    elif a.temp:
        req["sandbox_temp"] = True
    if a.profile:
        req["profile"] = a.profile
    if a.resume:
        req["id"] = a.resume
    if getattr(a, "department", None):
        req["department"] = a.department
    r = asyncio.run(_submit(req))
    print("status:", r.get("status"), "| tasks:", {k: (v.get("status"), v.get("role"), v.get("attempts")) for k, v in (r.get("tasks") or {}).items()})
    if r.get("files_changed"):
        print("files changed:", r["files_changed"], "| branch:", r.get("branch"), "| sandbox:", r.get("sandbox"))
    if r.get("message"):
        print(r["message"])
    return 0 if r.get("status") == "succeeded" else 1


def cmd_schedule(a: argparse.Namespace) -> int:
    fleet, runner = _fleet_and_runner()
    sched = Scheduler(fleet, runner_dispatch(runner), SchedulerPolicy.load(settings.CONFIG_DIR / "policies.yaml"), probe=runtime_probe(fleet))

    async def go():
        if a.once:
            t = await sched.tick()
            print(f"ran={t.ran} skipped={t.skipped} unknown_reset={t.unknown_reset} next_wake_s={t.next_wake_s}")
            return
        while True:
            t = await sched.tick()
            print(f"{datetime.now():%H:%M:%S} ran={t.ran} skipped={t.skipped} unknown_reset={t.unknown_reset} next_wake_s={t.next_wake_s}")
            if t.next_wake_s is None:
                print("nothing pending (or blocked without a known reset); exiting"); return
            await asyncio.sleep(t.next_wake_s)

    asyncio.run(go())
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    fleet = build_fleet_context()
    ts = fleet.telemetry
    if not hasattr(ts, "summary"):
        print("telemetry store is not SQLite-backed"); return 1
    rows = ts.summary(task_class=a.task_class)
    print(f"{'capability':18s} {'model':34s} {'runs':>4s} {'ok%':>6s} {'cost$':>9s} {'avg$':>9s} {'lat s':>6s} {'tests+':>6s} {'tests-':>6s} {'score':>5s}")
    for r in rows:
        print(f"{(r['capability'] or '')[:18]:18s} {(r['model'] or '')[:34]:34s} {r['runs']:>4d} {100*r['success_rate']:>5.0f}% "
              f"{r['cost_usd']:>9.5f} {r['avg_cost_usd']:>9.6f} {(r['avg_latency_s'] or 0):>6.2f} {r['tests_passed'] or 0:>6d} "
              f"{r['tests_failed'] or 0:>6d} {('%.2f' % r['avg_manager_score']) if r['avg_manager_score'] is not None else '-':>5s}")
    print("\nby task class:")
    for r in ts.by_task_class():
        print(f"  {r['task_class'] or '-':16s} {r['capability'] or '-':18s} {(r['model'] or '-')[:30]:30s} runs={r['runs']} ok={100*r['success_rate']:.0f}% cost=${r['cost_usd']:.5f}")
    print("\nby objective:")
    for r in ts.by_objective()[:10]:
        print(f"  {r['objective_id']:16s} runs={r['runs']} ok={r['succeeded']} api_cost=${r['cost_usd']:.5f} subscription_calls={r['subscription_calls']}")
    return 0


def cmd_eval(a: argparse.Namespace) -> int:
    import yaml
    from mix_agents.eval import load_tasks, run_suite
    fleet = build_fleet_context()
    pol = (yaml.safe_load((settings.CONFIG_DIR / "policies.yaml").read_text()) or {}).get("eval") or {}
    tasks = load_tasks(settings.CONFIG_DIR / "eval_tasks", a.capability)
    if a.tasks:
        want = set(a.tasks.split(",")); tasks = [t for t in tasks if t.id in want]
    models = a.models.split(",") if a.models else [c.model for c in fleet.router.cmap.capabilities[a.capability]]
    print(f"eval: {len(tasks)} tasks x {len(models)} models via {pol.get('key_env', 'OPENROUTER_KEY_EVAL')}")
    results = run_suite(fleet.router, tasks, models, fleet.telemetry, key_env=pol.get("key_env", "OPENROUTER_KEY_EVAL"),
                        pass_threshold=float(pol.get("pass_threshold", 1.0)), results_path=settings.STATE_DIR / "eval_results.jsonl")
    print("\nper model:")
    for m in models:
        rs = [r for r in results if r.model == m]
        if rs:
            print(f"  {m:34s} pass={sum(r.status == 'succeeded' for r in rs)}/{len(rs)} avg_score={sum(r.score for r in rs)/len(rs):.2f} "
                  f"cost=${sum(r.cost_usd or 0 for r in rs):.5f}")
    return 0


def cmd_routing(a: argparse.Namespace) -> int:
    fleet = build_fleet_context()
    r = fleet.router
    if r.ranker is None:
        print("adaptive routing disabled"); return 0
    classes = [a.task_class] if a.task_class else [None, "feature_coding", "bug_diagnosis", "test_writing", "visual_qa"]
    for cap, static in r.cmap.capabilities.items():
        eligible = [c for c in static if fleet.router._has_key(c.key_env)]
        for tc in classes:
            ranked = r.ranker.explain(cap, tc, eligible)
            if not any(x.n for x in ranked) and tc is not None:
                continue
            print(f"\n{cap} / {tc or '(any task class)'}  basis={ranked[0].basis}")
            for i, x in enumerate(ranked):
                flag = "QUALIFIED" if x.qualified else ("explore" if x.explored else "")
                cost = f"${x.avg_cost_usd:.6f}" if x.avg_cost_usd is not None else "-"
                print(f"  {i+1}. {x.candidate.model:34s} n={x.n:<3d} ok={x.successes:<3d} p={x.p_success:.2f} avg_cost={cost:12s} {flag}")
    health = getattr(r, "provider_health", None)
    if health is not None and hasattr(health, "explain"):
        print("\nprovider health (per host, last 7 days; IGNORED = excluded from routing as measured-slow)")
        for model in dict.fromkeys(c.model for static in r.cmap.capabilities.values() for c in static):
            if True:
                rows = health.explain(model)
                if rows:
                    print(f"  {model}")
                    for h in rows:
                        print(f"    {h['provider']:16s} n={h['n']:<4d} avg={h['avg_latency_s']:6.1f}s max={h['max_latency_s']:6.0f}s "
                              f"avg_cost=${h['avg_cost_usd']:.6f} {'IGNORED' if h['ignored'] else ''}")
    return 0


def cmd_lessons(a: argparse.Namespace) -> int:
    fleet = build_fleet_context()
    ts = fleet.telemetry
    caps = [a.capability] if a.capability else list(fleet.router.cmap.capabilities) + ["senior_engineer"]
    any_rows = False
    for cap in caps:
        rows = ts._rows("SELECT task_class, text, count, origin FROM lessons WHERE capability=? ORDER BY count DESC LIMIT 10", (cap,))
        if rows:
            any_rows = True
            print(f"\n{cap}:")
            for r in rows:
                print(f"  ({r['count']}x, {r['task_class'] or 'any'}, {r['origin']}) {r['text'][:140]}")
    if not any_rows:
        print("no lessons recorded yet")
    return 0


def cmd_dashboard(a: argparse.Namespace) -> int:
    import uvicorn
    from mix_agents.dashboard.server import create_app
    print(f"command center: http://127.0.0.1:{a.port}")
    uvicorn.run(create_app(), host="127.0.0.1", port=a.port, log_level="warning")
    return 0


def cmd_reliability(a: argparse.Namespace) -> int:
    import tempfile
    from mix_agents.reliability import check_invariants, run_all
    base = Path(tempfile.mkdtemp(prefix="mix-reliability-"))
    results = run_all(base)
    failed = [r for r in results if not r.passed]
    print(f"\noffline scenarios: {len(results) - len(failed)}/{len(results)} passed")
    if a.live:
        fleet, runner = _fleet_and_runner()
        before = fleet.router.guard.status()["spent_usd"]
        import time as _t
        soak_start = _t.time() - 1
        statuses = []
        for i in range(a.live):
            r = asyncio.run(_submit({"objective": f"In the workspace create mod{i}.py with a function f{i}(x: int) -> int returning x*{i + 2}, "
                                                  f"and test_mod{i}.py with two pytest cases; run 'python -m pytest -q -p no:cacheprovider' and make them pass.",
                                     "sandbox_temp": True}))
            statuses.append(r.get("status"))
            print(f"live objective {i + 1}/{a.live}: {r.get('status')} tasks={ {k: v.get('status') for k, v in (r.get('tasks') or {}).items()} }")
        v = check_invariants(fleet, since=soak_start)
        after = fleet.router.guard.status()["spent_usd"]
        print(f"live soak: {statuses.count('succeeded')}/{a.live} succeeded, spend ${after - before:.5f}, invariant violations: {[(x.name, x.detail) for x in v] or 'none'}")
        if v or statuses.count("succeeded") != a.live:
            return 1
    return 1 if failed else 0


def cmd_chat(a: argparse.Namespace) -> int:
    from mix_agents.entry import ChatSession
    fleet = build_fleet_context()
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    session = ChatSession(fleet, policy, repo=a.repo)
    g = fleet.router.guard.status()
    print(f"mix-agents chat · repo={a.repo or '(none: builds use a temp sandbox)'} · project spend ${g['spent_usd']:.4f}/${g['hard_cap_usd']:.2f}")
    print("type a question or a request; 'status' for budget/runtimes; 'quit' to exit\n")

    def one(prompt: str) -> None:
        if prompt.strip().lower() == "status":
            cmd_status(a); return
        reply, rc = session.handle(prompt)
        print(f"\n{reply}\n\n{rc.render()}\n")

    if a.prompt:
        one(a.prompt); return 0
    while True:
        try:
            prompt = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print(); return 0
        if not prompt:
            continue
        if prompt.lower() in ("quit", "exit"):
            return 0
        one(prompt)


def cmd_bench(a: argparse.Namespace) -> int:
    from mix_agents.bench import ARMS, load_bench_tasks, run_bench
    fleet = build_fleet_context()
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    cats = set(a.categories.split(",")) if a.categories else None
    ids = set(a.tasks.split(",")) if a.tasks else None
    tasks = load_bench_tasks(settings.CONFIG_DIR / "bench_tasks", cats, ids)
    arms = tuple(a.arms.split(",")) if a.arms else ARMS
    if getattr(a, "worker_model", None):
        from mix_agents.bench import harness as _h
        _h.WORKER_MODEL_OVERRIDE.update(model=a.worker_model, key_env=a.worker_key or "OPENROUTER_KEY_EVAL")
        print(f"worker arm forced to {a.worker_model} ({a.worker_key or 'OPENROUTER_KEY_EVAL'})")
    print(f"bench: {len(tasks)} tasks x arms {arms} -> {settings.STATE_DIR / 'bench_results.jsonl'}")
    results = run_bench(fleet, policy, tasks, arms, results_path=settings.STATE_DIR / "bench_results.jsonl", suite=a.suite)
    print(f"\n{len(results)} runs recorded")
    return 0


def cmd_learn(a: argparse.Namespace) -> int:
    from mix_agents.bench import learn_policy
    from mix_agents.bench.learn import summarize
    pol = learn_policy(settings.STATE_DIR / "bench_results.jsonl")
    s = summarize(settings.STATE_DIR / "bench_results.jsonl")
    print(f"{'category|arm':30s} {'runs':>4s} {'pass':>6s} {'score':>6s} {'api$':>8s} {'sub~$':>7s} {'ftok':>7s} {'ctok':>7s} {'s':>5s}")
    for k, v in s["by_category"].items():
        print(f"{k:30s} {v['runs']:>4d} {100*(v['pass_rate'] or 0):>5.0f}% {v['avg_score'] or 0:>6.2f} {v['avg_api_usd'] or 0:>8.4f} {v['avg_nominal_usd'] or 0:>7.3f} {v['avg_frontier_tokens'] or 0:>7d} {v['avg_cheap_tokens'] or 0:>7d} {v['avg_latency_s'] or 0:>5.0f}")
    print("learned policy ->", settings.CONFIG_DIR / "learned_policy.yaml", "classes:", list(pol["task_classes"]))
    return 0


def cmd_improve(a: argparse.Namespace) -> int:
    """One continuous-improvement cycle: sample tasks across categories through the pipeline and the cheap-worker arm
    (frontier arms only if --frontier), learn policy from ALL results, run the offline reliability suite, rebuild the report."""
    import random
    from mix_agents.bench import ARMS, learn_policy, load_bench_tasks, run_bench
    from mix_agents.bench.learn import summarize
    from mix_agents.reliability import run_all
    fleet = build_fleet_context()
    policy = Policy.load(settings.CONFIG_DIR / "policies.yaml")
    cats = set(a.categories.split(",")) if a.categories else None
    tasks = load_bench_tasks(settings.CONFIG_DIR / "bench_tasks", cats)
    by_cat = {}
    for t in tasks:
        if cats is None and t.category in ("long", "uidesign"):
            continue   # long (~10 min, ~$0.5 nominal) and uidesign (~5 min, Chrome + auditor) tasks run on demand via --categories
        by_cat.setdefault(t.category, []).append(t)
    rng = random.Random()
    # prefer the least-measured tasks in each category (ties random) so cycles widen coverage instead of re-rolling favourites
    results_path = settings.STATE_DIR / "bench_results.jsonl"
    counts: dict[str, int] = {}
    if results_path.exists():
        import json as _json
        for line in results_path.read_text().splitlines():
            try:
                d = _json.loads(line)
            except _json.JSONDecodeError:
                continue
            if d.get("arm") == "fleet":
                counts[d["task_id"]] = counts.get(d["task_id"], 0) + 1
    sample = []
    for cat, ts in by_cat.items():
        ordered = sorted(ts, key=lambda t: (counts.get(t.id, 0), rng.random()))
        sample += ordered[:min(a.sample, len(ts))]
    arms = ("fleet", "worker_direct") + (("fable_direct", "opus_direct") if a.frontier else ())
    suite = f"improve-{__import__('time').strftime('%Y%m%d-%H%M')}"
    before = summarize(results_path)
    print(f"improve cycle {suite}: {len(sample)} tasks x {arms}")
    run_bench(fleet, policy, sample, arms, results_path=results_path, suite=suite)
    pol = learn_policy(results_path)
    after = summarize(results_path)
    for k in sorted(set(before["by_category"]) | set(after["by_category"])):
        b, c = before["by_category"].get(k), after["by_category"].get(k)
        if c and (not b or b["pass_rate"] != c["pass_rate"]):
            print(f"  {k:28s} pass {100*(b['pass_rate'] if b else 0):.0f}% -> {100*(c['pass_rate'] or 0):.0f}%  (runs {c['runs']})")
    import tempfile
    rel = run_all(Path(tempfile.mkdtemp(prefix="mix-improve-")), log=lambda *_: None)
    print(f"reliability: {sum(r.passed for r in rel)}/{len(rel)} scenarios pass; learned classes: {list(pol['task_classes'])}")
    subprocess.run([sys.executable, str(settings.ROOT / "scripts" / "build_report.py")], check=False)
    return 0


def _dashboard_with_design(port: int) -> int:
    """Return a port where a dashboard that knows the design routes is listening, starting one in a thread if needed."""
    import socket, threading, urllib.request
    def ping(p: int) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/design/ping", timeout=2) as r:
                return r.status == 200
        except Exception:  # noqa: BLE001
            return False
    def busy(p: int) -> bool:
        with socket.socket() as sck:
            return sck.connect_ex(("127.0.0.1", p)) == 0
    for p in range(port, port + 10):
        if ping(p):
            return p
        if busy(p):
            continue      # an older dashboard without the design routes, or something else: leave it alone
        import uvicorn
        from mix_agents.dashboard.server import create_app
        server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=p, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        for _ in range(50):
            if ping(p):
                return p
            time.sleep(0.1)
    raise SystemExit("could not start the dashboard")


def cmd_design(a: argparse.Namespace) -> int:
    """Design interview: opens the decision tree in the browser, waits for approval, prints the files and a receipt."""
    import webbrowser
    from mix_agents.departments.design.interview import InterviewSession
    fleet = build_fleet_context()
    since = fleet.telemetry._rows("SELECT COALESCE(MAX(id),0) AS m FROM executions")[0]["m"]
    if a.resume:
        s = InterviewSession.load(a.resume, fleet=fleet)
    else:
        s = InterviewSession.create(a.repo, fleet=fleet, product=a.product)
    port = _dashboard_with_design(a.port)
    url = f"http://127.0.0.1:{port}/design/{s.brief.id}"
    print(f"design interview {s.brief.id} · repo={s.brief.repo or '(none: files go to the session folder)'}\n{url}")
    if not a.no_open:
        webbrowser.open(url)
    print("waiting for approval in the browser (Ctrl-C to stop; resume later with --resume " + s.brief.id + ")")
    try:
        while True:
            time.sleep(2)
            s = InterviewSession.load(s.brief.id, fleet=fleet)
            if s.brief.status == "approved":
                break
    except KeyboardInterrupt:
        print("\nstopped; nothing written"); return 1
    o = s.brief.outputs
    print(f"\nDESIGN.md      {o.get('design_md')}\nbrief.json     {o.get('brief_json')}\npreview.html   {o.get('preview_html')}")
    lead = o.get("lead")
    if lead:
        print("lead refinement:", "accepted" if lead.get("accepted") else f"not applied ({'; '.join(lead.get('problems') or []) or 'front matter changed'})")
    if o.get("validation"):
        print("validation problems:", "; ".join(o["validation"]))
    rows = fleet.telemetry._rows("SELECT runtime_kind, agent_role, model, input_tokens, cached_tokens, output_tokens, cost_usd, nominal_cost_usd FROM executions WHERE id > ? ORDER BY id", (since,))
    if rows:
        print("\n--- receipt ---")
        api = 0.0; nominal = 0.0
        for r in rows:
            if r["runtime_kind"] == "board":
                print(f"{'board':12s} {r['agent_role']:18s} {str(r.get('task_class') or ''):32s} agreement={r.get('manager_verdict')}"); continue
            cost = f"${(r['cost_usd'] or 0):.5f}" if r["runtime_kind"] == "api" else f"sub (~${(r['nominal_cost_usd'] or 0):.4f})"
            print(f"{r['runtime_kind']:12s} {r['agent_role']:18s} {r['model'][:32]:32s} in={r['input_tokens'] or 0:>6} out={r['output_tokens'] or 0:>5} {cost}")
            api += (r["cost_usd"] or 0) if r["runtime_kind"] == "api" else 0; nominal += (r["nominal_cost_usd"] or 0) if r["runtime_kind"] != "api" else 0
        print(f"API cost: ${api:.5f}   subscription usage (nominal): ${nominal:.4f}")
    print("\nnext: fleet.py objective \"Build the home page from DESIGN.md\" --repo PATH --department design   (Phase C)")
    return 0


def cmd_report_build(a: argparse.Namespace) -> int:
    return subprocess.call([sys.executable, str(settings.ROOT / "scripts" / "build_report.py")])


def main() -> int:
    p = argparse.ArgumentParser(prog="fleet")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    t = sub.add_parser("task"); t.add_argument("json"); t.set_defaults(fn=cmd_task)
    o = sub.add_parser("objective"); o.add_argument("objective", help="the objective text, or @path to read it from a file"); o.add_argument("--repo"); o.add_argument("--temp", action="store_true")
    o.add_argument("--profile", choices=["small", "medium", "large"]); o.add_argument("--resume", help="objective id to resume")
    o.add_argument("--department", choices=__import__("mix_agents.departments", fromlist=["department_names"]).department_names(), help="which department pack runs this objective (default engineering)"); o.set_defaults(fn=cmd_objective)
    s = sub.add_parser("schedule"); s.add_argument("--once", action="store_true"); s.set_defaults(fn=cmd_schedule)
    rp = sub.add_parser("report"); rp.add_argument("--task-class"); rp.set_defaults(fn=cmd_report)
    ev = sub.add_parser("eval"); ev.add_argument("--capability", default="coding_worker"); ev.add_argument("--models"); ev.add_argument("--tasks"); ev.set_defaults(fn=cmd_eval)
    ro = sub.add_parser("routing"); ro.add_argument("--task-class"); ro.set_defaults(fn=cmd_routing)
    le = sub.add_parser("lessons"); le.add_argument("--capability"); le.set_defaults(fn=cmd_lessons)
    db = sub.add_parser("dashboard"); db.add_argument("--port", type=int, default=8765); db.set_defaults(fn=cmd_dashboard)
    rl = sub.add_parser("reliability"); rl.add_argument("--live", type=int, default=0); rl.set_defaults(fn=cmd_reliability)
    ch = sub.add_parser("chat"); ch.add_argument("--repo"); ch.add_argument("-p", "--prompt"); ch.set_defaults(fn=cmd_chat)
    be = sub.add_parser("bench"); be.add_argument("--arms"); be.add_argument("--categories"); be.add_argument("--tasks"); be.add_argument("--suite")
    be.add_argument("--worker-model", help="force the worker_direct arm to this OpenRouter model (rows are labelled worker_direct:<model>)")
    be.add_argument("--worker-key", help="env var of the key to bill (default OPENROUTER_KEY_EVAL)"); be.set_defaults(fn=cmd_bench)
    ln = sub.add_parser("learn"); ln.set_defaults(fn=cmd_learn)
    dc = sub.add_parser("decisions"); dc.add_argument("--last", type=int, default=20); dc.add_argument("--objective"); dc.add_argument("--stage")
    dc.set_defaults(fn=cmd_decisions)
    dp = sub.add_parser("disputes"); dp.add_argument("--last", type=int, default=10); dp.add_argument("--objective"); dp.set_defaults(fn=cmd_disputes)
    at = sub.add_parser("asset", help="operator-approved asset fetch into a project (allowlisted hosts, sha256 recorded in docs/assets/ASSETS.md)")
    at.add_argument("url"); at.add_argument("path", help="destination, relative to the repository"); at.add_argument("--repo", required=True); at.set_defaults(fn=cmd_asset)
    gt = sub.add_parser("git"); gt.add_argument("git_cmd", choices=["status", "log", "prune"]); gt.add_argument("--last", type=int, default=30)
    gt.add_argument("--objective"); gt.set_defaults(fn=cmd_git)
    im = sub.add_parser("improve"); im.add_argument("--sample", type=int, default=1); im.add_argument("--frontier", action="store_true")
    im.add_argument("--categories", help="comma-separated; default = every category except long"); im.set_defaults(fn=cmd_improve)
    rb = sub.add_parser("report-build"); rb.set_defaults(fn=cmd_report_build)
    dz = sub.add_parser("design", help="design interview in the browser -> DESIGN.md + design/brief.json")
    dz.add_argument("--repo"); dz.add_argument("--product"); dz.add_argument("--port", type=int, default=8765)
    dz.add_argument("--resume", help="design session id"); dz.add_argument("--no-open", action="store_true"); dz.set_defaults(fn=cmd_design)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
