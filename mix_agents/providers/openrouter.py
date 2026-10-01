"""OpenRouter adapter (OpenAI-compatible chat completions).

Facts relied on (verified 2026-09-30, docs/PROVIDERS.md):
- every response carries usage.cost (USD charged) and token counts
- 402 => balance or per-key credit cap exhausted (metadata.limit_source)
- provider routing prefs: data_collection, sort, order/only/ignore, max_price
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from .base import (
    CompletionRequest,
    CompletionResult,
    ProviderCreditExhausted,
    ProviderError,
    ProviderRateLimited,
    ProviderUnavailable,
)

DEFAULT_BASE = "https://openrouter.ai/api/v1"
_SECRET_RE = re.compile(r"sk-or-[A-Za-z0-9\-]{20,}")

# transport(url, headers, body_bytes, timeout) -> (status, body_text)
Transport = Callable[[str, dict[str, str], bytes, float], tuple[int, str]]


def _urllib_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ProviderUnavailable(f"network error: {e}") from e


def redact(text: str) -> str:
    return _SECRET_RE.sub("sk-or-<REDACTED>", text)


class OpenRouterClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE,
        routing: dict[str, Any] | None = None,
        transport: Transport = _urllib_transport,
        timeout: float = 120.0,
        app_title: str = "mix-agents",
    ) -> None:
        if not api_key:
            raise ValueError("OpenRouterClient requires an api key")
        self._key = api_key
        self._base = base_url.rstrip("/")
        self._routing = routing or {}
        self._transport = transport
        self._timeout = timeout
        self._title = app_title

    def build_body(self, req: CompletionRequest) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": req.model,
            "messages": [{"role": m.role, "content": m.content} for m in req.messages],
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
        }
        if req.tools:
            body["tools"] = req.tools
        routing = {**self._routing, **req.extra.get("provider", {})}
        if routing:
            body["provider"] = routing
        if req.reasoning is False:
            body["reasoning"] = {"enabled": False}
        elif req.reasoning is True:
            body["reasoning"] = {"enabled": True}
        for k, v in req.extra.items():
            if k != "provider":
                body[k] = v
        return body

    def complete(self, req: CompletionRequest) -> CompletionResult:
        body = json.dumps(self.build_body(req)).encode()
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "X-Title": self._title,
        }
        t0 = time.monotonic()
        status, text = self._transport(f"{self._base}/chat/completions", headers, body, self._timeout)
        latency = time.monotonic() - t0
        if status == 402:
            raise ProviderCreditExhausted("openrouter credit cap reached", status, redact(text)[:500])
        if status == 429:
            raise ProviderRateLimited("openrouter rate limited", status, redact(text)[:500])
        if status >= 500:
            raise ProviderUnavailable(f"openrouter upstream error {status}", status, redact(text)[:500])
        if status != 200:
            raise ProviderError(f"openrouter error {status}", status, redact(text)[:500])
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise ProviderError("openrouter returned non-JSON", status, redact(text)[:200]) from e
        if "error" in data and not data.get("choices"):
            raise ProviderError(f"openrouter error: {data['error']}", status)
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        usage = data.get("usage") or {}
        cost = usage.get("cost")
        return CompletionResult(
            model=data.get("model", req.model),
            provider=data.get("provider", "openrouter"),
            content=msg.get("content"),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            cached_tokens=int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            cost_usd=float(cost) if cost is not None else None,
            latency_s=latency,
            finish_reason=choice.get("finish_reason"),
            tool_calls=list(msg.get("tool_calls") or []),
            request_id=data.get("id"),
            raw=data,
        )
