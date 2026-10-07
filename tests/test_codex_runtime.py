import asyncio
import os
from dataclasses import dataclass, field
from typing import Any

import pytest

from mix_agents.providers.claude_runtime import RuntimeError_, RuntimeLimited
from mix_agents.providers.codex_runtime import CodexRuntime


# ---- fakes shaped like the SDK's types ---------------------------------------------------------------------
@dataclass
class Breakdown:
    input_tokens: int = 100
    cached_input_tokens: int = 40
    output_tokens: int = 20
    reasoning_output_tokens: int = 5
    cache_write_input_tokens: int | None = None
    total_tokens: int = 125


@dataclass
class Usage:
    total: Breakdown = field(default_factory=Breakdown)
    last: Breakdown = field(default_factory=Breakdown)


@dataclass
class ErrorInfo:
    root: Any


@dataclass
class TurnError:
    message: str
    codex_error_info: Any = None


@dataclass
class TurnResult:
    status: str = "completed"
    final_response: str | None = "final answer"
    error: TurnError | None = None
    items: list = field(default_factory=lambda: [1, 2])
    usage: Usage | None = field(default_factory=Usage)


@dataclass
class Window:
    used_percent: float
    window_duration_mins: int = 10080
    resets_at: int | None = 1_900_000_000


@dataclass
class Snapshot:
    primary: Window | None
    secondary: Window | None = None
    plan_type: str = "prolite"
    rate_limit_reached_type: str | None = None
    spend_control_reached: bool = False


@dataclass
class Credits:
    available_count: int = 2


@dataclass
class LimitsResponse:
    rate_limits: Snapshot
    rate_limit_reset_credits: Credits = field(default_factory=Credits)


class FakeThread:
    def __init__(self, outcome, calls):
        self.id, self.outcome, self.calls = "thread-1", outcome, calls

    def run(self, prompt, **kw):
        self.calls.append(("run", prompt, kw))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeRpc:
    def __init__(self, limits):
        self.limits, self.reads = limits, 0

    def request(self, method, params, response_model=None):
        assert method == "account/rateLimits/read"
        self.reads += 1
        return self.limits[min(self.reads - 1, len(self.limits) - 1)]


class FakeClient:
    def __init__(self, outcomes, limits):
        self.outcomes, self.calls = list(outcomes), []
        self._client = FakeRpc(limits)
        self.env_seen = dict(os.environ)

    def thread_start(self, **kw):
        self.calls.append(("thread_start", kw))
        return FakeThread(self.outcomes.pop(0), self.calls)


def limits(used=10.0, minutes=10080, resets=1_900_000_000, reached=None):
    return LimitsResponse(Snapshot(Window(used, minutes, resets), rate_limit_reached_type=reached))


def runtime(outcomes=(), limits_seq=None, role="codex_manager", **kw):
    client = FakeClient(outcomes, limits_seq or [limits()])
    rt = CodexRuntime(role, client_factory=lambda: client, **kw)
    return rt, client


def run(rt, prompt="do it", **kw):
    return asyncio.run(rt.run_async(prompt, **kw))


# ---- tests ------------------------------------------------------------------------------------------------------
def test_defaults_per_role_and_unknown_role_rejected():
    rt, _ = runtime()
    assert (rt.model, rt.effort, rt.name, rt.provider) == ("gpt-6.1-sol", "high", "codex:gpt-6.1-sol", "codex")
    assert CodexRuntime("codex_chair", client_factory=lambda: None).model == "gpt-6-astra"
    with pytest.raises(ValueError):
        CodexRuntime("nobody", client_factory=lambda: None)


def test_success_maps_text_tokens_session_and_refreshes_limits():
    rt, client = runtime([TurnResult()], [limits(10.0), limits(12.0)])
    res = run(rt, system_prompt="be brief", allowed_tools=[])
    assert res.text == "final answer" and res.model == "gpt-6.1-sol" and res.session_id == "thread-1"
    assert (res.input_tokens, res.cached_tokens, res.output_tokens) == (100, 40, 25)   # reasoning tokens counted as output
    assert res.nominal_cost_usd is None and res.num_turns == 1
    # one free read before the first turn, one after it; the snapshot on the result is the post-turn one
    assert client._client.reads == 2
    assert res.rate_limit == {"status": "allowed", "resets_at": 1_900_000_000, "rate_limit_type": "weekly", "utilization": 0.12}
    start = next(c for c in client.calls if c[0] == "thread_start")[1]
    assert start["model"] == "gpt-6.1-sol" and start["ephemeral"] is True and start["developer_instructions"] == "be brief"
    assert start["sandbox"].name == "read_only" and start["approval_mode"].name == "deny_all"
    assert next(c for c in client.calls if c[0] == "run")[2] == {"effort": "high"}


def test_workspace_write_when_tools_are_granted():
    rt, client = runtime([TurnResult()])
    run(rt, allowed_tools=["write_file"])
    assert next(c for c in client.calls if c[0] == "thread_start")[1]["sandbox"].name == "workspace_write"
    rt2, client2 = runtime([TurnResult()])
    run(rt2)   # None == reasoning only
    assert next(c for c in client2.calls if c[0] == "thread_start")[1]["sandbox"].name == "read_only"


def test_usage_limit_failure_raises_with_service_reset():
    failed = TurnResult(status="failed", final_response=None,
                        error=TurnError("You've hit your usage limit", ErrorInfo("usageLimitExceeded")))
    rt, client = runtime([failed], [limits(5.0), limits(100.0, 10080, 1_950_000_000)])
    with pytest.raises(RuntimeLimited) as e:
        run(rt)
    assert e.value.runtime == "codex:gpt-6.1-sol" and e.value.resets_at == 1_950_000_000 and e.value.limit_type == "weekly"
    assert "usagelimitexceeded" in e.value.detail


def test_local_cap_refuses_before_any_turn():
    rt, client = runtime([TurnResult()], [limits(80.0)], window_cap_percent=80.0)
    with pytest.raises(RuntimeLimited) as e:
        run(rt)
    assert e.value.limit_type == "weekly_cap" and e.value.resets_at == 1_900_000_000 and "80" in e.value.detail
    assert not any(c[0] == "thread_start" for c in client.calls)
    st = rt.window_status()
    assert st["capped"] is True and st["plan_type"] == "prolite" and st["banked_resets"] == 2 and st["cap_percent"] == 80.0


def test_probe_limits_allowed_warning_and_capped():
    rt, _ = runtime([], [limits(10.0)])
    assert asyncio.run(rt.probe_limits())["status"] == "allowed"
    rt, _ = runtime([], [limits(75.0)])
    info = asyncio.run(rt.probe_limits())
    assert info["status"] == "allowed_warning" and info["utilization"] == 0.75 and info["rate_limit_type"] == "weekly"
    rt, _ = runtime([], [limits(90.0)])
    with pytest.raises(RuntimeLimited) as e:
        asyncio.run(rt.probe_limits())
    assert e.value.limit_type == "weekly_cap"
    rt, _ = runtime([], [limits(50.0, minutes=300, reached="rate_limit_reached")])
    with pytest.raises(RuntimeLimited) as e:
        asyncio.run(rt.probe_limits())
    assert e.value.limit_type == "five_hour" and e.value.resets_at == 1_900_000_000


def test_server_overloaded_and_unauthorized_are_not_limits():
    over = TurnResult(status="failed", final_response=None, error=TurnError("busy", ErrorInfo("serverOverloaded")))
    rt, _ = runtime([over])
    with pytest.raises(RuntimeError_) as e:
        run(rt)
    assert "overloaded" in str(e.value)
    unauth = TurnResult(status="failed", final_response=None, error=TurnError("401", ErrorInfo("unauthorized")))
    rt, _ = runtime([unauth])
    with pytest.raises(RuntimeError_) as e:
        run(rt)
    assert "codex login" in str(e.value)
    rt, _ = runtime([TurnResult(status="interrupted", final_response=None)])
    with pytest.raises(RuntimeError_):
        run(rt)


def test_api_keys_stripped_when_fallback_off(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("CODEX_API_KEY", "sk-should-not-leak-either")
    made = []
    rt = CodexRuntime("codex_manager", client_factory=lambda: made.append(FakeClient([TurnResult()], [limits()])) or made[-1])
    run(rt)
    client = made[0]   # built lazily, after the adapter stripped the keys
    assert "OPENAI_API_KEY" not in client.env_seen and "CODEX_API_KEY" not in client.env_seen
    assert "OPENAI_API_KEY" not in os.environ and "CODEX_API_KEY" not in os.environ
    assert all(v not in os.environ for v in ("OPENAI_API_KEY", "CODEX_API_KEY"))
    env = CodexRuntime("codex_manager", client_factory=lambda: None, allow_api_fallback=True)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-kept")
    assert env._env().get("OPENAI_API_KEY") == "sk-kept"


def test_transport_closed_reconnects_once():
    class TransportClosedError(Exception):
        pass

    made = []

    def factory():
        c = FakeClient([TransportClosedError("gone") if not made else TurnResult()], [limits()])
        made.append(c)
        return c

    rt = CodexRuntime("codex_manager", client_factory=factory)
    res = run(rt)
    assert res.text == "final answer" and len(made) == 2
