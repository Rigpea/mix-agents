"""Tools a design worker can call in its loop: the analogue of running the tests. `check_layout` renders a page at the
three viewports in headless Chrome and returns the measured overflow culprits, headline lines, tiny text and decorated
lists; `check_tokens` reports colours, fonts and radii outside DESIGN.md. Both are read-only and sandbox-scoped."""
from __future__ import annotations

import json
from pathlib import Path

CHECK_LAYOUT_SPEC = {"type": "function", "function": {
    "name": "check_layout",
    "description": "Render an HTML page of the workspace at 390, 834 and 1440px in a headless browser and measure it: horizontal "
                   "overflow with the overflowing elements (by selector), hero headline line count, text under 12px, lists inside "
                   "nav/cards/footer that still show bullets. Run it on every page you wrote before finishing and fix every finding.",
    "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "page path relative to the workspace root, e.g. index.html"}},
                   "required": ["path"]}}}
CHECK_TOKENS_SPEC = {"type": "function", "function": {
    "name": "check_tokens",
    "description": "Check files against DESIGN.md: every hex colour, font family and border radius that the brief does not declare "
                   "is listed. Run it on your CSS and HTML before finishing; the audit fails on any stray value.",
    "parameters": {"type": "object", "properties": {"paths": {"type": "array", "items": {"type": "string"}, "description": "files relative to the workspace root"}},
                   "required": ["paths"]}}}


MAKE_SVG_SPEC = {"type": "function", "function": {
    "name": "make_svg",
    "description": "Generate a decorative SVG asset (Haikei-style) in DESIGN.md colours and write it into the workspace: kinds blob, "
                   "waves, blurry-gradient, circle-scatter, blob-scatter, low-poly. Deterministic by seed. Use for hero backgrounds, "
                   "section dividers and ambient shapes instead of raster images; reference it with <img width height alt=''> or inline it.",
    "parameters": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": ["blob", "waves", "blurry-gradient", "circle-scatter", "blob-scatter", "low-poly"]},
        "path": {"type": "string", "description": "output path relative to the workspace root, e.g. assets/hero-blobs.svg"},
        "colors": {"type": "array", "items": {"type": "string"}, "description": "hex colours from DESIGN.md (2 to 4)"},
        "width": {"type": "integer"}, "height": {"type": "integer"}, "seed": {"type": "integer"}, "count": {"type": "integer"},
        "background": {"type": "string", "description": "optional canvas hex"}, "opacity": {"type": "number"}},
        "required": ["kind", "path", "colors"]}}}


def design_tools(sb) -> dict[str, tuple[dict, callable]]:
    root = Path(sb.root)

    def make_svg_tool(kind: str, path: str, colors: list, width: int = 1440, height: int = 600, seed: int = 1, count: int = 5,
                      background: str | None = None, opacity: float = 1.0) -> str:
        from mix_agents.departments.design.audit import read_palette
        from mix_agents.departments.design.svg_assets import make_svg
        p = (root / path).resolve()
        if root.resolve() not in p.parents or p.suffix.lower() != ".svg":
            return "ERROR: path must be a .svg inside the workspace"
        pal, _ = read_palette(root)
        allowed = {v.lower() for v in pal.values()}
        bad = [c for c in colors if allowed and c.lower() not in allowed] + ([background] if background and allowed and background.lower() not in allowed else [])
        if bad:
            return f"ERROR: colours not in DESIGN.md: {bad}. Use the palette roles' hex values."
        try:
            svg = make_svg(kind, list(colors), width=int(width), height=int(height), seed=int(seed), count=int(count), background=background, opacity=float(opacity))
        except ValueError as e:
            return f"ERROR: {e}"
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(svg, encoding="utf-8")
        return f"wrote {p.relative_to(root.resolve())} ({len(svg)} bytes, {kind}, {width}x{height}, seed {seed})"

    def check_layout(path: str) -> str:
        from mix_agents.departments.design.audit import PROBE_WIDTHS, layout_findings
        from mix_agents.tools.screenshot import layout_probe
        p = (root / path).resolve()
        if root.resolve() not in p.parents or p.suffix.lower() not in (".html", ".htm") or not p.exists():
            return "ERROR: path must be an existing .html file inside the workspace"
        rel = str(p.relative_to(root.resolve()))
        res = {rel: {}}
        for w in PROBE_WIDTHS:
            try:
                res[rel][w] = layout_probe(p, w, allowed_roots=(root,))
            except Exception as e:  # noqa: BLE001
                res[rel][w] = {"error": str(e)[:160]}
        finds = layout_findings(res)
        lines = [f"{w}px: scrollWidth {pr.get('scrollWidth')} / viewport {pr.get('innerWidth')}; h1 lines {pr.get('h1Lines')}; "
                 f"text<12px {pr.get('smallText')}; decorated lists {pr.get('decoratedLists')}" if not pr.get("error") else f"{w}px: ERROR {pr['error']}"
                 for w, pr in res[rel].items()]
        return ("LAYOUT " + ("FAIL" if finds else "PASS") + f" for {rel}\n" + "\n".join(lines)
                + ("\nFindings (fix all):\n" + "\n".join(f"- {f}" for f in finds) if finds else "\nNo layout findings."))

    def check_tokens(paths: list[str]) -> str:
        from mix_agents.departments.design.audit import adherence, read_palette
        colors, fm = read_palette(root)
        if not colors:
            return "ERROR: no DESIGN.md with token front matter at the workspace root"
        rels = []
        for x in paths:
            p = (root / x).resolve()
            if root.resolve() in p.parents and p.exists():
                rels.append(str(p.relative_to(root.resolve())))
        adh = adherence(root, rels, colors, fm)
        n = sum(len(v) for v in adh.values() for v in [v] if isinstance(v, dict)) if False else sum(len(v) for d in adh.values() for v in d.values())
        return ("TOKENS " + ("FAIL" if n else "PASS") + "\n" + json.dumps(adh, indent=1)
                + ("\nReplace every stray value with a DESIGN.md token (use the CSS custom properties)." if n else ""))

    return {"check_layout": (CHECK_LAYOUT_SPEC, check_layout), "check_tokens": (CHECK_TOKENS_SPEC, check_tokens),
            "make_svg": (MAKE_SVG_SPEC, make_svg_tool)}
