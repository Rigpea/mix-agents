"""Vendor-neutral request/result types for API-backed workers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


IMAGE_TOKENS_WORST_CASE = 2000   # pre-flight reservation per image part (Gemini bills ~258 tokens per 768px tile; 2000 covers a
                                 # full 1440px screenshot with margin). The guard reserves worst case; the ledger records the real cost.


def image_part(data: bytes, mime: str = "image/png", detail: str | None = None) -> dict[str, Any]:
    """OpenAI-format image content part (what OpenRouter forwards to vision models) from raw bytes, as a data URL."""
    import base64
    url = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    part: dict[str, Any] = {"type": "image_url", "image_url": {"url": url}}
    if detail:
        part["image_url"]["detail"] = detail
    return part


def image_part_from_file(path, detail: str | None = None) -> dict[str, Any]:
    from pathlib import Path
    p = Path(path)
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}.get(p.suffix.lower())
    if not mime:
        raise ValueError(f"unsupported image type {p.suffix!r}")
    return image_part(p.read_bytes(), mime, detail)


def text_part(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


@dataclass(frozen=True)
class Message:
    role: str  # system | user | assistant | tool
    content: str | list | None           # str, or a list of OpenAI-format parts ({"type": "text"|"image_url", ...}) for vision
    tool_calls: tuple | None = None      # assistant messages that requested tools (provider-format dicts)
    tool_call_id: str | None = None      # tool messages: which call this answers
    name: str | None = None              # tool messages: tool name
    extra: tuple | None = None           # extra provider fields to replay verbatim (("reasoning_details", [...]),): reasoning
                                         # models (Gemini 3, GLM, Kimi) need their thought signatures back with each tool turn

    @property
    def text(self) -> str:
        """Text content only (image parts contribute nothing). Use this wherever a str is assumed."""
        if self.content is None:
            return ""
        if isinstance(self.content, str):
            return self.content
        return "\n".join(p.get("text", "") for p in self.content if isinstance(p, dict) and p.get("type") == "text")

    @property
    def image_count(self) -> int:
        if isinstance(self.content, list):
            return sum(1 for p in self.content if isinstance(p, dict) and p.get("type") == "image_url")
        return 0

    def to_openai(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content if self.content is not None else ""}
        if self.tool_calls:
            d["tool_calls"] = list(self.tool_calls)
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        if self.name:
            d["name"] = self.name
        for k, v in (self.extra or ()):
            d[k] = v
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
        chars = sum(len(m.text) + len(str(m.tool_calls or "")) for m in self.messages)
        if self.tools:
            chars += len(str(self.tools))
        images = sum(m.image_count for m in self.messages)
        return int(chars / 4 * 1.1) + 16 + images * IMAGE_TOKENS_WORST_CASE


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

    def replay_extra(self) -> tuple:
        """Provider fields the assistant turn must carry when replayed (reasoning_details / reasoning), if any."""
        msg = ((self.raw.get("choices") or [{}])[0].get("message") or {}) if isinstance(self.raw, dict) else {}
        out = []
        for k in ("reasoning_details", "reasoning"):
            if msg.get(k):
                out.append((k, msg[k]))
        return tuple(out)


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
