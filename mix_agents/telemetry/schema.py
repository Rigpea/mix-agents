"""Structured per-execution telemetry (the dashboard's only data source).

Field list mirrors the product requirement; nothing here is fabricated:
every value comes from the request, the gateway response, or the manager's
explicit verdict.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class ExecutionRecord:
    task_id: str
    agent_role: str                      # ceo | manager | senior | coding_worker | debug_worker | visual_worker | eval_worker
    capability: str                      # capability requested from routing
    model: str                           # model id served
    provider: str                        # gateway + upstream host, e.g. "openrouter/Parasail"
    task_class: str                      # e.g. feature_coding | bug_diagnosis | visual_qa | refactor
    parent_task_id: str | None = None
    agent_id: str = field(default_factory=lambda: f"agent-{uuid.uuid4().hex[:8]}")
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None
    latency_s: float | None = None
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    cost_source: str = "unknown"         # gateway | estimate | subscription
    retries: int = 0
    tool_calls: int = 0
    files_changed: list[str] = field(default_factory=list)
    tests_executed: int = 0
    tests_passed: int = 0
    tests_failed: int = 0
    manager_verdict: str | None = None   # accepted | rejected | None (not reviewed)
    manager_score: float | None = None   # 0..1 when a rubric is used
    escalation_reason: str | None = None
    final_status: str = "running"        # running | succeeded | failed | escalated | budget_blocked | cancelled
    runtime_kind: str = "api"            # api | subscription
    error: str | None = None
    source: str = "fleet"                # fleet | eval | round (per tool-loop round; ignored by ranking)
    score: float | None = None           # eval harness score 0..1 (hidden tests passed / total)
    nominal_cost_usd: float | None = None  # subscription runs: what the API would have cost (client estimate, not billed)

    def finish(self, status: str, *, error: str | None = None) -> "ExecutionRecord":
        self.ended_at = time.time()
        self.latency_s = round(self.ended_at - self.started_at, 3)
        self.final_status = status
        self.error = error
        return self

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


class TelemetrySink:
    """Append-only JSONL. Swap for a DB in Phase 9 without touching callers."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def write(self, rec: ExecutionRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a") as f:
            f.write(rec.to_json() + "\n")

    def read_all(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(l) for l in self.path.read_text().splitlines() if l.strip()]
