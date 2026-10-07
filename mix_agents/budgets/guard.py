"""Local hard budget guard. Independent of any provider control.

Rules (docs/ARCHITECTURE.md §3):
- pre-flight estimate = input_tokens * price_in + max_tokens * price_out
  (the worst case: the model may use its whole output budget)
- fail-closed: a model with no price entry cannot be dispatched
- refuse when estimate would push project spend over MIX_BUDGET_HARD_CAP_USD
  or task spend over MIX_BUDGET_PER_TASK_CAP_USD
- actual cost (from the gateway) is recorded after the call; the ledger is
  the source of truth for spend, so a crash between reserve and record
  leaves only the reservation, which expires with the process
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path


class BudgetExceeded(RuntimeError):
    def __init__(self, scope: str, estimate: float, spent: float, cap: float):
        super().__init__(f"{scope} budget: est ${estimate:.4f} + spent ${spent:.4f} > cap ${cap:.2f}")
        self.scope, self.estimate, self.spent, self.cap = scope, estimate, spent, cap


class UnknownPrice(RuntimeError):
    pass


@dataclass(frozen=True)
class Price:
    input_per_1m: float
    output_per_1m: float


class PriceTable:
    """USD per 1M tokens, keyed by model id. Loaded from config/prices_openrouter.json."""

    def __init__(self, prices: dict[str, Price]):
        self._p = prices

    @classmethod
    def from_json(cls, path: Path) -> "PriceTable":
        data = json.loads(path.read_text())
        models = data.get("models", data)
        out: dict[str, Price] = {}
        for mid, v in models.items():
            if isinstance(v, dict) and "input_per_1m" in v:
                out[mid] = Price(float(v["input_per_1m"]), float(v["output_per_1m"]))
        return cls(out)

    def get(self, model: str) -> Price:
        try:
            return self._p[model]
        except KeyError:
            raise UnknownPrice(f"no price entry for {model!r}; refresh config/prices_openrouter.json") from None

    def estimate(self, model: str, input_tokens: int, max_output_tokens: int) -> float:
        p = self.get(model)
        return (input_tokens * p.input_per_1m + max_output_tokens * p.output_per_1m) / 1e6


class BudgetGuard:
    def __init__(self, ledger_path: Path, hard_cap_usd: float, per_task_cap_usd: float, prices: PriceTable,
                 per_objective_cap_usd: float | None = None, window: str = "month"):
        self.ledger_path = ledger_path
        self.hard_cap = hard_cap_usd
        self.window = window                  # month | all: what spend the hard cap counts
        self.per_task_cap = per_task_cap_usd
        self.per_objective_cap = per_objective_cap_usd
        self.prices = prices
        self._lock = threading.Lock()
        self._reserved: dict[str, float] = {}  # reservation_id -> estimate
        self._reserved_by_task: dict[str, float] = {}
        self._reserved_by_objective: dict[str, float] = {}
        self._reservation_objective: dict[str, str] = {}
        self._objective_caps: dict[str, float] = {}      # per-objective override (budget profiles)
        self._task_caps: dict[str, float] = {}           # per-task override (department floors, e.g. design pages)

    def set_task_cap(self, task_id: str, cap_usd: float | None) -> None:
        """Raise (or clear) the per-task cap for one task id. Departments use it where a single task legitimately costs
        more than the global per-task cap; the objective and project caps still bound the total."""
        with self._lock:
            if cap_usd is None:
                self._task_caps.pop(task_id, None)
            else:
                self._task_caps[task_id] = float(cap_usd)

    def task_cap(self, task_id: str) -> float:
        return self._task_caps.get(task_id, self.per_task_cap)

    def set_objective_cap(self, objective_id: str, cap_usd: float | None) -> None:
        with self._lock:
            if cap_usd is None:
                self._objective_caps.pop(objective_id, None)
            else:
                self._objective_caps[objective_id] = float(cap_usd)

    def objective_cap(self, objective_id: str | None) -> float | None:
        if objective_id and objective_id in self._objective_caps:
            return self._objective_caps[objective_id]
        return self.per_objective_cap

    # ---- ledger -----------------------------------------------------------
    def _read_ledger(self) -> list[dict]:
        if not self.ledger_path.exists():
            return []
        rows = []
        for line in self.ledger_path.read_text().splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return rows

    def spent_total(self) -> float:
        """Spend counted against the hard cap. Owner's decision 2026-10-07: the hard cap is MONTHLY (calendar month, local
        time), like OpenRouter's per-key caps; rows without a timestamp count as current. `window="all"` restores all-time."""
        rows = self._read_ledger()
        if self.window == "month":
            lt = time.localtime()
            start = time.mktime((lt.tm_year, lt.tm_mon, 1, 0, 0, 0, 0, 0, -1))
            rows = [r for r in rows if r.get("ts") is None or float(r["ts"]) >= start]
        return sum(float(r.get("cost_usd") or r.get("est_cost_usd") or 0.0) for r in rows)

    def spent_for_task(self, task_id: str) -> float:
        return sum(float(r.get("cost_usd") or 0.0) for r in self._read_ledger() if r.get("task_id") == task_id)

    def spent_for_objective(self, objective_id: str) -> float:
        return sum(float(r.get("cost_usd") or 0.0) for r in self._read_ledger() if r.get("objective_id") == objective_id)

    # ---- pre-flight ---------------------------------------------------------
    def reserve(self, *, task_id: str, model: str, input_tokens: int, max_output_tokens: int,
                objective_id: str | None = None) -> str:
        """Check caps and hold the worst-case estimate. Returns a reservation id."""
        est = self.prices.estimate(model, input_tokens, max_output_tokens)
        with self._lock:
            project_spent = self.spent_total() + sum(self._reserved.values())
            if project_spent + est > self.hard_cap:
                raise BudgetExceeded("project", est, project_spent, self.hard_cap)
            task_spent = self.spent_for_task(task_id) + self._reserved_by_task.get(task_id, 0.0)
            tcap = self._task_caps.get(task_id, self.per_task_cap)
            if task_spent + est > tcap:
                raise BudgetExceeded(f"task {task_id}", est, task_spent, tcap)
            cap = self.objective_cap(objective_id)
            if objective_id and cap is not None:
                obj_spent = self.spent_for_objective(objective_id) + self._reserved_by_objective.get(objective_id, 0.0)
                if obj_spent + est > cap:
                    raise BudgetExceeded(f"objective {objective_id}", est, obj_spent, cap)
                self._reserved_by_objective[objective_id] = self._reserved_by_objective.get(objective_id, 0.0) + est
            rid = f"{task_id}:{time.time_ns()}"
            self._reserved[rid] = est
            if objective_id:
                self._reservation_objective[rid] = objective_id
            self._reserved_by_task[task_id] = task_spent + est - self.spent_for_task(task_id)
            return rid

    def release(self, reservation_id: str) -> None:
        with self._lock:
            est = self._reserved.pop(reservation_id, 0.0)
            task_id = reservation_id.split(":", 1)[0]
            self._reserved_by_task[task_id] = max(0.0, self._reserved_by_task.get(task_id, 0.0) - est)
            obj = self._reservation_objective.pop(reservation_id, None)
            if obj:
                self._reserved_by_objective[obj] = max(0.0, self._reserved_by_objective.get(obj, 0.0) - est)

    # ---- post-flight --------------------------------------------------------
    def record(self, reservation_id: str, *, task_id: str, model: str, provider: str,
               input_tokens: int, cached_tokens: int, output_tokens: int,
               cost_usd: float | None, latency_s: float, purpose: str = "work",
               extra: dict | None = None) -> None:
        """Append actual spend. If the gateway gave no cost, fall back to the estimate."""
        est = self._reserved.get(reservation_id)
        row = {
            "ts": time.time(), "task_id": task_id, "objective_id": self._reservation_objective.get(reservation_id),
            "model": model, "provider": provider,
            "input_tokens": input_tokens, "cached_tokens": cached_tokens, "output_tokens": output_tokens,
            "cost_usd": cost_usd if cost_usd is not None else est, "cost_source": "gateway" if cost_usd is not None else "estimate",
            "latency_s": round(latency_s, 3), "purpose": purpose, **(extra or {}),
        }
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            with self.ledger_path.open("a") as f:
                f.write(json.dumps(row) + "\n")
        self.release(reservation_id)

    def status(self) -> dict:
        spent = self.spent_total()
        return {"hard_cap_usd": self.hard_cap, "cap_window": self.window, "spent_usd": round(spent, 6),
                "remaining_usd": round(self.hard_cap - spent, 6), "reserved_usd": round(sum(self._reserved.values()), 6),
                "per_task_cap_usd": self.per_task_cap, "per_objective_cap_usd": self.per_objective_cap}
