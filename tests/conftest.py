from __future__ import annotations

import json
from pathlib import Path

import pytest

from mix_agents.budgets import BudgetGuard, PriceTable
from mix_agents.budgets.guard import Price
from mix_agents.providers import CompletionResult
from mix_agents.routing import Candidate, CapabilityMap
from mix_agents.telemetry import TelemetrySink


@pytest.fixture
def prices() -> PriceTable:
    return PriceTable({
        "cheap/model": Price(0.10, 0.50),
        "pricey/model": Price(2.0, 10.0),
    })


@pytest.fixture
def guard(tmp_path: Path, prices: PriceTable) -> BudgetGuard:
    return BudgetGuard(tmp_path / "ledger.jsonl", hard_cap_usd=1.0, per_task_cap_usd=0.25, prices=prices)


@pytest.fixture
def sink(tmp_path: Path) -> TelemetrySink:
    return TelemetrySink(tmp_path / "telemetry.jsonl")


@pytest.fixture
def cmap() -> CapabilityMap:
    return CapabilityMap(
        defaults={"max_tokens": 100, "temperature": 0.0},
        capabilities={
            "coding_worker": [
                Candidate("cheap/model", "KEY_A"),
                Candidate("pricey/model", "KEY_B"),
            ],
            "unpriced_worker": [Candidate("mystery/model", "KEY_A"), Candidate("cheap/model", "KEY_A")],
        },
    )


class FakeClient:
    """Scripted provider: each call pops the next outcome (CompletionResult or Exception)."""

    def __init__(self, outcomes: list):
        self.outcomes = list(outcomes)
        self.requests = []

    def complete(self, req):
        self.requests.append(req)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def ok_result(model="cheap/model", cost=0.001, provider="FakeHost", content="OK") -> CompletionResult:
    return CompletionResult(model=model, provider=provider, content=content, input_tokens=10, cached_tokens=0,
                            output_tokens=2, cost_usd=cost, latency_s=0.01, finish_reason="stop")


def openrouter_response(cost=0.0000032, content="OK", provider="Parasail", model="qwen/qwen3-coder-next") -> str:
    return json.dumps({
        "id": "gen-123", "model": model, "provider": provider,
        "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 13, "completion_tokens": 2, "cost": cost,
                  "prompt_tokens_details": {"cached_tokens": 0}},
    })


@pytest.fixture(autouse=True, scope="session")
def _decisions_log_in_tmp(tmp_path_factory):
    """Board decision logs written by fakes and scenarios go to a temp file, never to state/local/board_decisions.jsonl."""
    import os
    os.environ["MIX_DECISIONS_PATH"] = str(tmp_path_factory.mktemp("decisions") / "board_decisions.jsonl")
    os.environ["MIX_DISPUTES_PATH"] = str(tmp_path_factory.mktemp("disputes") / "disputes.jsonl")
    os.environ["MIX_GIT_OPS_DB"] = str(tmp_path_factory.mktemp("gitops") / "git_ops.sqlite3")
    yield
    for k in ("MIX_DECISIONS_PATH", "MIX_DISPUTES_PATH", "MIX_GIT_OPS_DB"):
        os.environ.pop(k, None)

import os as _os
_os.environ.setdefault("MIX_NO_PROVISION", "1")   # the fleet's own tests never build project venvs (network, minutes)
import tempfile as _tf
_os.environ.setdefault("MIX_WORKTREES_DIR", _tf.mkdtemp(prefix="mix-test-worktrees-"))   # tests never touch the real worktree location
