#!/usr/bin/env python3
"""Fleet CLI.

  uv run python scripts/fleet.py status                      # budget, keys, runtimes, recent tasks
  uv run python scripts/fleet.py task '{"required_role": "coding_worker", "prompt": "..."}'
  uv run python scripts/fleet.py objective "Add X with tests" [--repo /path] [--temp]
  uv run python scripts/fleet.py schedule [--once]           # resume queued / waiting_runtime work
"""
from __future__ import annotations

import argparse
import asyncio
import json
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
from mix_agents.orchestrator.scheduler import Scheduler, SchedulerPolicy, runner_dispatch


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
    print(f"budget: spent ${g['spent_usd']:.4f} of ${g['hard_cap_usd']:.2f} (per-task cap ${g['per_task_cap_usd']:.2f})")
    for rs in fleet.store.runtimes():
        print("runtime:", rs.human())
    tasks = fleet.store.list()[-10:]
    print(f"tasks ({len(fleet.store.list())} total, last {len(tasks)}):")
    for t in tasks:
        when = datetime.fromtimestamp(t.updated_at).strftime("%m-%d %H:%M")
        print(f"  {t.id}  {t.status:16s} {t.required_role:18s} {when}  {t.title[:50]}")
    return 0


def cmd_task(a: argparse.Namespace) -> int:
    r = asyncio.run(_submit(json.loads(a.json)))
    print(json.dumps({k: v for k, v in r.items() if k not in ("diff",)}, indent=1, default=str)[:3000])
    return 0 if r.get("status") == "succeeded" else 1


def cmd_objective(a: argparse.Namespace) -> int:
    req = {"objective": a.objective}
    if a.repo:
        req["repo"] = a.repo
    elif a.temp:
        req["sandbox_temp"] = True
    r = asyncio.run(_submit(req))
    print("status:", r.get("status"), "| tasks:", {k: (v.get("status"), v.get("role"), v.get("attempts")) for k, v in (r.get("tasks") or {}).items()})
    if r.get("files_changed"):
        print("files changed:", r["files_changed"], "| branch:", r.get("branch"), "| sandbox:", r.get("sandbox"))
    if r.get("message"):
        print(r["message"])
    return 0 if r.get("status") == "succeeded" else 1


def cmd_schedule(a: argparse.Namespace) -> int:
    fleet, runner = _fleet_and_runner()
    sched = Scheduler(fleet, runner_dispatch(runner), SchedulerPolicy.load(settings.CONFIG_DIR / "policies.yaml"))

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


def main() -> int:
    p = argparse.ArgumentParser(prog="fleet")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    t = sub.add_parser("task"); t.add_argument("json"); t.set_defaults(fn=cmd_task)
    o = sub.add_parser("objective"); o.add_argument("objective"); o.add_argument("--repo"); o.add_argument("--temp", action="store_true"); o.set_defaults(fn=cmd_objective)
    s = sub.add_parser("schedule"); s.add_argument("--once", action="store_true"); s.set_defaults(fn=cmd_schedule)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
