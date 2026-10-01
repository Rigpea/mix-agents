"""Opt-in live smoke test. Costs well under $0.001. Run with:  MIX_LIVE=1 uv run pytest tests/test_live_smoke.py -s"""
import os

import pytest

from mix_agents.providers import Message

pytestmark = pytest.mark.skipif(os.environ.get("MIX_LIVE") != "1", reason="set MIX_LIVE=1 to call OpenRouter")


@pytest.mark.parametrize("capability", ["coding_worker", "debug_worker", "visual_worker"])
def test_capability_roundtrip(capability, tmp_path):
    from mix_agents.fleet import build_router

    router = build_router(ledger_path=tmp_path / "ledger.jsonl", telemetry_path=tmp_path / "telemetry.jsonl")
    res, rec = router.complete(capability, [Message("user", "Reply with exactly: OK")],
                               task_id=f"smoke-{capability}", task_class="smoke", max_tokens=64)
    print(f"\n{capability}: {rec.model} via {rec.provider} in={res.input_tokens} out={res.output_tokens} "
          f"cost=${res.cost_usd} latency={res.latency_s:.2f}s content={res.content!r}")
    assert rec.final_status == "succeeded"
    assert res.cost_usd is not None and res.cost_usd < 0.001
    assert "OK" in (res.content or "")
