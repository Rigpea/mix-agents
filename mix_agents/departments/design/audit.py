"""Design evidence: what replaces the pytest run when the department is design.

For a task that changed pages or styles in the sandbox we (1) screenshot every changed page at the three viewports,
(2) compute DESIGN.md adherence mechanically (hex colours, font families and radii used that the brief does not declare),
and (3) ask the cheap auditor model to apply the Web Interface Guidelines checklist to the changed files and look at
the screenshots. The result is written to state/local/design_evidence/<objective>/<task>/ (outside the worktree) and returned as the evidence dict the Manager's review
prompt and the evidence_green rule understand (tests_* fields map onto the audit so the loop needs no special cases)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from mix_agents.departments import load_department
from mix_agents.departments.design.brief import HEX_RE
from mix_agents.departments.design.tokens import mix
from mix_agents.providers import Message, image_part_from_file, text_part

PAGE_EXTS = {".html", ".htm"}
STYLE_EXTS = {".css", ".scss", ".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".js"}
VIEWPORTS = {"mobile": (390, 3200), "tablet": (834, 2800), "desktop": (1440, 2600)}   # tall frames: a cropped page read as "missing content" once
MAX_FILE_CHARS = 16_000
MAX_TOTAL_CHARS = 60_000
FONT_RE = re.compile(r"font-family\s*:\s*([^;}\n]+)", re.I)
RADIUS_RE = re.compile(r"border-radius\s*:\s*([^;}\n]+)", re.I)


def read_palette(sb_root: Path) -> tuple[dict[str, str], dict]:
    """(colors, front matter) from DESIGN.md at the workspace root; empty when absent or unparsable."""
    p = sb_root / "DESIGN.md"
    if not p.exists():
        return {}, {}
    text = p.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        return {}, {}
    parts = text.split("---", 2)
    try:
        fm = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError:
        return {}, {}
    colors = {str(k): str(v).lower() for k, v in (fm.get("colors") or {}).items() if isinstance(v, str)}
    return colors, fm


def allowed_colours(colors: dict[str, str]) -> set[str]:
    allowed = {v for v in colors.values() if HEX_RE.match(v)}
    for a in list(allowed):
        for b in list(allowed):
            for t in (0.85, 0.15, 0.7, 0.3, 0.5):
                allowed.add(mix(a, b, t))
    allowed |= {"#000000", "#ffffff", "#000", "#fff"}   # pure black/white are used in transparent overlays and shadows
    return allowed


_DECL_RE = re.compile(r"(?<![\w-])([a-zA-Z-]+)\s*:\s*([^;{}]+)")


def _css_values(css: str) -> list[str]:
    """Declaration values of a stylesheet (comments stripped): where colours, fonts and radii actually live."""
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    return [m.group(2) for m in _DECL_RE.finditer(css)]


def adherence(sb_root: Path, files: list[str], colors: dict[str, str], fm: dict) -> dict:
    """Mechanical DESIGN.md adherence over the given files: stray hex colours, font families, radii."""
    allowed = allowed_colours(colors)
    fams_allowed: set[str] = set()
    for v in (fm.get("typography") or {}).values():
        if isinstance(v, dict) and v.get("fontFamily"):
            fams_allowed |= {x.strip().strip("'\"").lower() for x in str(v["fontFamily"]).split(",")}
    radii_allowed = {str(v).strip().lower() for v in (fm.get("rounded") or {}).values()} | {"0", "0px", "50%", "inherit"}
    stray_colors: dict[str, list[str]] = {}
    stray_fonts: dict[str, list[str]] = {}
    stray_radii: dict[str, list[str]] = {}
    for f in files:
        p = sb_root / f
        if p.suffix.lower() not in STYLE_EXTS or not p.exists():
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        raw = txt   # fonts and radii are matched by property name on the original text; colours on declaration values
        if p.suffix.lower() in (".html", ".htm"):
            # only styling can carry colours: <style> blocks and style="" attributes. Page text such as an order id
            # "#4F2A1C" is content, not a colour (measured 2026-10-02: a false positive cost a replan and a failed objective).
            txt = "\n".join(_css_values("\n".join(re.findall(r"<style[^>]*>(.*?)</style>", txt, flags=re.S | re.I)))
                            + re.findall(r'style\s*=\s*"([^"]*)"', txt, flags=re.I)
                            + re.findall(r"style\s*=\s*'([^']*)'", txt, flags=re.I))
        elif p.suffix.lower() in (".css", ".scss"):
            # declaration values only: a selector like `#add-transaction` or `#bad` is an id, not a colour (measured 2026-10-03)
            txt = "\n".join(_css_values(txt))
        for h in HEX_RE.findall(txt):
            hh = h.lower()
            if len(hh) == 4:
                hh = "#" + "".join(c * 2 for c in hh[1:])
            if hh not in allowed:
                stray_colors.setdefault(f, []).append(h)
        if fams_allowed:
            for fam in FONT_RE.findall(raw):
                if "var(" in fam:
                    continue
                first = fam.split(",")[0].strip().strip("'\"").lower()
                if first and first not in fams_allowed and first not in ("inherit", "system-ui", "monospace", "ui-monospace"):
                    stray_fonts.setdefault(f, []).append(first)
        if radii_allowed and len(radii_allowed) > 4:
            for r in RADIUS_RE.findall(raw):
                r = r.strip().lower()
                if "var(" in r or r in radii_allowed or r.endswith("%") or r.endswith("em"):
                    continue
                if not all(x in radii_allowed for x in r.split()):
                    stray_radii.setdefault(f, []).append(r)
    return {"stray_colors": {k: sorted(set(v)) for k, v in stray_colors.items()},
            "stray_fonts": {k: sorted(set(v)) for k, v in stray_fonts.items()},
            "stray_radii": {k: sorted(set(v)) for k, v in stray_radii.items()}}


def pages_to_audit(sb_root: Path, changed: list[str], all_pages: bool) -> list[str]:
    pages = [f for f in changed if Path(f).suffix.lower() in PAGE_EXTS and not f.startswith("design/")]
    if all_pages or (not pages and any(Path(f).suffix.lower() == ".css" for f in changed)):
        pages = sorted(str(p.relative_to(sb_root)) for p in sb_root.rglob("*.html")
                       if not any(part in (".git", "node_modules", "design", "dist", "build") for part in p.relative_to(sb_root).parts))
    pages.sort(key=lambda x: (Path(x).name != "index.html", x))   # the home page is always among the pages screenshotted
    return pages[:6]


def _parse_verdict(text: str) -> tuple[str, int, int]:
    verdict = "FAIL"
    m = re.search(r"VERDICT:\s*(PASS|FAIL)", text, flags=re.I)
    if m:
        verdict = m.group(1).upper()
    mm = re.search(r"material:\s*(\d+)", text, flags=re.I)
    mn = re.search(r"minor:\s*(\d+)", text, flags=re.I)
    return verdict, int(mm.group(1)) if mm else (0 if verdict == "PASS" else 1), int(mn.group(1)) if mn else 0


def evidence_dir(task_id: str, parent_id: str | None = None) -> Path:
    """Audits and screenshots live outside the worktree (state/local/design_evidence/<objective>/<task>/) so the
    branch the user receives holds only the work."""
    from mix_agents import settings
    d = settings.STATE_DIR / "design_evidence" / (parent_id or "no-objective") / task_id
    d.mkdir(parents=True, exist_ok=True)
    return d


PROBE_WIDTHS = (390, 834, 1440)


def layout_findings(layout: dict) -> list[str]:
    """Material layout defects from probe results: {page: {width: probe}}. Mechanical, so the worker gets exact culprits."""
    out: list[str] = []
    for page, byw in layout.items():
        for w, pr in byw.items():
            if not isinstance(pr, dict) or pr.get("error"):
                continue
            over = int(pr.get("scrollWidth") or 0) - int(pr.get("innerWidth") or w)
            if over > 8:
                culprits = ", ".join(f"{o['sel']} (right {o['right']}px)" for o in (pr.get("overflow") or [])[:6]) or "no leaf element identified"
                out.append(f"{page}@{w}: horizontal overflow {over}px; overflowing elements: {culprits}")
            if int(w) >= 1440 and pr.get("h1Lines") and int(pr["h1Lines"]) > 3:
                out.append(f"{page}@{w}: hero headline wraps to {pr['h1Lines']} lines (limit 3): widen the container or reduce clamp()")
            if int(pr.get("smallText") or 0) > 0:
                out.append(f"{page}@{w}: {pr['smallText']} text element(s) under 12px")
            if int(pr.get("decoratedLists") or 0) > 0:
                out.append(f"{page}@{w}: {pr['decoratedLists']} list(s) inside nav/cards/footer still show bullets (list-style: none missing)")
    return out


def brief_motion(sb_root: Path) -> int:
    """The brief's motion dial (0 when there is no brief)."""
    p = sb_root / "design" / "brief.json"
    if not p.exists():
        return 0
    try:
        return int((json.loads(p.read_text()).get("dials") or {}).get("motion") or 0)
    except (ValueError, OSError, AttributeError):
        return 0


def motion_findings(layout: dict, sb_root: Path, files: list[str], motion: int) -> list[str]:
    """Measured motion versus the brief: the dial is a requirement. Reads the probe's counts and the sources (for the
    reduced-motion block and an IntersectionObserver), never the worker's claims."""
    if motion < 4:
        return []
    out: list[str] = []
    css = "\n".join((sb_root / f).read_text(encoding="utf-8", errors="replace") for f in files if (sb_root / f).exists() and Path(f).suffix.lower() in (".css", ".html", ".htm"))
    js = "\n".join((sb_root / f).read_text(encoding="utf-8", errors="replace") for f in files if (sb_root / f).exists() and Path(f).suffix.lower() in (".js", ".html", ".htm"))
    if "prefers-reduced-motion" not in css:
        out.append("motion: no @media (prefers-reduced-motion: reduce) block")
    pages = {page: next((pr for pr in byw.values() if isinstance(pr, dict) and not pr.get("error")), None) for page, byw in layout.items()}
    for page, pr in pages.items():
        if not pr or "animated" not in pr:
            continue
        animated, trans, bad, reveal = int(pr.get("animated") or 0), int(pr.get("transitions") or 0), int(pr.get("badTransitions") or 0), int(pr.get("revealTargets") or 0)
        libs = pr.get("libs") or {}
        scroll_lib = bool(libs.get("scrollTrigger")) or "IntersectionObserver" in js
        if reveal == 0 and not scroll_lib:
            out.append(f"{page}: brief motion {motion}/10 but no scroll-reveal system (no IntersectionObserver or ScrollTrigger, no .reveal targets)")
        if motion >= 7 and animated == 0 and not libs.get("gsap"):
            out.append(f"{page}: brief motion {motion}/10 but no element has a CSS animation and GSAP is not loaded (scroll-linked scenes, drift, draw-on scribbles expected)")
        if motion >= 7 and not libs.get("scrollTrigger") and int(pr.get("pinned") or 0) == 0 and "ScrollTrigger" not in js:
            out.append(f"{page}: brief motion {motion}/10 but no scroll-linked scene (ScrollTrigger pin/scrub expected; see design/vendor and libraries.md)")
        if trans == 0:
            out.append(f"{page}: no transitions on any element (hover and state changes are instant)")
        if bad:
            out.append(f"{page}: {bad} transition(s) animate layout properties (all/width/height/top/left/margin/padding); use transform and opacity")
    return out


def collect_design_evidence(sb, task: dict, fleet, *, all_pages: bool = False, capture_fn=None, probe_fn=None) -> dict:
    """Evidence dict for one task (or the whole workspace when all_pages). Never raises: a failed screenshot or auditor
    call is recorded in the evidence instead, so the review can still judge the diff."""
    from mix_agents.tools.screenshot import capture, layout_probe
    capture_fn = capture_fn or capture
    probe_fn = probe_fn or layout_probe
    root = Path(sb.root)
    task_id = str(task.get("id") or "integration")
    changed = sorted(f for f in set(sb.changed_files()) if not f.startswith("design/audits/") and not f.startswith("design/shots/"))
    ev: dict = {"files_changed": changed, "diff": sb.diff(), "tests_executed": 0, "tests_passed": 0, "tests_failed": 0,
                "test_output": "", "tests_run_by": "none", "evidence_kind": "audit", "audit_verdict": None, "audit_material": 0,
                "audit_minor": 0, "shots": [], "stray_colors": {}, "stray_fonts": {}, "stray_radii": {}, "audit_path": None,
                "layout": {}, "layout_findings": []}
    colors, fm = read_palette(root)
    files_for_audit = [f for f in changed if Path(f).suffix.lower() in STYLE_EXTS and (root / f).exists()]
    if all_pages:
        files_for_audit = sorted({*files_for_audit, *(str(p.relative_to(root)) for p in root.rglob("*.css")),
                                  *pages_to_audit(root, changed, True)})
        files_for_audit = [f for f in files_for_audit if not f.startswith("design/") and ".git" not in f][:12]
    if not files_for_audit and not all_pages:
        return ev   # nothing visual changed (e.g. a brief-only task): the reviewer judges the diff
    adh = adherence(root, files_for_audit, colors, fm) if colors else {"stray_colors": {}, "stray_fonts": {}, "stray_radii": {}}
    ev.update(adh)
    # screenshots
    out_dir = evidence_dir(task_id, task.get("parent_id"))
    if task.get("attempt"):
        out_dir = out_dir / f"attempt-{task['attempt']}"; out_dir.mkdir(exist_ok=True)   # every attempt's audit and shots are kept
    shots_dir = out_dir / "shots"
    pages = pages_to_audit(root, changed, all_pages)
    shot_errors: list[str] = []
    for page in pages[:3]:
        for name, (w, h) in VIEWPORTS.items():
            out = shots_dir / f"{Path(page).stem}-{name}.png"
            try:
                capture_fn(root / page, out, width=w, height=h, allowed_roots=(root,))
                ev["shots"].append(str(out))
            except Exception as e:  # noqa: BLE001
                shot_errors.append(f"{page}@{name}: {str(e)[:120]}")
    # layout probe (mechanical): overflow, headline lines, tiny text, decorated lists, per page and viewport
    for page in pages[:3]:
        ev["layout"][page] = {}
        for w in PROBE_WIDTHS:
            try:
                ev["layout"][page][w] = probe_fn(root / page, w, allowed_roots=(root,))
            except Exception as e:  # noqa: BLE001
                ev["layout"][page][w] = {"error": str(e)[:120]}
    ev["layout_findings"] = layout_findings(ev["layout"])
    ev["motion_dial"] = brief_motion(root)
    ev["layout_findings"] += motion_findings(ev["layout"], root, files_for_audit + ([str(p.relative_to(root)) for p in root.glob("*.js")] if all_pages else []), ev["motion_dial"])
    # auditor call
    dept = load_department("design")
    palette_txt = "\n".join(f"{k}: {v}" for k, v in colors.items()) or "(no DESIGN.md front matter found)"
    parts = [text_part(
        f"Audit these files against the checklist in your instructions. DESIGN.md palette:\n{palette_txt}\n\n"
        f"Mechanical adherence check already done (stray colours and fonts are material; stray radii are MINOR):\n"
        f"stray colours: {json.dumps(adh['stray_colors'])}\nstray fonts: {json.dumps(adh['stray_fonts'])}\nstray radii: {json.dumps(adh['stray_radii'])}\n"
        f"Layout and motion probe (measured in the browser, authoritative; these are material): {json.dumps(ev['layout_findings'])}\n"
        f"Brief motion dial: {ev['motion_dial']}/10.\n\n"
        "Screenshots follow (mobile 390, tablet 834, desktop 1440) when available; each shows the page from the top down to the "
        "frame height only, so content below the frame is NOT missing and must not be reported. End with VERDICT: PASS or VERDICT: FAIL "
        "and 'material: N, minor: M'. A material finding is one a user would notice or that breaks accessibility or the brief.")]
    total = 0
    for f in files_for_audit:
        from mix_agents.departments.common.evidence import numbered_excerpt
        numbered = numbered_excerpt(root, f, MAX_FILE_CHARS)
        if numbered is None:
            continue
        total += len(numbered)
        if total > MAX_TOTAL_CHARS:
            parts.append(text_part(f"--- {f} ---\n[HARNESS: not shown, audit input full; the file exists and is not to be reported as missing]"))
            continue
        parts.append(text_part(f"--- {f} ---\n{numbered}"))
    desktop_shots = [Path(s) for s in ev["shots"] if s.endswith("-desktop.png") or s.endswith("-mobile.png")][:4]
    for s in desktop_shots:
        try:
            parts.append(text_part(f"Screenshot {s.name}:"))
            parts.append(image_part_from_file(s))
        except Exception:  # noqa: BLE001
            pass
    text = ""
    try:
        res, _rec = fleet.router.complete("design.auditor", [Message("system", dept.prompt("design.auditor")), Message("user", parts)],
                                          task_id=f"{task_id}-audit", task_class="design_audit", parent_task_id=task.get("parent_id"),
                                          source="design_audit")
        text = (res.content or "").strip()
        verdict, material, minor = _parse_verdict(text)
        ev["tests_run_by"] = "auditor"
    except Exception as e:  # noqa: BLE001
        text = f"AUDITOR UNAVAILABLE: {str(e)[:200]}\n"
        verdict, material, minor = ("FAIL" if adh["stray_colors"] else "PASS"), (1 if adh["stray_colors"] else 0), 0
        ev["tests_run_by"] = "adherence-only"
    stray_n = sum(len(v) for v in adh["stray_colors"].values())
    mech = stray_n + len(ev["layout_findings"])
    if mech and verdict == "PASS":
        verdict, material = "FAIL", max(material, mech)
    ev.update(audit_verdict=verdict, audit_material=material, audit_minor=minor, tests_executed=1,
              tests_passed=1 if verdict == "PASS" else 0, tests_failed=0 if verdict == "PASS" else 1)
    report = (f"# Design audit: {task_id}\n\nVerdict: {verdict} (material {material}, minor {minor}); auditor: {ev['tests_run_by']}\n\n"
              f"Files: {', '.join(files_for_audit) or 'none'}\nPages shot: {', '.join(pages[:3]) or 'none'}"
              + (f"\nScreenshot errors: {'; '.join(shot_errors)}" if shot_errors else "") +
              f"\n\n## Adherence\nstray colours: {json.dumps(adh['stray_colors'])}\nstray fonts: {json.dumps(adh['stray_fonts'])}\n"
              f"stray radii: {json.dumps(adh['stray_radii'])}\n\n## Layout probe\n" + ("\n".join(f"- {f}" for f in ev["layout_findings"]) or "- clean at 390/834/1440")
              + f"\n\n## Auditor findings\n{text}\n")
    (out_dir / "audit.md").write_text(report)
    ev["audit_path"] = str(out_dir / "audit.md")
    probe_txt = ("Layout probe (measured): " + ("; ".join(ev["layout_findings"]) if ev["layout_findings"] else "clean at 390/834/1440") + "\n")
    ev["test_output"] = (f"DESIGN AUDIT ({ev['tests_run_by']}): VERDICT {verdict}, material {material}, minor {minor}; "
                         f"stray colours {stray_n}; shots {len(ev['shots'])}\n" + probe_txt + text)[-2600:]
    return ev
