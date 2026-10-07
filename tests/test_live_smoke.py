"""Opt-in live smoke test. Costs well under $0.001. Run with:  MIX_LIVE=1 uv run pytest tests/test_live_smoke.py -s"""
import os

import pytest

from mix_agents.providers import Message

live_openrouter = pytest.mark.skipif(os.environ.get("MIX_LIVE") != "1", reason="set MIX_LIVE=1 to call OpenRouter")


@live_openrouter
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


@pytest.mark.skipif(os.environ.get("MIX_LIVE_CODEX") != "1", reason="set MIX_LIVE_CODEX=1 to spend one tiny Codex turn on the ChatGPT plan")
def test_codex_runtime_roundtrip():
    """One tool-less turn on the Codex subscription (owner-authorised, 2026-10-07: up to 80% of the weekly window).
    Prints the window before/after so the allowance cost of a call is a measured number."""
    import asyncio
    import time

    from mix_agents.providers.codex_runtime import CodexRuntime

    rt = CodexRuntime("codex_manager")
    before = rt.window_status()
    print("\ncodex window before:", before)
    t0 = time.monotonic()
    res = asyncio.run(rt.run_async("Reply with exactly: OK", system_prompt="Reply with exactly: OK", allowed_tools=[]))
    print(f"codex turn: {time.monotonic() - t0:.1f}s model={res.model} in={res.input_tokens} cached={res.cached_tokens} out={res.output_tokens} text={res.text!r}")
    after = rt.window_status()
    print("codex window after:", after)
    assert "OK" in res.text and (res.input_tokens + res.output_tokens) > 0
    assert before and after and before["plan_type"] == after["plan_type"]
