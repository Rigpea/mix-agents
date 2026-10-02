"""The DESIGN.md catalogue (VoltAgent/awesome-design-md, MIT, pinned in VENDORED.yaml): one directory per design
language with a DESIGN.md whose YAML front matter carries the tokens. The interview shows these as style candidates and
the brief writer starts from one of them. Previews are rendered locally from the tokens (Phase B)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

CATALOGUE_DIR = Path(__file__).resolve().parent / "catalogue"


def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return 0.5
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@dataclass(frozen=True)
class CatalogueEntry:
    slug: str
    name: str
    description: str
    path: Path
    colors: dict[str, str]
    typography: dict[str, dict]
    canvas: str | None
    primary: str | None
    is_dark: bool
    font_families: tuple[str, ...]
    sections: tuple[str, ...] = field(default_factory=tuple)
    format: str = "stitch"          # "stitch" (YAML front matter tokens) | "prose" (older numbered-section files)

    def body(self) -> str:
        text = self.path.read_text(encoding="utf-8")
        parts = text.split("---", 2)
        return parts[2].strip() if len(parts) == 3 else text

    def summary(self) -> str:
        from mix_agents.departments.design.tokens import tokens_from_entry
        t = tokens_from_entry(self)   # derived tokens, so prose-format files still show a canvas, accent and family
        fam = self.font_families[0] if self.font_families else t.font_display.split(",")[0].strip("'\"")
        return f"{self.name}: {'dark' if t.is_dark else 'light'} canvas {t.canvas}, accent {t.primary}, type {fam}"


def _parse_front_matter(block: str) -> dict:
    """Stitch front matter; some vendored files have an unquoted multi-sentence description that breaks YAML, so retry
    without the description line (the body still carries it)."""
    try:
        d = yaml.safe_load(block)
        return d if isinstance(d, dict) else {}
    except yaml.YAMLError:
        pass
    stripped = "\n".join(l for l in block.splitlines() if not l.startswith("description:"))
    try:
        d = yaml.safe_load(stripped)
        return d if isinstance(d, dict) else {}
    except yaml.YAMLError:
        return {}


def parse_design_md(path: Path) -> CatalogueEntry:
    text = path.read_text(encoding="utf-8")
    fm: dict = {}
    fmt = "prose"
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            fm = _parse_front_matter(parts[1])
            fmt = "stitch" if fm else "prose"
    colors = {str(k): str(v) for k, v in (fm.get("colors") or {}).items() if isinstance(v, (str, int))}
    if not colors:
        # older prose-format files (and front matter that failed to parse): hex values from the body, most frequent first
        counts: dict[str, int] = {}
        for h in re.findall(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", text):
            counts[h.lower()] = counts.get(h.lower(), 0) + 1
        colors = {f"body-{i + 1}": h for i, (h, _) in enumerate(sorted(counts.items(), key=lambda kv: -kv[1])[:24])}
        if colors:
            colors.setdefault("canvas", next(iter(colors.values())))
    if not fm.get("name"):
        m = re.search(r"^# (.+)$", text, flags=re.M)
        if m:
            fm["name"] = m.group(1).strip()
    typo = {str(k): (v if isinstance(v, dict) else {}) for k, v in (fm.get("typography") or {}).items()}
    canvas = next((colors[k] for k in ("canvas", "background", "surface", "bg") if k in colors), None)
    if canvas is None and colors:
        canvas = next(iter(colors.values()))
    primary = next((colors[k] for k in ("primary", "accent", "brand") if k in colors), None)
    fams: list[str] = []
    for v in typo.values():
        f = v.get("fontFamily") if isinstance(v, dict) else None
        if f:
            first = str(f).split(",")[0].strip().strip("'\"")
            if first and first not in fams:
                fams.append(first)
    sections = tuple(re.findall(r"^## (.+)$", text, flags=re.M))
    slug = path.parent.name
    return CatalogueEntry(slug=slug, name=str(fm.get("name") or slug), description=str(fm.get("description") or ""), path=path,
                          colors=colors, typography=typo, canvas=canvas, primary=primary,
                          is_dark=(_lum(canvas) < 0.4) if canvas else False, font_families=tuple(fams), sections=sections, format=fmt)


@lru_cache(maxsize=1)
def load_catalogue(root: Path | None = None) -> tuple[CatalogueEntry, ...]:
    root = root or CATALOGUE_DIR
    out = []
    for p in sorted(root.glob("*/DESIGN.md")):
        try:
            out.append(parse_design_md(p))
        except Exception:   # a malformed vendored file must not take the catalogue down
            continue
    return tuple(out)


def find(slug: str) -> CatalogueEntry | None:
    return next((e for e in load_catalogue() if e.slug == slug), None)
