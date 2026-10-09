"""The design interview: a decision tree the user walks in the browser; the output is DESIGN.md + design/brief.json.

Steps (each shows a sample before asking):
  kind -> references (URLs / screenshots / existing code / none; extraction runs on the cheap vision tier)
       -> direction (catalogue candidates as live previews, or the extracted reference; typography mix)
       -> dials (variance / density / motion, low-vs-high previews; theme)
       -> constraints (stack, fonts, brand colours, accessibility, viewports, no-go)
       -> confirm (full preview; approve writes the files; optional Opus lead refinement of the prose sections)
State lives in state/local/design_sessions/<id>/ so a closed tab or a crash loses nothing."""
from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from pathlib import Path

import yaml

from mix_agents import settings
from mix_agents.departments import load_department
from mix_agents.departments.design.brief import Brief, compose_design_md, refine_with_lead, resolve_tokens, validate_design_md
from mix_agents.departments.design.catalogue import CatalogueEntry, find, load_catalogue
from mix_agents.departments.design.preview import render_preview
from mix_agents.departments.design.tokens import DesignTokens, luminance, saturation, tokens_from_entry
from mix_agents.providers import Message, image_part_from_file, text_part

STEPS = ("kind", "references", "direction", "dials", "constraints", "confirm")
SESSIONS_DIR = settings.STATE_DIR / "design_sessions"
KINDS = {"marketing": "Marketing site or landing page", "app": "Web app or dashboard", "mobile": "Mobile web app",
         "redesign": "Redesign of an existing project"}
STACKS = {"plain": "Plain HTML, CSS and JavaScript (default)", "react-tailwind": "React + Tailwind", "nextjs": "Next.js",
          "other": "Other (describe in no-go / notes)"}
FEATURED = ("stripe", "linear.app", "notion", "vercel", "claude", "figma", "apple", "shopify", "spotify", "airbnb", "posthog", "raycast")
CODE_EXTS = {".css", ".scss", ".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte"}


class _PseudoEntry:
    def __init__(self, colors: dict, typography: dict, slug: str, rounded: dict | None = None):
        self.colors, self.typography, self.slug, self.rounded = colors, typography, slug, rounded or {}


def tokens_from_extraction(md: str, slug: str = "extracted") -> DesignTokens | None:
    """Extractor output carries DESIGN.md-compatible front matter; turn it into tokens (None when it has none)."""
    text = md.lstrip()
    block = None
    if text.startswith("---"):
        parts = text.split("---", 2)
        block = parts[1] if len(parts) >= 3 else None
    else:   # models often fence the front matter instead: ```yaml ... ```
        m = re.search(r"```(?:yaml|yml)?\s*\n(.*?)\n```", text, flags=re.S)
        block = m.group(1) if m and "colors" in m.group(1) else None
    if block is None:
        return None
    try:
        fm = yaml.safe_load(block) or {}
    except yaml.YAMLError:
        return None
    if not isinstance(fm, dict):
        return None
    colors = fm.get("colors") or {}
    if isinstance(colors, list):
        colors = {f"c{i}": (c.get("hex") if isinstance(c, dict) else c) for i, c in enumerate(colors)}
    if not colors:
        return None
    typo = fm.get("typography") or {}
    if isinstance(typo, dict) and typo and not any(isinstance(v, dict) for v in typo.values()):
        typo = {"display-lg": {"fontFamily": str(next(iter(typo.values())))}}
    return tokens_from_entry(_PseudoEntry({str(k): str(v) for k, v in colors.items()}, typo if isinstance(typo, dict) else {}, slug,
                                          fm.get("rounded") if isinstance(fm.get("rounded"), dict) else None))


class InterviewSession:
    def __init__(self, brief: Brief, fleet=None, root: Path | None = None):
        self.brief = brief
        self.fleet = fleet
        self.root = (root or SESSIONS_DIR) / brief.id
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "refs").mkdir(exist_ok=True)
        (self.root / "extraction").mkdir(exist_ok=True)
        if not (self.root / "brief.json").exists():   # loading must not rewrite (many iframes load the session at once)
            self.save()

    # ---- persistence ----
    @classmethod
    def create(cls, repo: str | None, fleet=None, root: Path | None = None, product: str | None = None) -> "InterviewSession":
        sid = "dsn-" + uuid.uuid4().hex[:8]
        b = Brief(id=sid, repo=str(Path(repo).resolve()) if repo else None, product=product or (Path(repo).name if repo else "Northwind"))
        return cls(b, fleet, root)

    @classmethod
    def load(cls, sid: str, fleet=None, root: Path | None = None) -> "InterviewSession":
        p = (root or SESSIONS_DIR) / sid / "brief.json"
        return cls(Brief.from_json(p.read_text()), fleet, root)

    @classmethod
    def list(cls, root: Path | None = None) -> list[dict]:
        root = root or SESSIONS_DIR
        out = []
        for p in sorted(root.glob("dsn-*/brief.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            b = Brief.from_json(p.read_text())
            out.append({"id": b.id, "product": b.product, "kind": b.kind, "status": b.status, "repo": b.repo, "created_at": b.created_at})
        return out

    def save(self) -> None:
        """Atomic: several preview iframes load the session concurrently, so a reader must never see a half-written file."""
        import os
        tmp = self.root / f".brief.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp"
        tmp.write_text(self.brief.to_json())
        os.replace(tmp, self.root / "brief.json")

    # ---- state for the page ----
    def step(self) -> str:
        b = self.brief
        if b.status == "approved":
            return "done"
        if not b.kind or "kind" not in b.extraction.get("_answered", []):
            return "kind"
        for s in STEPS[1:]:
            if s not in b.extraction.get("_answered", []):
                return s
        return "confirm"

    def _mark(self, step: str) -> None:
        done = self.brief.extraction.setdefault("_answered", [])
        if step not in done:
            done.append(step)

    def _unmark_from(self, step: str) -> None:
        idx = STEPS.index(step)
        self.brief.extraction["_answered"] = [s for s in self.brief.extraction.get("_answered", []) if STEPS.index(s) < idx]

    def state(self) -> dict:
        b = self.brief
        return {"id": b.id, "step": self.step(), "steps": list(STEPS), "brief": json.loads(b.to_json()), "kinds": KINDS, "stacks": STACKS,
                "candidates": self.candidates() if self.step() in ("direction", "dials", "constraints", "confirm") else [],
                "extraction_summaries": {k: v.get("summary", "") for k, v in b.extraction.items() if not k.startswith("_")},
                "tokens": self.current_tokens().as_dict(), "validation": b.outputs.get("validation")}

    # ---- answers ----
    def answer(self, step: str, value: dict) -> dict:
        b = self.brief
        if step == "kind":
            if value.get("kind") not in KINDS:
                raise ValueError("unknown kind")
            b.kind = value["kind"]
            if value.get("product"):
                b.product = str(value["product"])[:60]
            self._unmark_from("kind"); self._mark("kind")
        elif step == "references":
            urls = [u.strip() for u in (value.get("urls") or []) if u and re.match(r"^https?://", u.strip())]
            b.references = {"urls": urls[:5], "images": [i for i in (value.get("images") or []) if (self.root / "refs" / Path(i).name).exists()][:6],
                            "code": bool(value.get("code")) and bool(b.repo), "videos": list((b.references or {}).get("videos") or [])}
            self._unmark_from("references")
            if not value.get("analyse_only"):      # "Analyse references" saves the list but stays on this step
                self._mark("references")
        elif step == "direction":
            slug = value.get("base_slug")
            if slug != "extracted" and slug and not find(slug):
                raise ValueError("unknown catalogue entry")
            b.base_slug = slug or (next(iter(self.extracted_tokens()), None) and "extracted") or "stripe"
            b.mix = {k: v for k, v in (value.get("mix") or {}).items() if k in ("typography_from",) and v and (v == "extracted" or find(v))}
            self._unmark_from("direction"); self._mark("direction")
        elif step == "dials":
            for k in ("variance", "density", "motion"):
                if k in value:
                    b.dials[k] = max(1, min(10, int(value[k])))
            if value.get("theme") in ("light", "dark", "both", "auto"):
                b.theme = value["theme"]
            self._unmark_from("dials"); self._mark("dials")
        elif step == "constraints":
            c = b.constraints
            if value.get("stack") in STACKS:
                c["stack"] = value["stack"]
            c["fonts"] = str(value.get("fonts") or "")[:200]
            bc = value.get("brand_colors") or {}
            c["brand_colors"] = {k: v for k, v in bc.items() if k in ("primary", "canvas", "ink") and re.match(r"^#[0-9a-fA-F]{6}$", str(v or ""))}
            if value.get("a11y") in ("AA", "AAA"):
                c["a11y"] = value["a11y"]
            if value.get("viewports"):
                c["viewports"] = sorted({int(v) for v in value["viewports"] if 300 <= int(v) <= 3000})[:4] or [390, 834, 1440]
            c["nogo"] = str(value.get("nogo") or "")[:500]
            b.lead_refine = bool(value.get("lead_refine", True))
            self._unmark_from("constraints"); self._mark("constraints")
        elif step == "back":
            target = value.get("to")
            if target in STEPS:
                self._unmark_from(target)
        else:
            raise ValueError(f"unknown step {step}")
        b.tokens = self.current_tokens().as_dict()
        self.save()
        return self.state()

    # ---- references ----
    def add_image(self, name: str, data: bytes) -> str:
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)[:80]
        if Path(safe).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            raise ValueError("png, jpg or webp only")
        if len(data) > 8_000_000:
            raise ValueError("image over 8 MB")
        p = self.root / "refs" / safe
        p.write_bytes(data)
        return safe

    def add_video(self, name: str, data: bytes) -> dict:
        """A video reference from an upload: frames into refs/ (registered as images), a measured motion profile, the motion dial
        pre-set to the measured level (the owner can change it on the dials step)."""
        from mix_agents.departments.design import video as V
        if not V.ffmpeg_available():
            raise ValueError("ffmpeg is not installed; upload frames as images instead")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)[:80]
        if Path(safe).suffix.lower() not in V.VIDEO_EXTS:
            raise ValueError("mp4, webm, mov or m4v only")
        if len(data) > V.MAX_VIDEO_BYTES:
            raise ValueError("video over 200 MB")
        vdir = self.root / "refs" / "video"; vdir.mkdir(parents=True, exist_ok=True)
        p = vdir / safe
        p.write_bytes(data)
        return self._register_video(p, source=name)

    def add_video_from_url(self, url: str) -> dict:
        """A video reference from a URL: the file itself, or a page whose rendered DOM carries a <video>; largest variant preferred."""
        from mix_agents.departments.design import video as V
        if not V.ffmpeg_available():
            raise ValueError("ffmpeg is not installed")
        if not re.match(r"^https?://", url or ""):
            raise ValueError("http(s) URL required")
        src = url if url.lower().split("?")[0].endswith(V.VIDEO_EXTS) else next(iter(V.find_video_sources(url)), None)
        if not src:
            raise ValueError("no video found on that page")
        src = V.best_variant(src)
        vdir = self.root / "refs" / "video"; vdir.mkdir(parents=True, exist_ok=True)
        page_slug = _slug(url.rstrip("/").split("?")[0].rsplit("/", 1)[-1])[:40] or _slug(src)[:40]   # the page's own name, not the CDN path
        p = V.download(src, vdir / (page_slug + Path(src.split("?")[0]).suffix.lower()))
        return self._register_video(p, source=url)

    def _register_video(self, p: Path, *, source: str) -> dict:
        from mix_agents.departments.design import video as V
        slug = _slug(p.stem)[:40]
        frames = V.extract_frames(p, self.root / "refs", prefix=f"{slug}-frame")
        mp = V.motion_profile(p)
        b = self.brief
        b.references.setdefault("videos", [])
        b.references["videos"] = [v for v in b.references["videos"] if v.get("slug") != slug] + [
            {"slug": slug, "name": p.name, "source": source, "frames": len(frames), "path": str(p)}]
        imgs = [f.name for f in frames]
        b.references["images"] = ([x for x in b.references.get("images", []) if x not in imgs] + imgs)[:6]
        b.motion[slug] = {k: v for k, v in mp.items() if k != "series"} | {"source": source}
        b.dials["motion"] = int(mp["level"])
        self.save()
        return {"slug": slug, "frames": imgs, "motion": b.motion[slug]}

    def _extractor_messages(self, kind: str, ref: str, shots: list[Path], dom: str | None, code: str | None) -> list[Message]:
        dept = load_department("design")
        parts = [text_part(f"Reference type: {kind}. Reference: {ref}.\nProduce the Markdown described in your instructions: YAML front "
                           "matter with `colors` (role -> hex), `typography` (role -> {fontFamily, fontSize, fontWeight, lineHeight, "
                           "letterSpacing}), `rounded`, `spacing`; then '## Design Map' and '## Taste DNA'. Values only, no prose outside "
                           "those sections.")]
        for s in shots:
            parts.append(image_part_from_file(s))
        if dom:
            parts.append(text_part("Captured DOM (truncated):\n" + dom[:60_000]))
        if code:
            parts.append(text_part("Existing styles and markup (truncated):\n" + code[:60_000]))
        return [Message("system", dept.prompt("design.extractor")), Message("user", parts)]

    def extract(self, ref_kind: str, ref: str) -> dict:
        """Run the extractor on one reference. Blocks (10-40 s); the page calls it per reference."""
        if self.fleet is None:
            raise RuntimeError("no fleet attached")
        from mix_agents.tools.screenshot import capture, dump_dom
        shots: list[Path] = []; dom = code = None
        key = f"{ref_kind}:{ref}"
        out_dir = self.root / "extraction"
        if ref_kind == "url":
            shots.append(capture(ref, out_dir / f"{_slug(ref)}-desktop.png", width=1440, height=1600))
            shots.append(capture(ref, out_dir / f"{_slug(ref)}-mobile.png", width=390, height=1400))
            shots = [s.path for s in shots]
            try:
                dom = dump_dom(ref)
            except Exception:  # noqa: BLE001  (a screenshot without DOM is still useful)
                dom = None
        elif ref_kind == "image":
            p = self.root / "refs" / Path(ref).name
            if not p.exists():
                raise ValueError("unknown image")
            shots = [p]
        elif ref_kind == "code":
            code = self._collect_code()
            if not code:
                raise ValueError("no stylesheets or markup found in the repository")
        elif ref_kind == "video":
            from mix_agents.departments.design import video as V
            vid = next((v for v in self.brief.references.get("videos", []) if v.get("slug") == ref), None)
            if not vid:
                raise ValueError("unknown video")
            shots = sorted((self.root / "refs").glob(f"{ref}-frame-*.png"))
            mp = self.brief.motion.get(ref, {})
            dom = V.motion_sentence(mp) + f" Profile: {json.dumps({k: v for k, v in mp.items() if k not in ('choreography', 'source')})}"
        else:
            raise ValueError("ref_kind must be url, image, code or video")
        msgs = self._extractor_messages(ref_kind, ref, shots, dom, code)
        if ref_kind == "video":
            from mix_agents.departments.design.video import DESCRIBE_PROMPT
            msgs = [Message("system", DESCRIBE_PROMPT)] + msgs
        res, rec = self.fleet.router.complete("design.extractor", msgs, task_id=f"{self.brief.id}-extract-{_slug(ref)[:24]}",
                                              task_class="design_extraction", source="design_interview")
        md = (res.content or "").strip()
        md_path = out_dir / f"{_slug(ref)}.md"
        md_path.write_text(md)
        toks = tokens_from_extraction(md, slug=f"extracted:{_slug(ref)}")
        summary = _summary_of(md)
        self.brief.extraction[key] = {"path": str(md_path), "tokens": toks.as_dict() if toks else None, "summary": summary,
                                      "model": res.model, "cost_usd": res.cost_usd, "shots": [str(s) for s in shots]}
        if ref_kind == "video":
            m = re.search(r"^## Animation choreography\s*$(.*?)(?=^## |\Z)", md, flags=re.M | re.S)
            if m and ref in self.brief.motion:
                self.brief.motion[ref]["choreography"] = m.group(1).strip()[:2000]
        self.save()
        return self.brief.extraction[key]

    def _collect_code(self, limit: int = 60_000) -> str:
        if not self.brief.repo:
            return ""
        root = Path(self.brief.repo)
        out: list[str] = []; size = 0
        for p in sorted(root.rglob("*")):
            if any(part in (".git", "node_modules", "dist", "build", ".venv", "venv", "__pycache__") for part in p.parts):
                continue
            if p.is_file() and p.suffix.lower() in CODE_EXTS and p.stat().st_size < 200_000:
                try:
                    txt = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                chunk = f"\n--- {p.relative_to(root)} ---\n{txt[:12_000]}"
                out.append(chunk); size += len(chunk)
                if size > limit:
                    break
        return "".join(out)

    def extracted_tokens(self) -> dict[str, DesignTokens]:
        out = {}
        for k, v in self.brief.extraction.items():
            if k.startswith("_"):
                continue
            if not v.get("tokens") and v.get("path") and Path(v["path"]).exists():   # parser improved since this ran
                t = tokens_from_extraction(Path(v["path"]).read_text(), slug=f"extracted:{_slug(k)}")
                if t:
                    v["tokens"] = t.as_dict(); self.save()
            if v.get("tokens"):
                out[k] = DesignTokens.from_dict(v["tokens"])
        return out

    # ---- direction ----
    def candidates(self, n: int = 6) -> list[dict]:
        """Catalogue entries ranked for this brief: featured names first, then similarity to extracted references
        (theme and accent hue), with a mix of dark and light so the choice is real."""
        ext = list(self.extracted_tokens().values())
        want_dark = {"dark": True, "light": False}.get(self.brief.theme, ext[0].is_dark if ext else None)
        want_hue = _hue(ext[0].primary) if ext else None
        scored = []
        for e in load_catalogue():
            t = tokens_from_entry(e)
            s = 2.0 if e.slug in FEATURED else 0.0
            if want_dark is not None and t.is_dark == want_dark:
                s += 1.0
            if want_hue is not None:
                s += 1.0 - min(abs(_hue(t.primary) - want_hue), 360 - abs(_hue(t.primary) - want_hue)) / 180
            if self.brief.kind == "app" and e.slug in ("linear.app", "notion", "vercel", "raycast", "posthog", "figma"):
                s += 0.7
            if self.brief.kind == "marketing" and e.slug in ("stripe", "apple", "airbnb", "shopify", "claude"):
                s += 0.7
            scored.append((s, e, t))
        scored.sort(key=lambda x: (-x[0], x[1].slug))
        out = []
        for s, e, t in scored[:n]:
            out.append({"slug": e.slug, "name": e.name, "summary": e.summary(), "is_dark": t.is_dark, "primary": t.primary, "canvas": t.canvas,
                        "font": t.font_display.split(",")[0].strip("'\""), "format": e.format})
        for k, t in self.extracted_tokens().items():
            out.insert(0, {"slug": "extracted", "name": f"Your reference ({k.split(':', 1)[1][:40]})", "summary": "tokens extracted from your reference",
                           "is_dark": t.is_dark, "primary": t.primary, "canvas": t.canvas, "font": t.font_display.split(",")[0], "format": "extracted"})
            break
        return out

    def base_tokens(self, slug: str | None = None) -> tuple[DesignTokens, CatalogueEntry | None]:
        slug = slug or self.brief.base_slug
        if slug == "extracted" or (slug is None and self.extracted_tokens()):
            toks = next(iter(self.extracted_tokens().values()), None)
            if toks is not None:
                return toks, None
        e = find(slug or "stripe") or find("stripe")
        return tokens_from_entry(e), e   # type: ignore[arg-type]

    def current_tokens(self, slug: str | None = None, theme: str | None = None) -> DesignTokens:
        base, _ = self.base_tokens(slug)
        typ = None
        tf = self.brief.mix.get("typography_from")
        if tf:
            typ, _ = self.base_tokens(tf)
        b = self.brief
        if theme:
            b = Brief.from_json(b.to_json()); b.theme = theme
        return resolve_tokens(b, base, typ)

    def preview_html(self, *, slug: str | None = None, theme: str | None = None, variance: int | None = None, density: int | None = None,
                     motion: int | None = None, kind: str | None = None) -> str:
        t = self.current_tokens(slug, theme)
        d = self.brief.dials
        k = kind or ("app" if self.brief.kind in ("app", "redesign") else "marketing")
        return render_preview(t, kind=k, variance=variance if variance is not None else int(d.get("variance", 5)),
                              density=density if density is not None else int(d.get("density", 5)),
                              motion=motion if motion is not None else int(d.get("motion", 3)), product=self.brief.product)

    # ---- finalize ----
    def compose(self) -> str:
        t = self.current_tokens()
        self.brief.tokens = t.as_dict()
        base, entry = self.base_tokens()
        notes = "\n".join(f"- {k.split(':', 1)[1]}: {v.get('summary', '')}" for k, v in self.brief.extraction.items() if not k.startswith("_") and v.get("summary"))
        return compose_design_md(self.brief, t, base_name=(entry.name if entry else None), base_body=(entry.body() if entry else None),
                                 extraction_notes=notes or None)

    def approve(self, out_dir: Path | None = None) -> dict:
        """Write DESIGN.md, design/brief.json and the approval preview into the repo (or out_dir); refine with the lead when asked."""
        b = self.brief
        draft = self.compose()
        info: dict = {"lead": None}
        text = draft
        if b.lead_refine and self.fleet is not None and "technical_manager" in getattr(self.fleet, "runtimes", {}):
            try:
                text, lead = asyncio.run(refine_with_lead(self.fleet.runtimes["technical_manager"], self.fleet.telemetry, b, draft, task_id=f"{b.id}-lead"))
                rejected = lead.pop("rejected_text", None)
                if rejected:
                    (self.root / "DESIGN.lead-rejected.md").write_text(rejected)
                    lead["rejected_path"] = str(self.root / "DESIGN.lead-rejected.md")
                info["lead"] = lead
            except Exception as e:  # noqa: BLE001
                info["lead"] = {"accepted": False, "problems": [str(e)[:200]]}
                text = draft
        probs = validate_design_md(text, palette=DesignTokens.from_dict(b.tokens).palette())
        if probs:
            text, info["fallback"] = draft, probs
            probs = validate_design_md(draft, palette=DesignTokens.from_dict(b.tokens).palette())
        target = out_dir or (Path(b.repo) if b.repo else self.root / "out")
        target.mkdir(parents=True, exist_ok=True)
        (target / "design").mkdir(exist_ok=True)
        b.outputs = {"design_md": str(target / "DESIGN.md"), "brief_json": str(target / "design" / "brief.json"),
                     "preview_html": str(target / "design" / "preview.html"), "validation": probs, **info}
        b.status, b.approved_at = "approved", time.time()
        (target / "DESIGN.md").write_text(text)
        (target / "design" / "brief.json").write_text(b.to_json())
        (target / "design" / "preview.html").write_text(self.preview_html())
        refs_dir = target / "design" / "references"
        if b.references.get("images"):
            refs_dir.mkdir(exist_ok=True)
            for name in b.references["images"]:
                src = self.root / "refs" / Path(name).name
                if src.exists():
                    (refs_dir / src.name).write_bytes(src.read_bytes())
        self.save()
        return b.outputs


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()[:60] or "ref"


def _hue(h: str) -> float:
    import colorsys
    r, g, b = (int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def _summary_of(md: str) -> str:
    m = re.search(r"^## Taste DNA\s*$(.*)", md, flags=re.M | re.S)
    block = (m.group(1) if m else md).strip()
    lines = [l.lstrip("#").strip("-* ").strip() for l in block.splitlines() if l.strip()]
    return " ".join(lines)[:400]
