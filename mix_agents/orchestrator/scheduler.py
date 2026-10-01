"""Scheduler: resumes queued and limit-blocked work without guessing or spinning.

Rules (docs/ARCHITECTURE.md §4):
- a task in `waiting_runtime` is retried only once its runtime's service-supplied
  reset timestamp has passed (or the runtime was marked available again)
- a runtime with an unknown reset is never polled; the owner is told once
- between looks the scheduler sleeps until the earliest known reset, clamped
  to [poll_floor_s, poll_ceiling_s]
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from google.adk.runners import Runner
from google.genai import types

from mix_agents.state import Task

# dispatch(task) -> result status string; injectable for tests
Dispatch = Callable[[Task], Awaitable[str]]


@dataclass
class SchedulerPolicy:
    poll_floor_s: float = 60.0
    poll_ceiling_s: float = 1800.0

    @classmethod
    def load(cls, path: Path) -> "SchedulerPolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("scheduler") or {}
        return cls(float(d.get("poll_floor_s", 60)), float(d.get("poll_ceiling_s", 1800)))


@dataclass
class Tick:
    ran: list[str] = field(default_factory=list)        # task ids dispatched
    skipped: list[str] = field(default_factory=list)    # task ids still blocked
    unknown_reset: list[str] = field(default_factory=list)  # runtimes blocked without a timestamp
    next_wake_s: float | None = None                    # seconds until next useful look (None = nothing pending)


class Scheduler:
    def __init__(self, fleet, dispatch: Dispatch, policy: SchedulerPolicy | None = None, now: Callable[[], float] = time.time,
                 probe: Callable[[str], Awaitable[None]] | None = None):
        self.fleet = fleet
        self.dispatch = dispatch
        self.policy = policy or SchedulerPolicy()
        self.now = now
        self._warned: set[str] = set()
        self._probe = probe          # async probe(runtime_name): refresh availability from the service
        self._probed: set[str] = set()

    def _runtime_for(self, task: Task) -> str | None:
        if task.blocked_on_runtime:
            return task.blocked_on_runtime
        rt = self.fleet.runtimes.get(task.required_role)
        return rt.name if rt else None

    async def tick(self) -> Tick:
        t = Tick()
        pending = self.fleet.store.list(status="waiting_runtime") + self.fleet.store.list(status="queued")
        wakes: list[float] = []
        for task in pending:
            name = self._runtime_for(task)
            if name is not None and not self.fleet.availability.available(name, now=self.now()):
                secs = self.fleet.availability.seconds_until_available(name, now=self.now())
                if secs is None and self._probe is not None and name not in self._probed:
                    # unknown reset: ask the service once per tick cycle instead of guessing or polling
                    self._probed.add(name)
                    await self._probe(name)
                    secs = self.fleet.availability.seconds_until_available(name, now=self.now())
                    if secs == 0.0:
                        self._probed.discard(name)
                        status = await self.dispatch(task); t.ran.append(task.id); continue
                if secs is None:
                    t.unknown_reset.append(name)
                    if name not in self._warned:
                        self._warned.add(name)
                else:
                    wakes.append(secs)
                t.skipped.append(task.id)
                continue
            if name is not None and self._probe is not None and self.fleet.store.runtime(name).reason:
                # the stored reset has passed: confirm with the service before spending a real task on it
                await self._probe(name)
                if not self.fleet.availability.available(name, now=self.now()):
                    secs = self.fleet.availability.seconds_until_available(name, now=self.now())
                    (wakes.append(secs) if secs is not None else t.unknown_reset.append(name)); t.skipped.append(task.id); continue
            status = await self.dispatch(task)
            t.ran.append(task.id)
            if status == "waiting_runtime":
                # the runtime was limited again mid-dispatch; pick up its new reset
                task = self.fleet.store.get(task.id) or task
                name = self._runtime_for(task)
                secs = self.fleet.availability.seconds_until_available(name, now=self.now()) if name else None
                if secs is not None:
                    wakes.append(secs)
        if wakes:
            t.next_wake_s = min(max(min(wakes), self.policy.poll_floor_s), self.policy.poll_ceiling_s)
        elif t.skipped and not t.unknown_reset:
            t.next_wake_s = self.policy.poll_floor_s
        return t

    async def run(self, *, max_ticks: int | None = None, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        ticks = 0
        while max_ticks is None or ticks < max_ticks:
            ticks += 1
            t = await self.tick()
            if t.next_wake_s is None:
                return
            await sleep(t.next_wake_s)


def runtime_probe(fleet) -> Callable[[str], Awaitable[None]]:
    """Build the scheduler's probe: finds the runtime by name and refreshes availability from the service."""

    async def _probe(name: str) -> None:
        rt = next((r for r in fleet.runtimes.values() if r.name == name), None)
        if rt is None:
            return
        import asyncio as _a
        loop = _a.get_running_loop()
        def sync_probe():
            return _a.run_coroutine_threadsafe(rt.probe_limits(), loop).result(timeout=180)
        await loop.run_in_executor(None, lambda: fleet.availability.refresh_from_service(name, sync_probe))

    return _probe


def runner_dispatch(runner: Runner, user_id: str = "scheduler") -> Dispatch:
    """Dispatch by re-submitting the task's stored spec to the Fleet Director with the same id."""

    async def _dispatch(task: Task) -> str:
        session = await runner.session_service.create_session(app_name=runner.app_name, user_id=user_id)
        spec = {**task.spec, "id": task.id, "required_role": task.required_role, "task_class": task.task_class}
        msg = types.Content(role="user", parts=[types.Part(text=json.dumps(spec))])
        async for _ in runner.run_async(user_id=user_id, session_id=session.id, new_message=msg):
            pass
        session = await runner.session_service.get_session(app_name=runner.app_name, user_id=user_id, session_id=session.id)
        return (session.state.get("task_result") or {}).get("status", "failed")

    return _dispatch
