"""Adaptive candidate ranking from measured telemetry (Phase 11).

Objective (docs/ARCHITECTURE.md §1): use the cheapest available worker that
has a sufficiently high *demonstrated* probability of completing the task.

rank(capability, task_class, static):
  1. stats per model for this capability+task_class (fall back to the
     capability overall when the task class has too little data)
  2. smoothed success p = (successes + 1) / (n + 2)   (Laplace)
  3. qualified = candidates with n >= min_samples and p >= threshold,
     ordered by measured avg cost per run (then static order)
  4. unqualified candidates follow in static order (they remain fallbacks)
  5. exploration: with probability explore_rate, an under-sampled candidate
     is moved to the front so new/cheap models get evaluated in real work.
     Budget caps still bound every call.
Nothing here invents numbers: with no data the static order is returned.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .router import Candidate


@dataclass
class AdaptivePolicy:
    enabled: bool = True
    min_samples: int = 5
    threshold: float = 0.8
    explore_rate: float = 0.1
    min_class_samples: int = 3   # below this, use capability-level stats instead of task-class stats
    explore_rate_when_qualified: float = 0.03   # a qualified leader exists: explore rarely (measured: exploration cost wrong answers)

    @classmethod
    def load(cls, path: Path) -> "AdaptivePolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("adaptive_routing") or {}
        return cls(bool(d.get("enabled", True)), int(d.get("min_samples", 5)), float(d.get("threshold", 0.8)),
                   float(d.get("explore_rate", 0.1)), int(d.get("min_class_samples", 3)),
                   float(d.get("explore_rate_when_qualified", 0.03)))


@dataclass
class RankedCandidate:
    candidate: Candidate
    n: int = 0
    successes: int = 0
    p_success: float = 0.5
    avg_cost_usd: float | None = None
    qualified: bool = False
    explored: bool = False
    basis: str = "static"   # static | task_class | capability

    def as_dict(self) -> dict[str, Any]:
        return {"model": self.candidate.model, "n": self.n, "successes": self.successes, "p_success": round(self.p_success, 3),
                "avg_cost_usd": self.avg_cost_usd, "qualified": self.qualified, "explored": self.explored, "basis": self.basis}


class AdaptiveRanker:
    def __init__(self, store, policy: AdaptivePolicy | None = None, rng: random.Random | None = None):
        self.store = store
        self.policy = policy or AdaptivePolicy()
        self.rng = rng or random.Random()

    def explain(self, capability: str, task_class: str | None, static: list[Candidate]) -> list[RankedCandidate]:
        pol = self.policy
        stats = self.store.model_stats(capability, task_class) if task_class else {}
        basis = "task_class"
        if sum(int(v["n"]) for v in stats.values()) < pol.min_class_samples:
            stats = self.store.model_stats(capability, None)
            basis = "capability" if stats else "static"
        # A candidate with no history under THIS capability may still have measured outcomes on this task class under
        # another capability label (e.g. the same model answering design questions as debug_worker in a benchmark arm).
        # Use that as its evidence rather than treating it as unknown; basis is reported as 'model_class'.
        class_stats = self.store.model_stats(None, task_class) if task_class else {}
        ranked: list[RankedCandidate] = []
        for c in static:
            st = stats.get(c.model)
            st_basis = basis
            cs = class_stats.get(c.model)
            if cs and int(cs["n"]) >= pol.min_class_samples and (st is None or int(st["n"]) < pol.min_class_samples) \
                    and int(cs["n"]) > int(st["n"] if st else 0):
                st, st_basis = cs, "model_class"   # capability-level evidence too thin; the class-level evidence is broader
            n = int(st["n"]) if st else 0
            succ = int(st["successes"]) if st else 0
            p = (succ + 1) / (n + 2)
            rc = RankedCandidate(c, n=n, successes=succ, p_success=p, avg_cost_usd=(float(st["avg_cost_usd"]) if st and st["avg_cost_usd"] is not None else None),
                                 qualified=(n >= pol.min_samples and p >= pol.threshold), basis=st_basis if st else "static")
            ranked.append(rc)
        if not pol.enabled or not stats:
            return ranked
        qualified = [r for r in ranked if r.qualified]
        rest = [r for r in ranked if not r.qualified]
        qualified.sort(key=lambda r: (r.avg_cost_usd if r.avg_cost_usd is not None else float("inf"), static.index(r.candidate)))
        # unqualified: measured failures sink below unmeasured/promising ones; ties keep static order
        rest.sort(key=lambda r: (-r.p_success, static.index(r.candidate)))
        ordered = qualified + rest
        under = [r for r in ordered if r.n < pol.min_samples]
        rate = pol.explore_rate_when_qualified if qualified else pol.explore_rate
        if under and self.rng.random() < rate:
            pick = self.rng.choice(under)
            pick.explored = True
            ordered.remove(pick)
            ordered.insert(0, pick)
        return ordered

    def rank(self, capability: str, task_class: str | None, static: list[Candidate]) -> list[Candidate]:
        return [r.candidate for r in self.explain(capability, task_class, static)]
