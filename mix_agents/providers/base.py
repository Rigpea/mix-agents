"""Vendor-neutral request/result types for API-backed workers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Message:
    role: str  # system | user | assistant | tool
    content: str | None
    tool_calls: tuple | None = None      # assistant messages that requested tools (provider-format dicts)
    tool_call_id: str | None = None      # tool messages: which call this answers
    name: str | None = None              # tool messages: tool name

    def to_openai(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content if self.content is not None else ""}
        if self.tool_calls:
            d["tool_calls"] = list(self.tool_calls)
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        if self.name:
            d["name"] = self.name
        return d


@dataclass
class CompletionRequest:
    model: str
    messages: list[Message]
    max_tokens: int = 4096
    temperature: float = 0.2
    tools: list[dict[str, Any]] | None = None
    reasoning: bool | None = None  # None = provider default
    extra: dict[str, Any] = field(default_factory=dict)

    def approx_input_tokens(self) -> int:
        """Conservative pre-flight estimate (~4 chars/token, +10%)."""
        chars = sum(len(m.content or "") + len(str(m.tool_calls or "")) for m in self.messages)
        if self.tools:
            chars += len(str(self.tools))
        return int(chars / 4 * 1.1) + 16


@dataclass
class CompletionResult:
    model: str              # model id actually served
    provider: str           # upstream host (e.g. "Parasail") or vendor name
    content: str | None
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    cost_usd: float | None  # exact when the gateway reports it; else None
    latency_s: float
    finish_reason: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    request_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class ProviderError(RuntimeError):
    """Permanent failure for this request (4xx other than 429, malformed response)."""

    def __init__(self, message: str, status: int | None = None, body: str | None = None):
        super().__init__(message)
        self.status = status
        self.body = body


class ProviderRateLimited(ProviderError):
    """429: try another candidate or back off."""


class ProviderUnavailable(ProviderError):
    """5xx / network: try another candidate."""


class ProviderCreditExhausted(ProviderError):
    """402: the gateway's own hard stop fired (balance or per-key cap)."""
