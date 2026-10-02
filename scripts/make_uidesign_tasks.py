"""Generate the uidesign benchmark tasks: each ships a DESIGN.md (composed from a catalogue entry with the brief writer, so
it is exactly what the interview would produce) and asks for a page built strictly from it. Scoring is design_audit:
required files + layout probe + DESIGN.md adherence + auditor. Re-run after changing the composer; outputs are committed."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mix_agents.departments.design.brief import Brief, compose_design_md  # noqa: E402
from mix_agents.departments.design.catalogue import find  # noqa: E402
from mix_agents.departments.design.tokens import apply_theme, tokens_from_entry  # noqa: E402

COMMON = ("Plain HTML, CSS and JavaScript only (no frameworks, no build step, no external assets or fonts). Read DESIGN.md first; "
          "every colour, font family and radius must come from it (use CSS custom properties named after its colour roles). "
          "Responsive at 390, 834 and 1440px with no horizontal overflow; semantic HTML; a skip link; visible :focus-visible "
          "states on every control; prefers-reduced-motion honoured; images with explicit width/height; real copy, no Lorem Ipsum; "
          "no meta-labels like 'SECTION 01'; lists inside navigation, cards and footers without bullets.")

TASKS = [
    dict(id="uidesign_home", slug="stripe", theme="light", kind="marketing", product="Harbor", dials={"variance": 6, "density": 5, "motion": 4},
         files=["index.html", "style.css"],
         prompt="Build the marketing home page for Harbor (a shipping-insurance product) as index.html + style.css: a navigation bar "
                "(brand, four links, one action), a hero with a headline of at most 3 lines, a lede and two CTAs, a three-card feature "
                "grid, a proof band with three numbers, a CTA band and a footer with legal links."),
    dict(id="uidesign_pricing", slug="linear.app", theme="dark", kind="marketing", product="Relay", dials={"variance": 4, "density": 6, "motion": 2},
         files=["pricing.html", "style.css"],
         prompt="Build the pricing page for Relay (a team messaging product) as pricing.html + style.css: navigation, a short header, "
                "three plan cards (Free, Team, Business) with the recommended plan emphasised by colour and weight rather than height, "
                "a feature comparison table with tabular numerals, an FAQ as a plain two-column list (not an accordion), and a footer."),
    dict(id="uidesign_dashboard", slug="notion", theme="light", kind="app", product="Ledgerly", dials={"variance": 3, "density": 7, "motion": 2},
         files=["dashboard.html", "style.css"],
         prompt="Build the main dashboard screen for Ledgerly (small-business bookkeeping) as dashboard.html + style.css: a top bar with "
                "brand, search input (labelled) and a primary action, a left sidebar with six sections and the current one marked with "
                "aria-current, three stat cards with tabular numbers, a transactions table (8 rows, status badges, right-aligned amounts), "
                "a form to add a transaction with inline validation text, and empty-state copy for a 'Reports' panel."),
]


def main() -> int:
    out_dir = ROOT / "config" / "bench_tasks"
    for t in TASKS:
        entry = find(t["slug"])
        tokens = apply_theme(tokens_from_entry(entry), t["theme"])
        brief = Brief(id=f"bench-{t['id']}", product=t["product"], kind=t["kind"], base_slug=t["slug"], dials=t["dials"], theme=t["theme"],
                      constraints={"stack": "plain", "fonts": "", "brand_colors": {}, "a11y": "AA", "viewports": [390, 834, 1440], "nogo": "no carousels, no stock photography"})
        design_md = compose_design_md(brief, tokens, base_name=entry.name, base_body=entry.body())
        doc = {"id": t["id"], "category": "uidesign", "capability": "design.frontend", "task_class": "frontend", "department": "design",
               "scoring": "design_audit", "profile": "small", "max_rounds": 24, "direct_max_turns": 60,
               "required_files": t["files"], "prompt": t["prompt"] + " " + COMMON, "setup_files": {"DESIGN.md": design_md}}
        (out_dir / f"{t['id']}.yaml").write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120))
        print("wrote", t["id"], len(design_md), "chars of DESIGN.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
