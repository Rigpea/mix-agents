"""Deterministic stand-ins and fault injectors used by reliability scenarios (and tests)."""
from __future__ import annotations

import time
from collections.abc import Callable

from mix_agents.providers import CompletionResult, ProviderError
from mix_agents.providers.claude_runtime import ClaudeRuntime, RuntimeLimited, RuntimeResult


class ScriptedClient:
    """Pops one outcome per call: a CompletionResult or an exception to raise."""

    def __init__(self, outcomes: list):
        self.outcomes = list(outcomes)
        self.requests = []

    def complete(self, req):
        self.requests.append(req)
        if not self.outcomes:
            raise ProviderError("scripted client exhausted")
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


class FaultInjector:
    """Wraps a real or scripted client: raises `fault` for the first `count` calls, then passes through."""

    def __init__(self, inner, fault: Exception, count: int):
        self.inner, self.fault, self.remaining = inner, fault, count
        self.injected = 0

    def complete(self, req):
        if self.remaining > 0:
            self.remaining -= 1
            self.injected += 1
            raise self.fault
        return self.inner.complete(req)


def result(content="OK", model="cheap/model", cost=0.001, provider="FakeHost", tool_calls=None) -> CompletionResult:
    return CompletionResult(model=model, provider=provider, content=content, input_tokens=10, cached_tokens=0, output_tokens=2,
                            cost_usd=cost, latency_s=0.01, finish_reason="stop", tool_calls=tool_calls or [])


class ScriptedRuntime(ClaudeRuntime):
    """Subscription runtime stand-in: outcomes are text or exceptions (e.g. RuntimeLimited)."""

    def __init__(self, role: str, outcomes: list, model: str | None = None):
        super().__init__(role, model=model, query_fn=lambda p, o: None)
        self.outcomes = list(outcomes)
        self.prompts: list[str] = []

    async def run_async(self, prompt: str, **kw) -> RuntimeResult:
        self.prompts.append(prompt)
        if not self.outcomes:
            raise RuntimeError("scripted runtime exhausted")
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return RuntimeResult(role=self.role, model=self.model, text=out, session_id="s", num_turns=1, duration_s=0.05,
                             input_tokens=100, cached_tokens=0, output_tokens=20, nominal_cost_usd=0.01)


def limited(runtime_name: str, seconds_from_now: float | None, limit_type: str = "five_hour") -> RuntimeLimited:
    resets_at = (time.time() + seconds_from_now) if seconds_from_now is not None else None
    return RuntimeLimited(runtime_name, resets_at, limit_type if seconds_from_now is not None else None, "scenario")


def quiet_ceo(policy):
    """Test helper: run the Manager without the CTO's plan review, per-attempt guidance and integration diagnosis, so
    scenarios that script no CEO responses keep their original meaning. Tests of the CTO features set these themselves."""
    policy.plan_review_profiles = set()
    policy.consult_after_failed_attempts = 10**6
    policy.integration_advice = False
    return policy

