"""Vendor-neutral request/result types for API-backed workers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Message:
    role: str  # system | user | assistant | tool
    content: str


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
        chars = sum(len(m.content) for m in self.messages)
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
