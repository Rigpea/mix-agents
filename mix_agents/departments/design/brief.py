"""The design brief: the interview's answers (`design/brief.json`) and the DESIGN.md composed from them.

DESIGN.md is the contract every design worker reads (Stitch format: YAML front matter with the tokens, then the sections
agents and people both read). Composition is deterministic from tokens + answers; the design lead (Opus) may then refine
the prose sections, and the result is validated so no colour outside the palette can slip in."""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from mix_agents.departments.design.tokens import DesignTokens, apply_overrides, apply_theme, mix

REQUIRED_SECTIONS = ("Overview", "Colors", "Typography", "Layout", "Elevation", "Shapes", "Components", "Motion",
                     "Do's and Don'ts", "Responsive", "Agent Prompt Guide")
HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


@dataclass
class Brief:
    id: str
    repo: str | None = None
    product: str = "Northwind"
    kind: str = "marketing"                       # marketing | app | mobile | redesign
    references: dict = field(default_factory=lambda: {"urls": [], "images": [], "code": False, "videos": []})
    motion: dict = field(default_factory=dict)       # video slug -> measured motion profile (+ choreography once described)
    extraction: dict = field(default_factory=dict)   # ref -> {"path": md file, "tokens": {...}, "summary": str}
    base_slug: str | None = None                  # catalogue entry the direction starts from ("extracted" = reference tokens)
    mix: dict = field(default_factory=dict)       # {"typography_from": slug, "colors_from": slug}
    dials: dict = field(default_factory=lambda: {"variance": 5, "density": 5, "motion": 3})
    theme: str = "auto"                           # light | dark | both | auto
    constraints: dict = field(default_factory=lambda: {"stack": "plain", "fonts": "", "brand_colors": {}, "a11y": "AA",
                                                       "viewports": [390, 834, 1440], "nogo": ""})
    tokens: dict = field(default_factory=dict)    # final tokens (DesignTokens.as_dict()) once the direction is chosen
    status: str = "open"                          # open | approved
    lead_refine: bool = True
    created_at: float = field(default_factory=time.time)
    approved_at: float | None = None
    outputs: dict = field(default_factory=dict)   # {"design_md": path, "brief_json": path, "preview_html": path}

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "Brief":
        d = json.loads(text)
        fields = cls.__dataclass_fields__
        return cls(**{k: v for k, v in d.items() if k in fields})


# ---- tokens for a brief ------------------------------------------------------------------------------------------------
def resolve_tokens(brief: Brief, base: DesignTokens, typography_from: DesignTokens | None = None) -> DesignTokens:
    """Base direction + optional typography mix + brand overrides + theme."""
    t = base
    if typography_from is not None:
        t = DesignTokens(**{**t.as_dict(), **{k: getattr(typography_from, k) for k in
                           ("font_display", "font_body", "display_weight", "display_tracking", "display_line_height", "body_line_height")}})
    bc = brief.constraints.get("brand_colors") or {}
    t = apply_overrides(t, {"primary": bc.get("primary"), "canvas": bc.get("canvas"), "ink": bc.get("ink")})
    if brief.constraints.get("fonts"):
        fam = brief.constraints["fonts"].split(";")[0].strip()
        if fam:
            from mix_agents.departments.design.tokens import with_fallback
            t = apply_overrides(t, {"font_display": with_fallback(fam), "font_body": with_fallback(fam)})
    theme = brief.theme if brief.theme in ("light", "dark") else "auto"
    return apply_theme(t, theme)


# ---- DESIGN.md -----------------------------------------------------------------------------------------------------------
def _type_scale(t: DesignTokens) -> dict:
    def row(size, weight, lh, ls, fam=None):
        return {"fontFamily": fam or t.font_display, "fontSize": size, "fontWeight": weight, "lineHeight": lh, "letterSpacing": ls}
    return {
        "display-xl": row("64px", t.display_weight, t.display_line_height, t.display_tracking),
        "display-lg": row("48px", t.display_weight, t.display_line_height, t.display_tracking),
        "heading-md": row("28px", max(500, t.display_weight), 1.15, "-0.01em"),
        "heading-sm": row("20px", 600, 1.25, "-0.005em"),
        "body-lg": row("18px", 400, t.body_line_height, "0", t.font_body),
        "body-md": row("16px", 400, t.body_line_height, "0", t.font_body),
        "caption": row("13px", 500, 1.4, "0.01em", t.font_body),
        "button-md": row("15px", 600, 1.0, "0", t.font_body),
    }


def _video_motion_text(brief) -> str:
    """What the reference videos measured and what the describer inferred: the feel to re-create, never the artwork."""
    if not brief.motion:
        return ""
    from mix_agents.departments.design.video import motion_sentence
    out = []
    for slug, mp in brief.motion.items():
        out.append(f"Reference video `{slug}`: {motion_sentence(mp)}")
        if mp.get("choreography"):
            out.append("Observed choreography (re-create the feel on our own elements and content; do not copy artwork):\n" + mp["choreography"].strip())
    return "\n".join(out)


def _motion_text(motion: int) -> str:
    if motion <= 3:
        return ("Static by default. Only state transitions (hover, focus, open/close) animate: 150-200 ms, `transform` and "
                "`opacity` only, ease-out. No entrance animation, no parallax, no autoplaying motion.")
    if motion <= 7:
        return ("Measured motion. Entrance: fade + 12-16 px rise, 500-700 ms, cubic-bezier(.2,.7,.2,1), staggered 80 ms, once per "
                "element. Hover: 1 px lift, 220 ms. No scroll-jacking. Everything disabled under `prefers-reduced-motion`.")
    return ("Expressive motion. Entrances as above plus scroll-linked reveals, pinned sections where the content earns it, slow "
            "ambient drift on decorative layers (10-15 s). Still `transform`/`opacity` only, interruptible, and fully disabled "
            "under `prefers-reduced-motion`; autoplaying loops over 5 s get a pause control.")


def _layout_text(density: int) -> str:
    cols = 2 if density <= 3 else 3 if density <= 7 else 4
    sect = round(96 * (1.6 - (density - 1) * 0.09))
    return (f"Container `min(1200px, 100% - 2*clamp(16px, 4vw, 48px))`, centred. 12-column mental grid; feature grids use {cols} "
            f"columns on desktop, 2 on tablet, 1 on mobile. Section spacing about {sect}px on desktop, scaled to ~60% on mobile. "
            f"Spacing scale: 4, 8, 12, 16, 24, 32, 48, 64, 96 px (base 8). Body measure 60-65ch. Density dial: {density}/10.")


def compose_design_md(brief: Brief, t: DesignTokens, *, base_name: str | None = None, base_body: str | None = None,
                      extraction_notes: str | None = None) -> str:
    d = brief.dials
    front = {
        "version": "alpha", "name": f"{brief.product}-design-brief",
        "description": (f"{brief.product}: {brief.kind} design direction based on {base_name or 'extracted references'}; "
                        f"{'dark' if t.is_dark else 'light'} canvas {t.canvas}, single accent {t.primary}; variance {d.get('variance')}/10, "
                        f"density {d.get('density')}/10, motion {d.get('motion')}/10. Generated by the Mix-Agents design interview."),
        "colors": t.palette(),
        "typography": _type_scale(t),
        "rounded": {"sm": t.radius_sm, "md": t.radius_md, "lg": t.radius_lg, "pill": t.radius_pill},
        "spacing": {"xs": "4px", "sm": "8px", "md": "12px", "lg": "16px", "xl": "24px", "xxl": "32px", "xxxl": "48px", "section": "96px"},
    }
    fm = yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=120)
    base_dos = ""
    if base_body:
        m = re.search(r"^## Do'?s and Don'?ts\s*$(.*?)(?=^## |\Z)", base_body, flags=re.M | re.S)
        if m:
            base_dos = m.group(1).strip()
    c = brief.constraints
    refs = brief.references or {}
    ref_lines = [f"- URL: {u}" for u in refs.get("urls", [])] + [f"- Image: {Path(i).name}" for i in refs.get("images", [])]
    ref_lines += [f"- Video: {v.get('name')} ({v.get('frames', 0)} frames, measured motion {(brief.motion.get(v.get('slug'), {}) or {}).get('level', '?')}/10)"
                  for v in refs.get("videos", [])]
    if refs.get("code"):
        ref_lines.append("- Existing code in the repository (scanned)")
    body = f"""
# {brief.product} design brief

## Overview
{brief.kind.capitalize()} design for **{brief.product}**. Direction: {base_name or 'the extracted references'}
{'(typography mixed from ' + brief.mix['typography_from'] + ')' if brief.mix.get('typography_from') else ''}.
Theme: {brief.theme}. Dials: variance {d.get('variance')}/10, density {d.get('density')}/10, motion {d.get('motion')}/10.
Stack: {c.get('stack', 'plain')}. Accessibility target: WCAG {c.get('a11y', 'AA')}. Viewports: {', '.join(str(v) for v in c.get('viewports', [390, 834, 1440]))}px.
{('No-go: ' + c['nogo']) if c.get('nogo') else ''}

## Colors
| Role | Hex | Use |
|---|---|---|
| canvas | {t.canvas} | page background |
| surface | {t.surface} | cards, panels, sidebars |
| ink | {t.ink} | headings, body text |
| ink_muted | {t.ink_muted} | secondary text, captions, placeholders |
| hairline | {t.hairline} | borders, dividers, table rules |
| primary | {t.primary} | the single accent: primary buttons, links, focus rings, active nav |
| on_primary | {t.on_primary} | text on primary |
| success / warning / error | {t.success} / {t.warning} / {t.error} | status only, never decoration; always with an icon or label |

Accent soft (derived, for badges and icon tiles): {mix(t.primary, t.canvas, 0.85)}. Use no colour outside this table.

## Typography
Display: `{t.font_display}` at weight {t.display_weight}, letter-spacing {t.display_tracking}, line-height {t.display_line_height}.
Body: `{t.font_body}`, line-height {t.body_line_height}, measure 60-65ch. Scale: 64 / 48 / 28 / 20 / 18 / 16 / 13 px (see front matter).
Headings use `text-wrap: balance`; the hero headline never exceeds 3 lines (wide container + `clamp()`); numbers use `tabular-nums`.

## Layout
{_layout_text(int(d.get('density', 5)))}
Hero architecture (variance {d.get('variance')}/10): {'centred cinematic, two CTAs, generous whitespace' if int(d.get('variance', 5)) <= 3 else 'editorial split, text left and visual right, large negative space' if int(d.get('variance', 5)) <= 7 else 'artistic asymmetry, offset visual overlapping the text block'}.

## Elevation
{'Dark surfaces separate by tone, not shadow: surface ' + t.surface + ' on canvas ' + t.canvas + ', 1px hairline ' + t.hairline + '; one soft inset highlight on cards.' if t.is_dark else 'Light surfaces: 1px hairline ' + t.hairline + ' plus a tinted two-layer shadow (1px/2px ambient, 12px/32px soft, tinted toward ' + t.primary + ', never pure black).'} One light direction (top). No decorative shadows on text.

## Shapes
Radius: sm {t.radius_sm} (inputs), md {t.radius_md} (icon tiles, menu items), lg {t.radius_lg} (cards, visuals), pill {t.radius_pill} (buttons, badges). Nested radius = parent minus padding, never equal.

## Components
- Button primary: background primary, text on_primary, pill radius, 12px 20px padding, weight 600; hover lifts 1px; active scales 0.985; focus ring 2px primary offset 3px.
- Button secondary: transparent, 1px hairline border, ink text. Button ghost: primary text, no border.
- Input: canvas background, 1px hairline, radius sm, 11px 14px padding; placeholder ink_muted ending with "…"; error text in error colour inline below; `aria-invalid` on error.
- Card: surface background, 1px hairline, radius lg, 22-32px padding; no border-plus-shadow-plus-white combination.
- Badge: accent soft background with primary text (neutral), status variants on success/warning/error tints.
- Table: hairline row rules only, muted uppercase-free headers, numeric columns right-aligned with tabular figures.
- Navigation: brand mark + wordmark left, 4 links centre, one action right; current page marked with `aria-current`.

## Motion
{_motion_text(int(d.get('motion', 3)))}
{_video_motion_text(brief)}

## Do's and Don'ts
Do: one accent only; real copy and organic numbers; visible focus states; semantic HTML; skip link; explicit image dimensions; empty, loading and error states.
Don't: Inter or the browser default when the brief names a family; a pure black canvas; purple-blue gradients; meta-labels ("SECTION 01"); cards inside cards; 4+ line hero headlines; `transition: all`; Lorem Ipsum; exclamation marks in UI copy.
{('Inherited from the base direction:' + chr(10) + base_dos) if base_dos else ''}

## Responsive
Mobile first. Breakpoints 600px and 900px. Nav collapses to brand + action under 600px (a menu button with `aria-expanded`). Grids: 1 column under 600, 2 under 900. Hero visual stacks under the text below 900px. Type scales with `clamp()`. Never a horizontal scrollbar: root `overflow-x: hidden`, flex children `min-width: 0`.

## References
{chr(10).join(ref_lines) if ref_lines else '- None supplied; direction chosen from the catalogue.'}
{('Extraction notes:' + chr(10) + extraction_notes) if extraction_notes else ''}

## Agent Prompt Guide
You are building for **{brief.product}** ({brief.kind}). Read the front matter tokens and the tables above; every colour, font and radius you use must be in them. Stack: {c.get('stack', 'plain')} (plain HTML, CSS and JavaScript means no framework, no build step, one CSS file with custom properties named after the roles above). Honour the Motion section and `prefers-reduced-motion`. Deliver complete files, no placeholders. Before finishing, check: hero headline ≤ 3 lines at 1440px; no horizontal scroll at 390px; focus visible on every control; all three viewports screenshot clean.
"""
    return "---\n" + fm + "---\n" + body.strip() + "\n"


def validate_design_md(text: str, palette: dict[str, str] | None = None) -> list[str]:
    """Problems with a DESIGN.md: missing sections, broken front matter, colours outside the palette."""
    probs: list[str] = []
    if not text.startswith("---"):
        probs.append("no YAML front matter")
        fm: dict = {}
    else:
        parts = text.split("---", 2)
        try:
            fm = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError as e:
            probs.append(f"front matter is not valid YAML: {str(e)[:80]}"); fm = {}
    if not fm.get("colors"):
        probs.append("front matter has no colors")
    for sec in REQUIRED_SECTIONS:
        if not re.search(r"^## " + re.escape(sec), text, flags=re.M):
            probs.append(f"missing section '{sec}'")
    allowed = {v.lower() for v in (palette or fm.get("colors") or {}).values() if isinstance(v, str)}
    if allowed:
        derived = set()
        for a in list(allowed):
            for b in list(allowed):
                derived.add(mix(a, b, 0.85)); derived.add(mix(a, b, 0.15))
        # the References section quotes measured facts about other sites; only the rules sections are checked, and a
        # colour named in a prohibition ("never pure #000000") is not a colour the page may use
        scanned = re.sub(r"^## References\s*$.*?(?=^## |\Z)", "", text, flags=re.M | re.S)
        found: set[str] = set()
        for line in scanned.splitlines():
            if re.search(r"\b(never|don'?t|do not|avoid|not|instead of|rather than)\b", line, flags=re.I):
                continue
            found |= {h.lower() for h in HEX_RE.findall(line)}
        stray = sorted(found - allowed - derived)
        if stray:
            probs.append(f"colours outside the palette: {', '.join(stray[:8])}")
    return probs


async def refine_with_lead(runtime, telemetry, brief: Brief, draft: str, *, task_id: str) -> tuple[str, dict]:
    """The design lead (Opus, subscription) rewrites the prose sections for this product; tokens and hex values are
    frozen and the result is validated, so a bad answer leaves the deterministic draft in place."""
    from mix_agents.telemetry import ExecutionRecord
    rec = ExecutionRecord(task_id=task_id, agent_role="technical_manager", capability="design.lead", model=runtime.model,
                          provider="claude_code", task_class="design_brief", runtime_kind="subscription", cost_source="subscription")
    prompt = (f"You are the design lead. Below is a DESIGN.md drafted mechanically from an interview for the product "
              f"'{brief.product}' ({brief.kind}; stack {brief.constraints.get('stack')}; dials {brief.dials}; theme {brief.theme}).\n"
              "Rewrite ONLY the prose of these sections so they are specific to this product and direction: Overview, "
              "Do's and Don'ts, Agent Prompt Guide. Add 3-5 concrete do's and don'ts a frontend worker could be checked against. "
              "Keep every other section, the YAML front matter, every hex value, font name and number exactly as they are. "
              "Return the complete document and nothing else.\n\n" + draft)
    res = await runtime.run_async(prompt, system_prompt="You are a senior product design lead. Precise, concrete, no filler.", allowed_tools=[])
    rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
    text = (res.text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\n|\n```$", "", text.strip())
    probs = validate_design_md(text, palette=DesignTokens.from_dict(brief.tokens).palette() if brief.tokens else None)
    ok = bool(text) and not probs and text.split("---", 2)[1].strip() == draft.split("---", 2)[1].strip()
    telemetry.write(rec.finish("succeeded" if ok else "failed", error=None if ok else "; ".join(probs)[:200] or "front matter changed"))
    info = {"model": res.model, "nominal_usd": res.nominal_cost_usd, "input_tokens": res.input_tokens, "output_tokens": res.output_tokens,
            "accepted": ok, "problems": probs}
    if not ok:
        info["rejected_text"] = text    # kept by the caller so a rejected rewrite can be inspected, never silently lost
    return (text if ok else draft), info
