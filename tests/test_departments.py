"""Department packs: engineering reproduces the pre-department fleet exactly; design loads with its rubrics; the Manager
validates plans against its department; image parts flow through the provider layer and the pre-flight estimate."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from mix_agents.agents.manager import Plan, _validate_tasks
from mix_agents.departments import Department, department_names, load_department
from mix_agents.departments.design.catalogue import load_catalogue, parse_design_md
from mix_agents.providers import CompletionRequest, Message, image_part, image_part_from_file, text_part
from mix_agents.providers.base import IMAGE_TOKENS_WORST_CASE
from mix_agents.providers.openrouter import OpenRouterClient


def test_engineering_pack_matches_legacy_prompts_and_roles():
    from mix_agents.agents.prompts import ROLE_PROMPTS
    from mix_agents.orchestrator.agents import CLAUDE_ROLES, WORKER_ROLES
    e = load_department("engineering")
    assert e.role_prompts == ROLE_PROMPTS
    assert e.worker_roles == WORKER_ROLES and e.claude_roles == CLAUDE_ROLES
    assert e.plan_roles == ("coding_worker", "debug_worker", "visual_worker", "senior_engineer")
    assert e.chain("debug_worker") == ["coding_worker", "senior_engineer"]
    assert e.chain("debug_worker", {"debug_worker": ["senior_engineer"]}) == ["senior_engineer"]   # policies.yaml wins
    assert e.evidence == "tests" and e.lead_role == "technical_manager" and e.oversight_role == "technical_ceo"


def test_registry_lists_both_departments_and_rejects_unknown():
    assert {"backend", "design", "engineering", "vcs"} <= set(department_names()) and "common" not in department_names()
    with pytest.raises(KeyError):
        load_department("marketing")


def test_design_pack_roles_prompts_and_rubrics():
    d = load_department("design")
    assert d.worker_roles == ("design.extractor", "design.frontend", "design.frontend_vision", "design.auditor")
    assert d.evidence == "audit" and d.default_worker_role == "design.frontend"
    assert "senior_engineer" in d.plan_roles and "technical_ceo" not in d.plan_roles
    assert d.min_task_cap_usd == 1.0 and load_department("engineering").min_task_cap_usd == 0.0
    # distilled checklists are appended to the worker prompts; Claude roles are shared with engineering
    assert "Frontend checklist" in d.prompt("design.frontend")
    assert "VERDICT: PASS" in d.prompt("design.auditor")
    assert "Taste DNA" in d.prompt("design.extractor")
    assert d.prompt("technical_ceo") == load_department("engineering").prompt("technical_ceo")
    assert d.rubric("vendor/web-interface-guidelines/command.md").startswith("---")
    assert d.rubric("does-not-exist.md") == ""


def test_vendored_assets_carry_licences_and_pins():
    root = Path("mix_agents/departments/design")
    for sub in ("rubrics/vendor/taste-skill", "rubrics/vendor/web-interface-guidelines", "rubrics/vendor/taste-url", "catalogue"):
        assert (root / sub / "LICENSE").exists(), sub
        src = (root / sub / "SOURCE.txt").read_text()
        assert "commit: " in src and "github.com/" in src


def test_plan_validation_uses_department_roles():
    tasks = [{"key": "a", "title": "t", "required_role": "coding_worker", "prompt": "p"},
             {"key": "b", "title": "t", "required_role": "design.frontend", "prompt": "p"}]
    eng, coerced = _validate_tasks([dict(t) for t in tasks], set(), load_department("engineering"))
    assert eng[1]["required_role"] == "coding_worker" and coerced == ["b:design.frontend->coding_worker"]
    des, coerced = _validate_tasks([dict(t) for t in tasks], set(), load_department("design"))
    assert des[0]["required_role"] == "design.frontend" and des[1]["required_role"] == "design.frontend"
    assert coerced == ["a:coding_worker->design.frontend"]
    p = Plan.parse(json.dumps({"tasks": tasks}), 12, load_department("design"))
    assert {t["required_role"] for t in p.tasks} == {"design.frontend"}
    # default (no department) is engineering, unchanged
    assert Plan.parse(json.dumps({"tasks": tasks}), 12).tasks[1]["required_role"] == "coding_worker"


def test_catalogue_loads_with_tokens():
    cat = load_catalogue()
    assert len(cat) >= 70
    stripe = next(e for e in cat if e.slug == "stripe")
    assert stripe.primary and stripe.canvas and stripe.font_families
    assert "Colors" in " ".join(stripe.sections) or "Color" in " ".join(stripe.sections)
    assert any(e.is_dark for e in cat) and any(not e.is_dark for e in cat)
    assert all(e.colors for e in cat), [e.slug for e in cat if not e.colors]


def test_parse_design_md_tolerates_missing_front_matter(tmp_path):
    p = tmp_path / "x" / "DESIGN.md"; p.parent.mkdir()
    p.write_text("# No front matter\n\n## Colors\n")
    e = parse_design_md(p)
    assert e.slug == "x" and e.colors == {} and e.sections == ("Colors",)


# ---- image parts -----------------------------------------------------------------------------------------------------
def test_image_parts_text_and_estimate(tmp_path):
    png = tmp_path / "a.png"; png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 100)
    m = Message("user", [text_part("describe"), image_part_from_file(png)])
    assert m.text == "describe" and m.image_count == 1
    assert m.to_openai()["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    plain = Message("user", "describe")
    req_img = CompletionRequest(model="m", messages=[m]); req_txt = CompletionRequest(model="m", messages=[plain])
    assert req_img.approx_input_tokens() - req_txt.approx_input_tokens() == IMAGE_TOKENS_WORST_CASE
    with pytest.raises(ValueError):
        image_part_from_file(tmp_path / "a.bmp")
    assert image_part(b"x", "image/jpeg", detail="low")["image_url"]["detail"] == "low"


def test_openrouter_body_passes_image_parts_through():
    client = OpenRouterClient(api_key="k", transport=lambda *a: (200, "{}"))
    m = Message("user", [text_part("hi"), image_part(b"abc")])
    body = client.build_body(CompletionRequest(model="google/gemini-3.1-flash-lite", messages=[Message("system", "s"), m]))
    assert body["messages"][0]["content"] == "s"
    assert body["messages"][1]["content"][1]["type"] == "image_url"


def test_tool_output_elision_handles_part_lists():
    from mix_agents.routing.router import ToolLoopPolicy, elide_old_tool_outputs
    convo = [Message("tool", "x" * 5000, tool_call_id="1", name="t"), Message("user", [text_part("ok")])]
    n = elide_old_tool_outputs(convo, {0: 1}, 3, ToolLoopPolicy(elide_min_chars=100, keep_recent_rounds=0))
    assert n == 1 and convo[0].text.startswith("[earlier output elided")


def test_plan_revision_aliases_are_accepted():
    """A CTO revision written as id/tier/deps/instructions parses into the canonical task shape."""
    p = Plan.parse(json.dumps({"tasks": [
        {"id": "t1", "tier": "coding_worker", "deps": [], "title": "A", "instructions": "do a", "acceptance": "a exists"},
        {"id": "t2", "tier": "senior_engineer", "deps": "t1", "title": "B", "description": "do b"}]}), 12)
    assert [t["key"] for t in p.tasks] == ["t1", "t2"]
    assert p.tasks[1]["depends_on"] == ["t1"] and p.tasks[1]["required_role"] == "senior_engineer" and p.tasks[1]["prompt"] == "do b"
    assert p.tasks[0]["acceptance_criteria"] == ["a exists"] and p.ordered()[1]["key"] == "t2"
