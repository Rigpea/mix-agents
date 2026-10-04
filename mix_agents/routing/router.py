"""Capability-based routing over API workers.

Phase 2 behaviour: static candidate order from config/capabilities.yaml,
fall-through on provider errors, hard stop on budget errors. Phase 11 will
reorder candidates from measured success/cost/latency in telemetry.
"""
from __future__ import annotations

import time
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
    ProviderRateLimited,
    ProviderUnavailable,
)
from mix_agents.providers.base import ProviderCreditExhausted
from mix_agents.telemetry import ExecutionRecord, TelemetrySink


class NoEligibleCandidate(RuntimeError):
    pass


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    backoff_base_s: float = 1.0
    backoff_max_s: float = 20.0

    @classmethod
    def load(cls, path: Path) -> "RetryPolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("provider_retry") or {}
        return cls(int(d.get("max_attempts", 3)), float(d.get("backoff_base_s", 1.0)), float(d.get("backoff_max_s", 20.0)))


@dataclass
class ToolLoopPolicy:
    """Bound conversation growth in tool loops: every round re-sends the whole conversation, so a 22-round loop
    costs ~20x a single call (measured 225k cheap tokens for one test-writing task). Tool outputs older than
    `keep_recent_rounds` are replaced by a short placeholder once they exceed `elide_min_chars`; the model can
    re-run the tool if it needs the content again. Assistant messages and tool *calls* are never touched."""
    keep_recent_rounds: int = 4
    elide_min_chars: int = 600

    @classmethod
    def load(cls, path: Path) -> "ToolLoopPolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("tool_loop") or {}
        return cls(int(d.get("keep_recent_rounds", 4)), int(d.get("elide_min_chars", 600)))


def elide_old_tool_outputs(convo: list, tool_rounds: dict[int, int], current_round: int, policy: ToolLoopPolicy) -> int:
    """tool_rounds: convo index -> round that produced that tool message. Returns the number of messages elided."""
    n = 0
    for idx, rnd in tool_rounds.items():
        if rnd < current_round - policy.keep_recent_rounds:
            m = convo[idx]
            if m.role == "tool" and m.text and len(m.text) > policy.elide_min_chars and not m.text.startswith("[earlier output elided"):
                convo[idx] = Message("tool", f"[earlier output elided ({len(m.text)} chars); run the tool again if you need it]",
                                     tool_call_id=m.tool_call_id, name=m.name)
                n += 1
    return n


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
                 client_factory: ClientFactory, has_key: Callable[[str], bool],
                 retry: "RetryPolicy | None" = None, sleep: Callable[[float], None] | None = None,
                 key_remaining: Callable[[str], float | None] | None = None, ranker: Any = None,
                 provider_health: Callable[[str], list[str]] | None = None, tool_loop: "ToolLoopPolicy | None" = None):
        self.cmap = cmap
        self.tool_loop = tool_loop or ToolLoopPolicy()
        self.provider_health = provider_health   # model -> hosts to ignore (measured slow); None = gateway order
        self._key_remaining = key_remaining
        self.ranker = ranker   # AdaptiveRanker or None (static order)
        self.guard = guard
        self.sink = sink
        self._factory = client_factory
        self._has_key = has_key
        self.retry = retry or RetryPolicy()
        self._sleep = sleep or time.sleep

    EMPTY_RETRY_MAX_TOKENS = 32768

    def _check_key_credit(self, cand: Candidate, req: CompletionRequest) -> None:
        """Refuse locally if the gateway's remaining credit on this role key cannot cover the worst case."""
        if self._key_remaining is None:
            return
        rem = self._key_remaining(cand.key_env)
        if rem is None:
            return
        est = self.guard.prices.estimate(cand.model, req.approx_input_tokens(), req.max_tokens)
        if est > rem:
            raise BudgetExceeded(f"key {cand.key_env}", est, 0.0, rem)

    def _call_with_retry(self, cand: Candidate, req: CompletionRequest) -> CompletionResult:
        """Retry transient errors (429/5xx/network) on the same candidate with exponential backoff."""
        attempt = 0
        if self.provider_health is not None:
            ignore = self.provider_health(cand.model)
            if ignore:
                prov = dict(req.extra.get("provider", {}))
                prov["ignore"] = sorted(set(prov.get("ignore", [])) | set(ignore))
                req.extra = {**req.extra, "provider": prov}
        while True:
            attempt += 1
            try:
                return self._factory(cand).complete(req)
            except (ProviderRateLimited, ProviderUnavailable) as e:
                if attempt >= self.retry.max_attempts:
                    raise
                delay = min(self.retry.backoff_base_s * (2 ** (attempt - 1)), self.retry.backoff_max_s)
                self._sleep(delay)

    def candidates(self, capability: str, task_class: str | None = None) -> list[Candidate]:
        try:
            cands = self.cmap.capabilities[capability]
        except KeyError:
            raise NoEligibleCandidate(f"unknown capability {capability!r}") from None
        eligible = [c for c in cands if self._has_key(c.key_env)]
        if not eligible:
            raise NoEligibleCandidate(f"no candidate for {capability!r} has a configured key")
        if self.ranker is not None:
            return self.ranker.rank(capability, task_class, eligible)
        return eligible

    def complete(self, capability: str, messages: list[Message], *, task_id: str,
                 task_class: str, parent_task_id: str | None = None,
                 max_tokens: int | None = None, tools: list[dict] | None = None,
                 forced: Candidate | None = None, source: str = "fleet") -> tuple[CompletionResult, ExecutionRecord]:
        last_err: Exception | None = None
        attempts = 0
        for cand in ([forced] if forced else self.candidates(capability, task_class)):
            base_max = max_tokens or cand.max_tokens or int(self.cmap.defaults.get("max_tokens", 4096))
            temperature = cand.temperature if cand.temperature is not None else float(self.cmap.defaults.get("temperature", 0.2))
            # Shapes tried in order on THIS candidate when a reasoning model returns no content because its budget was
            # consumed by thinking (finish_reason=length, empty content): double the budget, then disable reasoning.
            shapes: list[tuple[int, bool | None]] = [(base_max, cand.reasoning)]
            if cand.reasoning is not False:
                shapes += [(min(base_max * 2, self.EMPTY_RETRY_MAX_TOKENS), cand.reasoning), (base_max, False)]
            else:
                shapes += [(min(base_max * 2, self.EMPTY_RETRY_MAX_TOKENS), False)]   # truncated tool calls get one bigger try too
            result = None
            for shape_no, (mt, reasoning) in enumerate(shapes):
                req = CompletionRequest(model=cand.model, messages=messages, tools=tools, max_tokens=mt, temperature=temperature,
                                        reasoning=reasoning)
                rec = ExecutionRecord(task_id=task_id, parent_task_id=parent_task_id, agent_role=capability,
                                      capability=capability, model=cand.model, provider=cand.provider,
                                      task_class=task_class, retries=attempts, source=source)
                try:
                    self._check_key_credit(cand, req)
                    rid = self.guard.reserve(task_id=task_id, model=cand.model, objective_id=parent_task_id,
                                             input_tokens=req.approx_input_tokens(), max_output_tokens=req.max_tokens)
                except UnknownPrice as e:
                    # fail-closed for this model; another candidate may be priced
                    last_err = e
                    self.sink.write(rec.finish("failed", error=f"unknown price: {e}"))
                    break
                except BudgetExceeded as e:
                    self.sink.write(rec.finish("budget_blocked", error=str(e)))
                    raise
                try:
                    result = self._call_with_retry(cand, req)
                except ProviderCreditExhausted as e:
                    self.guard.release(rid)
                    self.sink.write(rec.finish("budget_blocked", error=f"gateway cap: {e}"))
                    raise
                except ProviderError as e:
                    self.guard.release(rid)
                    attempts += 1
                    last_err = e
                    self.sink.write(rec.finish("failed", error=str(e)))
                    result = None
                    break
                self.guard.record(rid, task_id=task_id, model=result.model, provider=f"{cand.provider}/{result.provider}",
                                  input_tokens=result.input_tokens, cached_tokens=result.cached_tokens,
                                  output_tokens=result.output_tokens, cost_usd=result.cost_usd,
                                  latency_s=result.latency_s, extra={"capability": capability, "task_class": task_class})
                rec.model, rec.provider = result.model, f"{cand.provider}/{result.provider}"
                rec.input_tokens, rec.cached_tokens, rec.output_tokens = result.input_tokens, result.cached_tokens, result.output_tokens
                rec.cost_usd = result.cost_usd
                rec.cost_source = "gateway" if result.cost_usd is not None else "estimate"
                rec.tool_calls = len(result.tool_calls)
                empty = not (result.content or "").strip() and not result.tool_calls and result.finish_reason == "length"
                # a tool call cut off by the output limit (measured 2026-10-04: three models wrote a whole page in one write_file
                # and hit 8192 tokens, so the arguments were unparseable): same remedy, a bigger budget on the same candidate
                truncated_tool = bool(result.tool_calls) and result.finish_reason == "length"
                if (empty or truncated_tool) and shape_no < len(shapes) - 1:
                    why = "empty content (reasoning consumed the budget)" if empty else "tool call truncated by the output limit"
                    self.sink.write(rec.finish("failed", error=f"{why} at max_tokens={mt}; retrying"))
                    last_err = ValueError(why)
                    result = None
                    continue
                self.sink.write(rec.finish("succeeded"))
                return result, rec
        raise NoEligibleCandidate(f"all candidates for {capability!r} failed: {last_err}")

    def complete_with_tools(self, capability: str, messages: list[Message], *, tools: list[dict], tool_executor,
                            task_id: str, task_class: str, parent_task_id: str | None = None,
                            max_tokens: int | None = None, max_rounds: int = 12,
                            forced: Candidate | None = None, source: str = "fleet") -> tuple[CompletionResult, ExecutionRecord]:
        """Agentic loop: call the model, execute requested tools, feed results back, until a final answer.

        Each round is its own budget reservation under the same task_id, so the per-task cap bounds the
        whole loop. The candidate chosen in round 1 is kept for the rest of the loop (tool-call ids are
        provider-specific). tool_executor(name, arguments_json) -> str.
        """
        convo = list(messages)
        chosen: Candidate | None = None
        total = ExecutionRecord(task_id=task_id, parent_task_id=parent_task_id, agent_role=capability, capability=capability,
                                model="", provider="", task_class=task_class, source=source)
        total.cost_usd = 0.0
        last: CompletionResult | None = None
        tool_rounds: dict[int, int] = {}
        for round_no in range(max_rounds):
            elide_old_tool_outputs(convo, tool_rounds, round_no, self.tool_loop)
            if chosen is None:
                result, rec = self.complete(capability, convo, task_id=task_id, task_class=task_class,
                                            parent_task_id=parent_task_id, max_tokens=max_tokens, tools=tools,
                                            forced=forced, source="round")
                pool = [forced] if forced else self.candidates(capability, task_class)
                chosen = next((c for c in pool if c.model == rec.model), pool[0])
            else:
                req = CompletionRequest(model=chosen.model, messages=convo, tools=tools,
                                        max_tokens=max_tokens or chosen.max_tokens or int(self.cmap.defaults.get("max_tokens", 4096)),
                                        temperature=chosen.temperature if chosen.temperature is not None else float(self.cmap.defaults.get("temperature", 0.2)),
                                        reasoning=chosen.reasoning)
                self._check_key_credit(chosen, req)
                rid = self.guard.reserve(task_id=task_id, model=chosen.model, objective_id=parent_task_id,
                                         input_tokens=req.approx_input_tokens(), max_output_tokens=req.max_tokens)
                try:
                    result = self._call_with_retry(chosen, req)
                except ProviderCreditExhausted:
                    self.guard.release(rid)
                    raise
                except ProviderError as e:
                    # A provider error mid-loop (e.g. a 400 on a long context) ends THIS attempt as a failure; the Manager's
                    # retry/reassign path then tries again, possibly on another model. Measured: an escaped 400 in a late
                    # follow-up task aborted a 5-task objective that was otherwise complete.
                    self.guard.release(rid)
                    total.retries = round_no
                    return last, total.finish("failed", error=f"provider error in round {round_no}: {e}")
                self.guard.record(rid, task_id=task_id, model=result.model, provider=f"{chosen.provider}/{result.provider}",
                                  input_tokens=result.input_tokens, cached_tokens=result.cached_tokens, output_tokens=result.output_tokens,
                                  cost_usd=result.cost_usd, latency_s=result.latency_s, extra={"capability": capability, "task_class": task_class, "round": round_no})
                rec = ExecutionRecord(task_id=task_id, agent_role=capability, capability=capability, model=result.model,
                                      provider=f"{chosen.provider}/{result.provider}", task_class=task_class, source="round",
                                      input_tokens=result.input_tokens, cached_tokens=result.cached_tokens, output_tokens=result.output_tokens,
                                      cost_usd=result.cost_usd, tool_calls=len(result.tool_calls)).finish("succeeded")
                self.sink.write(rec)
            last = result
            total.model, total.provider = rec.model, rec.provider
            total.input_tokens += rec.input_tokens; total.cached_tokens += rec.cached_tokens; total.output_tokens += rec.output_tokens
            total.cost_usd = (total.cost_usd or 0.0) + (rec.cost_usd or 0.0)
            total.cost_source = rec.cost_source
            if not result.tool_calls:
                total.retries = round_no
                return result, total.finish("succeeded")
            convo.append(Message("assistant", result.content, tool_calls=tuple(result.tool_calls), extra=result.replay_extra() or None))
            for call in result.tool_calls:
                fn = call.get("function", {})
                out = tool_executor(fn.get("name", ""), fn.get("arguments", "{}"))
                total.tool_calls += 1
                convo.append(Message("tool", out, tool_call_id=call.get("id"), name=fn.get("name")))
                tool_rounds[len(convo) - 1] = round_no
        assert last is not None
        total.retries = max_rounds
        return last, total.finish("failed", error=f"tool loop exceeded {max_rounds} rounds")
