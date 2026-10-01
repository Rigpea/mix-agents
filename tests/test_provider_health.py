"""Provider health: measured-slow hosts are excluded; no data means gateway order stands."""
import time

from mix_agents.routing.provider_health import ProviderHealth, ProviderHealthPolicy, slow_providers
from mix_agents.telemetry import TelemetryStore
from mix_agents.telemetry.schema import ExecutionRecord

P = ProviderHealthPolicy(min_samples=5, ratio=5.0, floor_s=10.0)


def test_slow_host_excluded_only_with_evidence():
    stats = [{"provider": "Together", "n": 100, "avg_latency_s": 2.1},
             {"provider": "OpenInference", "n": 12, "avg_latency_s": 40.0}]
    assert slow_providers(stats, P) == ["OpenInference"]
    # under-sampled host is never excluded, and never acts as the reference
    assert slow_providers([{"provider": "A", "n": 2, "avg_latency_s": 0.5}, {"provider": "B", "n": 50, "avg_latency_s": 30}], P) == []
    # merely slower but below the floor stays in
    assert slow_providers([{"provider": "A", "n": 50, "avg_latency_s": 1.0}, {"provider": "B", "n": 50, "avg_latency_s": 8.0}], P) == []
    assert slow_providers([], P) == []
    assert slow_providers(stats, ProviderHealthPolicy(enabled=False)) == []


def _rec(provider, latency, model="deepseek/deepseek-v4.1-flash"):
    return ExecutionRecord(task_id="t", agent_id="a", agent_role="coding_worker", capability="coding_worker", model=model, task_class="feature_coding",
                           provider=provider, runtime_kind="api", started_at=time.time(), ended_at=time.time(), latency_s=latency,
                           input_tokens=1, output_tokens=1, cost_usd=0.0, final_status="succeeded", source="round")


def test_store_backed_health_and_router_ignore(tmp_path):
    ts = TelemetryStore(tmp_path / "t.sqlite3")
    for _ in range(6):
        ts.write(_rec("openrouter/Together", 2.0)); ts.write(_rec("openrouter/Slow", 60.0))
    h = ProviderHealth(ts, P)
    assert h("deepseek/deepseek-v4.1-flash") == ["Slow"]
    assert h("other/model") == []
    ex = h.explain("deepseek/deepseek-v4.1-flash")
    assert {e["provider"]: e["ignored"] for e in ex} == {"Together": False, "Slow": True}

    # the router merges the exclusion into the request's provider prefs
    from mix_agents.providers.base import CompletionRequest, CompletionResult, Message
    from mix_agents.routing.router import Candidate, Router
    seen = {}

    class C:
        def complete(self, req):
            seen["provider"] = req.extra.get("provider"); return CompletionResult(model=req.model, provider="x", content="ok", input_tokens=1, cached_tokens=0, output_tokens=1, cost_usd=0.0, latency_s=0.1)
    r = Router.__new__(Router); r.provider_health = h; r._factory = lambda c: C(); r.retry = type("R", (), {"max_attempts": 1})()
    req = CompletionRequest(model="deepseek/deepseek-v4.1-flash", messages=[Message(role="user", content="hi")], max_tokens=5, extra={"provider": {"ignore": ["X"]}})
    r._call_with_retry(Candidate(model="deepseek/deepseek-v4.1-flash", provider="openrouter", key_env="K"), req)
    assert seen["provider"]["ignore"] == ["Slow", "X"]
