"""Design department Phase B: tokens, previews, brief composition/validation, the interview state machine with a fake
extractor, the dashboard API, and the lead refinement guard."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from mix_agents.departments.design.brief import Brief, compose_design_md, refine_with_lead, validate_design_md
from mix_agents.departments.design.catalogue import load_catalogue
from mix_agents.departments.design.interview import InterviewSession, tokens_from_extraction
from mix_agents.departments.design.preview import render_preview
from mix_agents.departments.design.tokens import DesignTokens, apply_theme, contrast, tokens_from_entry, with_fallback
from mix_agents.providers.base import CompletionResult

EXTRACTOR_MD = """---
colors:
  canvas: "#0b1020"
  ink: "#f2f4f8"
  primary: "#ff7a1a"
  hairline: "#1f2740"
typography:
  display-lg: {fontFamily: "Satoshi, sans-serif", fontSize: 56px, fontWeight: 700, lineHeight: 1.02, letterSpacing: -0.03em}
  body-md: {fontFamily: "Satoshi, sans-serif", fontSize: 16px}
rounded: {sm: 4px, md: 8px, lg: 14px, pill: 9999px}
---
## Design Map
- canvas #0b1020, single accent #ff7a1a used on CTAs only

## Taste DNA
### Restraint over decoration
- **Trigger**: a dark canvas invites gradients
- **Decision**: flat surfaces over gradient washes
- **Reason**: the product screenshots carry the colour
- **Evidence**: zero gradients measured; one accent at 2% of surface
"""


class FakeRouter:
    def __init__(self):
        self.calls = []

    def complete(self, capability, messages, **kw):
        self.calls.append((capability, messages, kw))
        return CompletionResult(model="fake/vision", provider="fake", content=EXTRACTOR_MD, input_tokens=1500, cached_tokens=0,
                                output_tokens=400, cost_usd=0.004, latency_s=1.0), None


def fake_fleet():
    return SimpleNamespace(router=FakeRouter(), runtimes={}, telemetry=None)


# ---- tokens / preview ------------------------------------------------------------------------------------------------
def test_tokens_from_every_catalogue_entry_are_readable():
    for e in load_catalogue():
        t = tokens_from_entry(e)
        assert contrast(t.ink, t.canvas) >= 4.5, e.slug
        assert contrast(t.on_primary, t.primary) >= 2.5, e.slug
        assert apply_theme(t, "dark").is_dark and not apply_theme(t, "light").is_dark, e.slug


def test_font_fallback_and_theme_flip():
    assert with_fallback("Linear custom sans").endswith("sans-serif")
    assert with_fallback("Georgia, serif") == "Georgia, serif"
    t = DesignTokens(canvas="#ffffff", ink="#111111", primary="#2a5bd7")
    d = apply_theme(t, "dark")
    assert d.is_dark and d.primary and contrast(d.ink, d.canvas) > 7
    assert apply_theme(t, "light") == t


def test_preview_renders_both_kinds_with_tokens_and_reduced_motion():
    t = DesignTokens(primary="#aa1133", source="unit")
    html = render_preview(t, kind="marketing", variance=9, density=9, motion=9, product="Acme")
    assert "#aa1133" in html and "prefers-reduced-motion" in html and 'class="hero asym' in html and "Component sheet" in html
    assert html.count('class="feature reveal"') == 4
    assert render_preview(t, kind="marketing", density=5).count('class="feature reveal"') == 3   # gapless 3-column grid
    app = render_preview(t, kind="app", product="Acme")
    assert 'class="shell"' in app and "Skip to content" in app and "<title>Acme preview</title>" in app


# ---- brief ---------------------------------------------------------------------------------------------------------
def test_compose_and_validate_design_md(tmp_path):
    b = Brief(id="dsn-test", product="Acme", kind="app", dials={"variance": 8, "density": 2, "motion": 9}, theme="dark")
    t = apply_theme(DesignTokens(), "dark")
    text = compose_design_md(b, t, base_name="Stripe")
    assert validate_design_md(text, palette=t.palette()) == []
    assert "## Agent Prompt Guide" in text and "artistic asymmetry" in text and "Expressive motion" in text
    broken = text.replace("## Motion", "## Movement") + "\nstray #123456 colour\n"
    probs = validate_design_md(broken, palette=t.palette())
    assert any("Motion" in p for p in probs) and any("#123456" in p for p in probs)
    assert "no YAML front matter" in validate_design_md("# nothing")
    quoted = compose_design_md(b, t, base_name="Stripe", extraction_notes="- linear.app: panels #16171a over #08090a")
    assert validate_design_md(quoted, palette=t.palette()) == []   # measured facts in References are not rules
    banned = text.replace("## Shapes", "Never use pure #000000 for the canvas; avoid #ff00ff gradients.\n## Shapes")
    assert validate_design_md(banned, palette=t.palette()) == []   # colours named in prohibitions are not stray


def test_tokens_from_extraction_front_matter():
    t = tokens_from_extraction(EXTRACTOR_MD)
    assert t and t.canvas == "#0b1020" and t.primary == "#ff7a1a" and t.is_dark and "Satoshi" in t.font_display
    assert tokens_from_extraction("no front matter") is None
    fenced = "```yaml\ncolors:\n  canvas: '#08090a'\n  ink-primary: '#f7f8f8'\n  accent-blue: '#5e6ad2'\ntypography:\n  display: {fontFamily: 'InterVariable, sans-serif', fontWeight: '500'}\n```\n## Design Map\n"
    f = tokens_from_extraction(fenced)
    assert f and f.canvas == "#08090a" and f.ink == "#f7f8f8" and f.primary == "#5e6ad2" and f.display_weight == 500


# ---- interview -----------------------------------------------------------------------------------------------------
def test_interview_walk_with_fake_extractor_and_approval(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir(); (repo / "style.css").write_text("body{background:#101010;color:#fafafa}")
    fleet = fake_fleet()
    s = InterviewSession.create(str(repo), fleet=fleet, root=tmp_path / "sessions")
    assert s.step() == "kind"
    s.answer("kind", {"kind": "app", "product": "Acme"})
    assert s.step() == "references"
    s.answer("references", {"urls": ["notaurl", "https://example.com"], "images": [], "code": True})
    assert s.brief.references == {"urls": ["https://example.com"], "images": [], "code": True, "videos": []}
    s.extract("code", "repository")
    assert fleet.router.calls[0][0] == "design.extractor"
    parts = fleet.router.calls[0][1][1].content
    assert any(p.get("type") == "text" and "style.css" in p["text"] for p in parts)
    s.answer("references", s.brief.references)
    st = s.state()
    assert st["step"] == "direction" and st["candidates"][0]["slug"] == "extracted"
    assert "Restraint over decoration" in st["extraction_summaries"]["code:repository"]
    s.answer("direction", {"base_slug": "extracted", "mix": {"typography_from": "stripe"}})
    s.answer("dials", {"variance": 2, "density": 9, "motion": 7, "theme": "dark"})
    s.answer("constraints", {"stack": "plain", "fonts": "", "brand_colors": {"primary": "#00aa55", "canvas": "nothex"}, "a11y": "AA",
                             "viewports": [390, 1440], "nogo": "no carousels", "lead_refine": False})
    assert s.step() == "confirm"
    t = s.current_tokens()
    assert t.primary == "#00aa55" and t.canvas == "#0b1020" and "sohne" in t.font_display.lower()
    html = s.preview_html()
    assert "#00aa55" in html and 'class="shell"' in html
    out = s.approve()
    assert (repo / "DESIGN.md").exists() and (repo / "design" / "brief.json").exists() and (repo / "design" / "preview.html").exists()
    assert out["validation"] == [] and out["lead"] is None
    md = (repo / "DESIGN.md").read_text()
    assert "no carousels" in md and "#00aa55" in md and "Extraction notes" in md
    assert Brief.from_json((repo / "design" / "brief.json").read_text()).status == "approved"
    # back navigation reopens later steps
    s2 = InterviewSession.load(s.brief.id, root=tmp_path / "sessions")
    assert s2.step() == "done"
    s2.brief.status = "open"; s2.answer("back", {"to": "dials"})
    assert s2.step() == "dials"


def test_interview_rejects_bad_answers(tmp_path):
    s = InterviewSession.create(None, root=tmp_path / "sessions")
    with pytest.raises(ValueError):
        s.answer("kind", {"kind": "poster"})
    s.answer("kind", {"kind": "marketing"})
    with pytest.raises(ValueError):
        s.answer("direction", {"base_slug": "nope"})
    with pytest.raises(ValueError):
        s.add_image("x.bmp", b"123")
    assert s.add_image("../../shot.png", b"\x89PNG") == "shot.png"
    assert s.candidates()[0]["slug"] in ("stripe", "apple", "airbnb", "shopify", "claude", "linear.app", "notion", "vercel", "figma", "spotify", "posthog", "raycast")


def test_dashboard_design_api(tmp_path, monkeypatch):
    from mix_agents.departments.design import interview as iv
    monkeypatch.setattr(iv, "SESSIONS_DIR", tmp_path / "sessions")
    from mix_agents.dashboard.server import create_app
    client = TestClient(create_app(fleet=fake_fleet()))
    assert client.get("/api/design/ping").json()["ok"] is True
    sid = client.post("/api/design/new", json={"product": "Acme"}).json()["id"]
    assert "Design interview" in client.get(f"/design/{sid}").text
    assert client.get(f"/api/design/{sid}/state").json()["step"] == "kind"
    assert client.post(f"/api/design/{sid}/answer", json={"step": "kind", "value": {"kind": "marketing"}}).json()["step"] == "references"
    assert client.post(f"/api/design/{sid}/answer", json={"step": "kind", "value": {"kind": "zzz"}}).status_code == 400
    up = client.put(f"/api/design/{sid}/upload?name=ref.png", content=b"\x89PNGdata").json()
    assert up["name"] == "ref.png"
    assert client.post(f"/api/design/{sid}/answer", json={"step": "references", "value": {"images": ["ref.png"]}}).json()["brief"]["references"]["images"] == ["ref.png"]
    ex = client.post(f"/api/design/{sid}/extract", json={"kind": "image", "ref": "ref.png"}).json()
    assert ex["ok"] and ex["tokens"]["primary"] == "#ff7a1a"
    html = client.get(f"/api/design/{sid}/preview?slug=linear.app&variance=1").text
    assert 'class="hero center' in html
    assert client.get(f"/api/design/{sid}/state").json()["candidates"][0]["slug"] == "extracted"
    client.post(f"/api/design/{sid}/answer", json={"step": "direction", "value": {"base_slug": "notion"}})
    client.post(f"/api/design/{sid}/answer", json={"step": "dials", "value": {"variance": 5, "density": 5, "motion": 2, "theme": "light"}})
    client.post(f"/api/design/{sid}/answer", json={"step": "constraints", "value": {"stack": "plain", "lead_refine": False}})
    md = client.get(f"/api/design/{sid}/design_md").json()
    assert md["problems"] == [] and "## Colors" in md["text"]
    out = client.post(f"/api/design/{sid}/approve").json()
    assert Path(out["design_md"]).exists() and out["validation"] == []
    assert client.get(f"/api/design/{sid}/state").json()["step"] == "done"
    assert client.get("/api/design/nope/state").status_code == 404


# ---- lead refinement guard ---------------------------------------------------------------------------------------------
class _Runtime:
    model = "claude-opus-5-5"

    def __init__(self, reply):
        self.reply = reply

    async def run_async(self, prompt, *, system_prompt=None, allowed_tools=None):
        return SimpleNamespace(text=self.reply, input_tokens=10, cached_tokens=0, output_tokens=20, nominal_cost_usd=0.01, model=self.model)


class _Sink:
    def __init__(self):
        self.recs = []

    def write(self, rec):
        self.recs.append(rec)


def test_lead_refinement_keeps_draft_when_palette_or_front_matter_changes():
    b = Brief(id="dsn-x", product="Acme"); t = DesignTokens(); b.tokens = t.as_dict()
    draft = compose_design_md(b, t, base_name="Stripe")
    good = draft.replace("## Overview\n", "## Overview\nAcme is a precise tool for precise people.\n")
    sink = _Sink()
    text, info = asyncio.run(refine_with_lead(_Runtime("```markdown\n" + good + "\n```"), sink, b, draft, task_id="t1"))
    assert info["accepted"] and "precise people" in text and sink.recs[-1].final_status == "succeeded"
    bad = good + "\nUse #ff00ff for buttons.\n"
    text, info = asyncio.run(refine_with_lead(_Runtime(bad), sink, b, draft, task_id="t2"))
    assert not info["accepted"] and text == draft and sink.recs[-1].final_status == "failed" and info["rejected_text"] == bad.strip()
    changed_fm = good.replace("version: alpha", "version: beta")
    text, info = asyncio.run(refine_with_lead(_Runtime(changed_fm), sink, b, draft, task_id="t3"))
    assert not info["accepted"] and text == draft
