"""Provider health: keep OpenRouter's price sort, but drop hosts that telemetry shows are pathologically slow.

Finding (2026-09-30 benchmark): with `sort: price`, deepseek-v4.1-flash was routed to a host averaging 40 s per call
(max 291 s) while two other hosts averaged ~2 s for the same model at near-identical price. That multiplied
objective wall-time by ~10x for no budget benefit.

slow_providers(stats, ...) is pure: given per-provider latency stats for one model it returns the hosts to exclude.
A host is excluded only when (a) it has at least `min_samples` recorded calls, (b) a faster host with enough samples
exists, and (c) its average latency is above both `floor_s` and `ratio` x the fastest host's average. With no data,
nothing is excluded (OpenRouter's own order stands). The exclusion is passed as `provider.ignore` on the request.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class ProviderHealthPolicy:
    enabled: bool = True
    min_samples: int = 5
    ratio: float = 5.0
    floor_s: float = 10.0
    window_s: int = 7 * 86400

    @classmethod
    def load(cls, path: Path) -> "ProviderHealthPolicy":
        d = (yaml.safe_load(path.read_text()) or {}).get("provider_health") or {}
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


def slow_providers(stats: list[dict], policy: ProviderHealthPolicy) -> list[str]:
    """stats: [{"provider": "Together", "n": 104, "avg_latency_s": 2.1}, ...] for ONE model."""
    if not policy.enabled:
        return []
    qualified = [s for s in stats if (s.get("n") or 0) >= policy.min_samples and s.get("avg_latency_s") is not None]
    if len(qualified) < 2:
        return []
    fastest = min(s["avg_latency_s"] for s in qualified)
    cutoff = max(policy.floor_s, policy.ratio * fastest)
    return sorted(s["provider"] for s in qualified if s["avg_latency_s"] > cutoff)


class ProviderHealth:
    """Callable(model) -> list of provider names to ignore, backed by the telemetry store."""

    def __init__(self, store, policy: ProviderHealthPolicy):
        self._store = store
        self.policy = policy

    def __call__(self, model: str) -> list[str]:
        if not self.policy.enabled or not hasattr(self._store, "provider_stats"):
            return []
        return slow_providers(self._store.provider_stats(model, window_s=self.policy.window_s), self.policy)

    def explain(self, model: str) -> list[dict]:
        if not hasattr(self._store, "provider_stats"):
            return []
        stats = self._store.provider_stats(model, window_s=self.policy.window_s)
        slow = set(slow_providers(stats, self.policy))
        return [{**s, "ignored": s["provider"] in slow} for s in stats]
