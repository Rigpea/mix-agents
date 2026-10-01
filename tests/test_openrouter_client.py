import json

import pytest

from mix_agents.providers import CompletionRequest, Message, ProviderError, ProviderRateLimited, ProviderUnavailable
from mix_agents.providers.base import ProviderCreditExhausted
from mix_agents.providers.openrouter import OpenRouterClient, redact
from tests.conftest import openrouter_response


def make_client(status: int, body: str, captured: dict):
    def transport(url, headers, data, timeout):
        captured["url"], captured["headers"], captured["body"] = url, headers, json.loads(data)
        return status, body
    return OpenRouterClient("sk-or-v1-" + "x" * 40, routing={"data_collection": "deny", "sort": "price"}, transport=transport)


def req(**kw) -> CompletionRequest:
    return CompletionRequest(model="qwen/qwen3-coder-next", messages=[Message("user", "Reply with exactly: OK")], max_tokens=16, **kw)


def test_success_parses_cost_and_tokens():
    cap = {}
    res = make_client(200, openrouter_response(), cap).complete(req())
    assert res.content == "OK" and res.provider == "Parasail"
    assert res.input_tokens == 13 and res.output_tokens == 2
    assert res.cost_usd == pytest.approx(0.0000032)
    assert cap["url"].endswith("/chat/completions")
    assert cap["headers"]["Authorization"].startswith("Bearer sk-or-v1-")
    assert cap["body"]["provider"] == {"data_collection": "deny", "sort": "price"}
    assert cap["body"]["max_tokens"] == 16


def test_reasoning_flag_is_forwarded():
    cap = {}
    make_client(200, openrouter_response(), cap).complete(req(reasoning=False))
    assert cap["body"]["reasoning"] == {"enabled": False}


@pytest.mark.parametrize("status,exc", [(402, ProviderCreditExhausted), (429, ProviderRateLimited),
                                        (503, ProviderUnavailable), (400, ProviderError)])
def test_status_mapping(status, exc):
    with pytest.raises(exc):
        make_client(status, json.dumps({"error": {"message": "nope"}}), {}).complete(req())


def test_error_bodies_are_redacted():
    body = json.dumps({"error": {"message": "bad key sk-or-v1-" + "a" * 40}})
    with pytest.raises(ProviderError) as e:
        make_client(400, body, {}).complete(req())
    assert "sk-or-v1-aaaa" not in str(e.value.body)
    assert "<REDACTED>" in e.value.body


def test_redact_helper():
    assert redact("key sk-or-v1-" + "b" * 40 + " end") == "key sk-or-<REDACTED> end"


def test_approx_input_tokens_is_conservative():
    r = CompletionRequest(model="m", messages=[Message("user", "a" * 400)])
    assert r.approx_input_tokens() >= 100
