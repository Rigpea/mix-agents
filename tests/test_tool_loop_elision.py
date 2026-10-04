"""Old, large tool outputs are elided from the tool-loop conversation; recent ones and small ones are kept."""
from mix_agents.providers.base import Message
from mix_agents.routing import ToolLoopPolicy, elide_old_tool_outputs


def test_elision_rules():
    pol = ToolLoopPolicy(keep_recent_rounds=2, elide_min_chars=10)
    convo = [Message("system", "s"), Message("user", "u")]
    rounds = {}
    for r in range(5):
        convo.append(Message("assistant", None, tool_calls=({"id": f"c{r}", "function": {"name": "read_file", "arguments": "{}"}},)))
        convo.append(Message("tool", "x" * (5 if r == 1 else 50), tool_call_id=f"c{r}", name="read_file")); rounds[len(convo) - 1] = r
    n = elide_old_tool_outputs(convo, rounds, 5, pol)
    tool_msgs = [m for m in convo if m.role == "tool"]
    # rounds 0 and 2 are older than 5-2=3 and large -> elided; round 1 is small -> kept; rounds 3,4 recent -> kept
    assert n == 2
    assert tool_msgs[0].content.startswith("[earlier output elided (50 chars)") and tool_msgs[0].tool_call_id == "c0"
    assert tool_msgs[1].content == "xxxxx" and tool_msgs[2].content.startswith("[earlier") and tool_msgs[3].content == "x" * 50 and tool_msgs[4].content == "x" * 50
    assert elide_old_tool_outputs(convo, rounds, 5, pol) == 0   # idempotent
    assert [m.role for m in convo].count("assistant") == 5         # assistant messages untouched


def test_policy_load(tmp_path):
    p = tmp_path / "policies.yaml"; p.write_text("tool_loop: {keep_recent_rounds: 3, elide_min_chars: 100}\n")
    pol = ToolLoopPolicy.load(p); assert (pol.keep_recent_rounds, pol.elide_min_chars) == (3, 100)
    (tmp_path / "empty.yaml").write_text(""); assert ToolLoopPolicy.load(tmp_path / "empty.yaml").keep_recent_rounds == 4


def test_assistant_tool_turn_replays_reasoning_details():
    """Reasoning models return reasoning_details with tool calls and need them back on the next turn."""
    from mix_agents.providers import Message
    from mix_agents.providers.base import CompletionResult
    raw = {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}],
                                    "reasoning_details": [{"type": "reasoning.encrypted", "data": "abc"}]}}]}
    res = CompletionResult(model="m", provider="p", content="", input_tokens=1, cached_tokens=0, output_tokens=1, cost_usd=0.0, latency_s=0.0,
                           tool_calls=[{"id": "c1"}], raw=raw)
    m = Message("assistant", res.content, tool_calls=tuple(res.tool_calls), extra=res.replay_extra() or None)
    d = m.to_openai()
    assert d["reasoning_details"] == [{"type": "reasoning.encrypted", "data": "abc"}] and d["tool_calls"] == [{"id": "c1"}]
    plain = CompletionResult(model="m", provider="p", content="hi", input_tokens=1, cached_tokens=0, output_tokens=1, cost_usd=0.0, latency_s=0.0)
    assert plain.replay_extra() == () and "reasoning_details" not in Message("assistant", "hi").to_openai()
