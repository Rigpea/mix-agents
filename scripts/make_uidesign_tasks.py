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

TASTE_RUBRIC = [
    "Clear visual hierarchy: one dominant headline, then sections you can scan in order without reading",
    "Consistent spacing rhythm: section gaps and card paddings look deliberate and even, nothing cramped or floating",
    "Restraint: a single accent colour used for actions only; no decorative gradients, badges or icon spam",
    "Typography quality: headline fits its container without awkward wraps, body text has a comfortable measure and size",
    "Would ship: a product team could put this page in front of customers without a redesign pass",
]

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
    dict(id="uidesign_docs", slug="vercel", theme="light", kind="app", product="Pylon", dials={"variance": 3, "density": 6, "motion": 1},
         files=["docs.html", "style.css"],
         prompt="Build a documentation page for Pylon (a CLI for database migrations) as docs.html + style.css: a top bar with brand, "
                "search input (labelled) and a 'GitHub' link, a left sidebar with three groups of links and the current page marked with "
                "aria-current, an article with an h1, a lede, three h2 sections with paragraphs, a callout, two code blocks with a visible "
                "language label, a table of CLI flags, and previous/next links at the bottom. On mobile the sidebar collapses behind a "
                "button with aria-expanded."),
    dict(id="uidesign_settings", slug="raycast", theme="dark", kind="app", product="Beacon", dials={"variance": 2, "density": 6, "motion": 2},
         files=["settings.html", "style.css"],
         prompt="Build the account settings screen for Beacon (an uptime monitor) as settings.html + style.css: a top bar, a left sidebar "
                "with five sections (Profile current), and a main column with four form sections: profile (name, email, avatar upload "
                "with explicit width/height), notifications (four toggle switches built from checkboxes with visible labels), API keys "
                "(a table with masked keys, created dates in tabular numerals and a 'Revoke' secondary button per row), and a danger zone "
                "(delete account with an explanatory paragraph and a destructive button that is visually distinct but uses the "
                "DESIGN.md error colour). Every control has a visible focus state and inline validation text under at least one field."),
    dict(id="uidesign_article", slug="claude", theme="light", kind="marketing", product="Fieldnotes", dials={"variance": 5, "density": 3, "motion": 2},
         files=["article.html", "style.css"],
         prompt="Build a long-form article page for Fieldnotes (a nature journal) as article.html + style.css: a minimal top bar, an "
                "article header with kicker, headline (at most 3 lines), byline and a date using a real <time> element, a lead image "
                "placeholder with explicit width/height and alt text, body copy of at least eight paragraphs with two h2 sections, a "
                "pull quote, an inline figure with caption, a short related-articles list of three cards, and a footer. Measure 60-70ch, "
                "generous line-height, no sidebars."),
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
               "required_files": t["files"], "taste_rubric": TASTE_RUBRIC, "prompt": t["prompt"] + " " + COMMON, "setup_files": {"DESIGN.md": design_md}}
        (out_dir / f"{t['id']}.yaml").write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120))
        print("wrote", t["id"], len(design_md), "chars of DESIGN.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
