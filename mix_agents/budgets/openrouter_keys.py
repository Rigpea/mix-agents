"""Read remaining credit per OpenRouter role key (GET /api/v1/key).

This is the gateway's own view of the per-key cap. The router consults it
before dispatch so a request that cannot be paid for is refused locally
instead of failing with 402 mid-task. Values are cached briefly; the ledger
and local caps remain the primary guard.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable

_SECRET_RE = re.compile(r"sk-or-[A-Za-z0-9\-]{20,}")


class KeyCredit:
    def __init__(self, secret: Callable[[str], str | None], base_url: str = "https://openrouter.ai/api/v1",
                 ttl_s: float = 60.0, fetch: Callable[[str, str], dict] | None = None):
        self._secret = secret
        self._base = base_url.rstrip("/")
        self._ttl = ttl_s
        self._fetch = fetch or self._http_fetch
        self._cache: dict[str, tuple[float, dict]] = {}

    def _http_fetch(self, url: str, key: str) -> dict:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read()).get("data", {})
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
            raise RuntimeError(_SECRET_RE.sub("sk-or-<REDACTED>", f"key info fetch failed: {e}")) from e

    def info(self, key_env: str) -> dict | None:
        key = self._secret(key_env)
        if not key:
            return None
        now = time.time()
        hit = self._cache.get(key_env)
        if hit and now - hit[0] < self._ttl:
            return hit[1]
        try:
            data = self._fetch(f"{self._base}/key", key)
        except RuntimeError:
            return hit[1] if hit else None   # stale is better than blocking on a transient failure
        self._cache[key_env] = (now, data)
        return data

    def remaining(self, key_env: str) -> float | None:
        d = self.info(key_env)
        if not d:
            return None
        rem = d.get("limit_remaining")
        return float(rem) if rem is not None else None

    def invalidate(self) -> None:
        self._cache.clear()
