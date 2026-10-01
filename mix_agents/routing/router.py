"""Capability-based routing over API workers.

Phase 2 behaviour: static candidate order from config/capabilities.yaml,
fall-through on provider errors, hard stop on budget errors. Phase 11 will
reorder candidates from measured success/cost/latency in telemetry.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from mix_agents.budgets import BudgetExceeded, BudgetGuard, UnknownPrice
from mix_agents.providers import (
    CompletionRequest,
    CompletionResult,
    Message,
    ProviderError,
)
from mix_agents.providers.base import ProviderCreditExhausted
from mix_agents.telemetry import ExecutionRecord, TelemetrySink


class NoEligibleCandidate(RuntimeError):
    pass


@dataclass(frozen=True)
class Candidate:
    model: str
    key_env: str
    reasoning: bool | None = None
    max_tokens: int | None = None
    temperature: float | None = None
    provider: str = "openrouter"


@dataclass
class CapabilityMap:
    defaults: dict[str, Any]
    capabilities: dict[str, list[Candidate]]
    descriptions: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "CapabilityMap":
        data = yaml.safe_load(path.read_text())
        defaults = data.get("defaults", {})
        caps: dict[str, list[Candidate]] = {}
        desc: dict[str, str] = {}
        for name, spec in (data.get("capabilities") or {}).items():
            desc[name] = spec.get("description", "")
            caps[name] = [
                Candidate(
                    model=c["model"], key_env=c["key_env"], reasoning=c.get("reasoning"),
                    max_tokens=c.get("max_tokens"), temperature=c.get("temperature"),
                    provider=c.get("provider", defaults.get("provider", "openrouter")),
                )
                for c in spec.get("candidates", [])
            ]
        return cls(defaults=defaults, capabilities=caps, descriptions=desc)


# client_factory(candidate) -> object with .complete(CompletionRequest) -> CompletionResult
ClientFactory = Callable[[Candidate], Any]


class Router:
    def __init__(self, cmap: CapabilityMap, guard: BudgetGuard, sink: TelemetrySink,
                 client_factory: ClientFactory, has_key: Callable[[str], bool]):
        self.cmap = cmap
        self.guard = guard
        self.sink = sink
        self._factory = client_factory
        self._has_key = has_key

    def candidates(self, capability: str) -> list[Candidate]:
        try:
            cands = self.cmap.capabilities[capability]
        except KeyError:
            raise NoEligibleCandidate(f"unknown capability {capability!r}") from None
        eligible = [c for c in cands if self._has_key(c.key_env)]
        if not eligible:
            raise NoEligibleCandidate(f"no candidate for {capability!r} has a configured key")
        return eligible

    def complete(self, capability: str, messages: list[Message], *, task_id: str,
                 task_class: str, parent_task_id: str | None = None,
                 max_tokens: int | None = None, tools: list[dict] | None = None) -> tuple[CompletionResult, ExecutionRecord]:
        last_err: Exception | None = None
        attempts = 0
        for cand in self.candidates(capability):
            req = CompletionRequest(
                model=cand.model, messages=messages, tools=tools,
                max_tokens=max_tokens or cand.max_tokens or int(self.cmap.defaults.get("max_tokens", 4096)),
                temperature=cand.temperature if cand.temperature is not None else float(self.cmap.defaults.get("temperature", 0.2)),
                reasoning=cand.reasoning,
            )
            rec = ExecutionRecord(task_id=task_id, parent_task_id=parent_task_id, agent_role=capability,
                                  capability=capability, model=cand.model, provider=cand.provider,
                                  task_class=task_class, retries=attempts)
            try:
                rid = self.guard.reserve(task_id=task_id, model=cand.model,
                                         input_tokens=req.approx_input_tokens(), max_output_tokens=req.max_tokens)
            except UnknownPrice as e:
                # fail-closed for this model; another candidate may be priced
                last_err = e
                self.sink.write(rec.finish("failed", error=f"unknown price: {e}"))
                continue
            except BudgetExceeded as e:
                self.sink.write(rec.finish("budget_blocked", error=str(e)))
                raise
            try:
                result = self._factory(cand).complete(req)
            except ProviderCreditExhausted as e:
                self.guard.release(rid)
                self.sink.write(rec.finish("budget_blocked", error=f"gateway cap: {e}"))
                raise
            except ProviderError as e:
                self.guard.release(rid)
                attempts += 1
                last_err = e
                self.sink.write(rec.finish("failed", error=str(e)))
                continue
            self.guard.record(rid, task_id=task_id, model=result.model, provider=f"{cand.provider}/{result.provider}",
                              input_tokens=result.input_tokens, cached_tokens=result.cached_tokens,
                              output_tokens=result.output_tokens, cost_usd=result.cost_usd,
                              latency_s=result.latency_s, extra={"capability": capability, "task_class": task_class})
            rec.model, rec.provider = result.model, f"{cand.provider}/{result.provider}"
            rec.input_tokens, rec.cached_tokens, rec.output_tokens = result.input_tokens, result.cached_tokens, result.output_tokens
            rec.cost_usd = result.cost_usd
            rec.cost_source = "gateway" if result.cost_usd is not None else "estimate"
            rec.tool_calls = len(result.tool_calls)
            self.sink.write(rec.finish("succeeded"))
            return result, rec
        raise NoEligibleCandidate(f"all candidates for {capability!r} failed: {last_err}")
