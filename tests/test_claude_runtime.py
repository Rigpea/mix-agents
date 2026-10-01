import asyncio
from dataclasses import dataclass, field
from typing import Any

import pytest

from mix_agents.providers.claude_runtime import ClaudeRuntime, RuntimeLimited, RuntimeError_


# Minimal stand-ins shaped like the SDK's dataclasses (matched by class name).
@dataclass
class TextBlock:
    text: str


@dataclass
class AssistantMessage:
    content: list
    model: str = "claude-opus-5-5"
    error: str | None = None


@dataclass
class RateLimitInfo:
    status: str
    resets_at: int | None = None
    rate_limit_type: str | None = None
    utilization: float | None = None


@dataclass
class RateLimitEvent:
    rate_limit_info: RateLimitInfo


@dataclass
class ResultMessage:
    result: str | None = "done"
    is_error: bool = False
    num_turns: int = 1
    session_id: str = "s1"
    total_cost_usd: float | None = 0.12
    usage: dict = field(default_factory=lambda: {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 50})
    subtype: str = "success"
    api_error_status: int | None = None
    errors: Any = None
    structured_output: Any = None


def scripted(messages):
    async def q(prompt, options):
        for m in messages:
            yield m
    return q


def run(rt, prompt="do it"):
    return asyncio.run(rt.run_async(prompt))


def test_success_collects_text_usage_and_nominal_cost(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-leak")
    rt = ClaudeRuntime("technical_manager", query_fn=scripted([
        RateLimitEvent(RateLimitInfo("allowed_warning", resets_at=1_900_000_000, rate_limit_type="five_hour", utilization=0.9)),
        AssistantMessage([TextBlock("hello")]),
        ResultMessage(result="final answer"),
    ]))
    res = run(rt)
    assert res.text == "final answer" and res.model == "claude-opus-5-5"
    assert (res.input_tokens, res.cached_tokens, res.output_tokens) == (100, 50, 20)
    assert res.nominal_cost_usd == 0.12
    assert res.rate_limit["status"] == "allowed_warning" and res.rate_limit["resets_at"] == 1_900_000_000
    assert "ANTHROPIC_API_KEY" not in __import__("os").environ  # stripped from our process


def test_rejected_rate_limit_raises_with_service_timestamp():
    rt = ClaudeRuntime("technical_ceo", query_fn=scripted([
        RateLimitEvent(RateLimitInfo("rejected", resets_at=1_900_000_000, rate_limit_type="seven_day_opus")),
    ]))
    with pytest.raises(RuntimeLimited) as e:
        run(rt)
    assert e.value.resets_at == 1_900_000_000 and e.value.limit_type == "seven_day_opus"
    assert e.value.runtime == "claude_code:claude-fable-5-1"


def test_rate_limit_without_timestamp_is_unknown_not_guessed():
    rt = ClaudeRuntime("senior_engineer", query_fn=scripted([AssistantMessage([], error="rate_limit")]))
    with pytest.raises(RuntimeLimited) as e:
        run(rt)
    assert e.value.resets_at is None


def test_auth_failure_is_not_a_limit():
    rt = ClaudeRuntime("senior_engineer", query_fn=scripted([AssistantMessage([], error="authentication_failed")]))
    with pytest.raises(RuntimeError_):
        run(rt)


def test_result_error_raises():
    rt = ClaudeRuntime("senior_engineer", query_fn=scripted([ResultMessage(is_error=True, subtype="error_max_turns")]))
    with pytest.raises(RuntimeError_):
        run(rt)


def test_reasoning_only_call_removes_all_builtin_tools():
    rt = ClaudeRuntime("technical_manager", query_fn=scripted([ResultMessage(result="ok")]))
    opts = rt._options("sys", [], None)
    assert opts.allowed_tools == [] and opts.tools == [] and "Read" in opts.disallowed_tools and "Bash" in opts.disallowed_tools
    opts2 = rt._options("sys", ["Read", "Bash(pytest*)"], None)
    assert opts2.tools is None and opts2.allowed_tools == ["Read", "Bash(pytest*)"]
