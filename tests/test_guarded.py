"""Guarded runtime calls: generous timeout -> diagnosis -> repair -> one retry -> RuntimeTimeout; limits found by the diagnosis."""
import asyncio

import pytest

from mix_agents.providers.claude_runtime import RuntimeLimited, RuntimeResult
from mix_agents.providers.guarded import RuntimeTimeout, TimeoutPolicy, guarded_run

FAST = TimeoutPolicy(reasoning_s=0.05, implementation_s=0.1, probe_s=0.5, retry_factor=2.0)


def res(text="ok"):
    return RuntimeResult(role="r", model="m", text=text, session_id="s", num_turns=1, duration_s=0.0)


class Slow:
    """Hangs `hangs` times, then answers. Records resets and probes."""
    provider = "claude_code"
    name = "claude_code:test"

    def __init__(self, hangs: int, limited: bool = False):
        self.hangs, self.limited, self.calls, self.probes = hangs, limited, 0, 0

    async def run_async(self, prompt, **kw):
        self.calls += 1
        if self.calls <= self.hangs:
            await asyncio.sleep(10)
        return res()

    async def probe_limits(self):
        self.probes += 1
        if self.limited:
            raise RuntimeLimited(self.name, 1_900_000_000, "five_hour", "probe says limited")
        return {"status": "allowed", "utilization": 0.1}


class SlowCodex(Slow):
    provider = "codex"
    name = "codex:test"

    def __init__(self, hangs, used=10.0, reached=None):
        super().__init__(hangs)
        self.used, self.reached, self.resets = used, reached, 0
        self.window_cap_percent = 80.0

    def _read_limits(self):
        return {"windows": [{"kind": "weekly", "used_percent": self.used, "window_minutes": 10080, "resets_at": 1_900_000_000}],
                "rate_limit_reached_type": self.reached, "spend_control_reached": False}

    def _reset_client(self):
        self.resets += 1


def run(coro):
    return asyncio.run(coro)


def test_fast_call_passes_through():
    rt = Slow(0)
    assert run(guarded_run(rt, "p", policy=FAST)).text == "ok" and rt.probes == 0


def test_timeout_then_diagnosis_then_repair_then_retry_succeeds():
    logs = []
    rt = SlowCodex(1)
    out = run(guarded_run(rt, "p", policy=FAST, log=logs.append))
    assert out.text == "ok" and rt.calls == 2 and rt.resets == 1
    assert any(l.startswith("TIMEOUT") for l in logs) and any("DIAGNOSIS" in l and "weekly 10.0%" in l for l in logs) and any("REPAIR" in l for l in logs)


def test_two_timeouts_raise_runtime_timeout_with_diagnosis():
    rt = Slow(5)
    with pytest.raises(RuntimeTimeout) as e:
        run(guarded_run(rt, "p", policy=FAST))
    assert "timed out twice" in str(e.value) and "probe answered" in str(e.value) and rt.calls == 2


def test_diagnosis_finds_a_claude_limit_and_raises_runtime_limited():
    rt = Slow(5, limited=True)
    with pytest.raises(RuntimeLimited) as e:
        run(guarded_run(rt, "p", policy=FAST))
    assert e.value.resets_at == 1_900_000_000 and e.value.limit_type == "five_hour" and rt.calls == 1


def test_diagnosis_finds_a_codex_cap_and_raises_runtime_limited():
    rt = SlowCodex(5, used=85.0)
    with pytest.raises(RuntimeLimited) as e:
        run(guarded_run(rt, "p", policy=FAST))
    assert e.value.limit_type == "weekly" and rt.calls == 1 and rt.resets == 0
