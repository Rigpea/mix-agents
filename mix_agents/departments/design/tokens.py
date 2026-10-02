"""Design tokens: the small, fixed vocabulary the preview renderer, the brief writer and the auditor share.

A catalogue entry (DESIGN.md front matter) is mapped onto it by key heuristics with colour-science fallbacks, so the
74 vendored files and any extracted reference all become the same shape. Theme flips and dials are pure functions."""
from __future__ import annotations

import colorsys
import re
from dataclasses import asdict, dataclass, replace

HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _norm(h: str | None) -> str | None:
    if not h or not isinstance(h, str):
        return None
    h = h.strip()
    if not HEX.match(h):
        return None
    if len(h) == 4:
        h = "#" + "".join(c * 2 for c in h[1:])
    return h.lower()


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))   # type: ignore[return-value]


def _hex(r: float, g: float, b: float) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x * 255))) for x in (r, g, b))


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(h: str) -> float:
    """WCAG relative luminance (sRGB linearised)."""
    r, g, b = _rgb(h)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def saturation(h: str) -> float:
    r, g, b = _rgb(h)
    return colorsys.rgb_to_hls(r, g, b)[2]


def contrast(a: str, b: str) -> float:
    """WCAG 2 contrast ratio."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def mix(a: str, b: str, t: float) -> str:
    ra, ga, ba = _rgb(a); rb, gb, bb = _rgb(b)
    return _hex(ra + (rb - ra) * t, ga + (gb - ga) * t, ba + (bb - ba) * t)


@dataclass(frozen=True)
class DesignTokens:
    canvas: str = "#ffffff"
    surface: str = "#f6f7f9"
    ink: str = "#0b0b0c"
    ink_muted: str = "#5b616b"
    hairline: str = "#e3e6ea"
    primary: str = "#2a5bd7"
    on_primary: str = "#ffffff"
    success: str = "#1a7f4b"
    warning: str = "#b7791f"
    error: str = "#c0392b"
    font_display: str = "Georgia, 'Times New Roman', serif"
    font_body: str = "system-ui, -apple-system, 'Segoe UI', sans-serif"
    display_weight: int = 600
    display_tracking: str = "-0.02em"
    display_line_height: float = 1.05
    body_line_height: float = 1.55
    radius_sm: str = "6px"
    radius_md: str = "10px"
    radius_lg: str = "16px"
    radius_pill: str = "9999px"
    spacing_base: int = 8
    source: str = "default"

    @property
    def is_dark(self) -> bool:
        return luminance(self.canvas) < 0.25

    def palette(self) -> dict[str, str]:
        return {k: v for k, v in asdict(self).items() if isinstance(v, str) and HEX.match(v)}

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "DesignTokens":
        fields = cls.__dataclass_fields__
        clean = {k: v for k, v in d.items() if k in fields and v is not None}
        return cls(**clean)


_ROLE_KEYS: dict[str, tuple[str, ...]] = {
    "canvas": ("canvas", "background", "bg", "page", "surface-0"),
    "surface": ("surface", "surface-soft", "canvas-soft", "surface-card", "card", "surface-1", "surface-2", "panel"),
    "ink": ("ink", "text", "foreground", "body-strong", "on-canvas", "on-surface"),
    "ink_muted": ("ink-muted", "ink-mute", "muted", "mute", "body", "text-muted", "secondary", "ink-secondary", "ink-subtle"),
    "hairline": ("hairline", "border", "line", "hairline-soft", "divider", "stroke"),
    "primary": ("primary", "accent", "brand", "cta", "link"),
    "on_primary": ("on-primary", "on-accent", "on-brand"),
    "success": ("success", "semantic-success", "positive"),
    "warning": ("warning", "semantic-warning", "caution"),
    "error": ("error", "semantic-error", "danger", "negative"),
}


def _pick(colors: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for k in keys:
        v = _norm(colors.get(k))
        if v:
            return v
    for k in keys:      # prefix match ("primary-500", "ink-deep") as a second pass
        for ck, cv in colors.items():
            if ck.startswith(k + "-") and _norm(cv):
                return _norm(cv)
    return None


_GENERIC = ("serif", "sans-serif", "monospace", "system-ui", "cursive", "fantasy", "ui-sans-serif", "ui-serif", "ui-monospace")


def with_fallback(family: str) -> str:
    """A font stack always ends in a generic family so an uninstalled brand font never falls back to the browser default."""
    fam = family.strip().rstrip(",")
    parts = [x.strip().strip("'\"").lower() for x in fam.split(",")]
    if any(x in _GENERIC for x in parts):
        return fam
    looks_serif = any(w in fam.lower() for w in ("serif", "times", "georgia", "garamond", "didot", "playfair", "tiempos"))
    return f"{fam}, {'Georgia, serif' if looks_serif and 'sans' not in fam.lower() else 'system-ui, -apple-system, sans-serif'}"


def _font(typo: dict, keys: tuple[str, ...]) -> str | None:
    for k in keys:
        f = (typo.get(k) or {}).get("fontFamily") if isinstance(typo.get(k), dict) else None
        if f:
            return str(f)
    for v in typo.values():
        if isinstance(v, dict) and v.get("fontFamily"):
            return str(v["fontFamily"])
    return None


def tokens_from_entry(entry) -> DesignTokens:
    """Catalogue entry (or anything with .colors / .typography / .slug) -> tokens. Never raises on odd files."""
    colors = {k: v for k, v in (entry.colors or {}).items() if _norm(v)}
    typo = entry.typography or {}
    vals = sorted({_norm(v) for v in colors.values() if _norm(v)}, key=luminance)
    d = DesignTokens()
    canvas = _pick(colors, _ROLE_KEYS["canvas"])
    if not canvas and vals:
        # prose files: among the most frequent colours, the one nearest an extreme (a canvas is near-white or near-black)
        top = [_norm(colors[k]) for k in list(colors)[:6] if _norm(colors[k])]
        canvas = max(top or vals, key=lambda v: abs(luminance(v) - 0.5))
    canvas = canvas or d.canvas
    dark = luminance(canvas) < 0.25
    ink = _pick(colors, _ROLE_KEYS["ink"])
    if not ink or contrast(ink, canvas) < 3.0:
        cands = [v for v in vals if contrast(v, canvas) >= 4.5]
        ink = (max(cands, key=lambda v: contrast(v, canvas)) if cands else ("#f5f5f5" if dark else "#111111"))
    primary = _pick(colors, _ROLE_KEYS["primary"])
    if not primary or primary in (canvas, ink):
        sat = [v for v in vals if saturation(v) > 0.35 and contrast(v, canvas) >= 2.0]
        primary = max(sat, key=saturation) if sat else ink
    on_primary = _pick(colors, _ROLE_KEYS["on_primary"])
    if not on_primary or contrast(on_primary, primary) < 3.0:
        on_primary = "#ffffff" if luminance(primary) < 0.4 else "#111111"
    surface = _pick(colors, _ROLE_KEYS["surface"]) or mix(canvas, ink, 0.06 if dark else 0.04)
    hairline = _pick(colors, _ROLE_KEYS["hairline"]) or mix(canvas, ink, 0.18 if dark else 0.12)
    ink_muted = _pick(colors, _ROLE_KEYS["ink_muted"]) or mix(ink, canvas, 0.4)
    if contrast(ink_muted, canvas) < 3.0:
        ink_muted = mix(ink, canvas, 0.35)
    display = with_fallback(_font(typo, ("display-xl", "display-lg", "display-xxl", "display-md", "display", "headline", "heading-lg", "title-md")) or d.font_display)
    body = with_fallback(_font(typo, ("body-md", "body-lg", "body-sm", "body", "lead")) or display)
    dtyp = next((typo[k] for k in ("display-xl", "display-lg", "display-xxl", "display", "headline") if isinstance(typo.get(k), dict)), {})
    try:
        weight = int(dtyp.get("fontWeight", 600))
    except (TypeError, ValueError):
        weight = 600
    tracking = str(dtyp.get("letterSpacing") or "-0.02em")
    try:
        lh = float(dtyp.get("lineHeight", 1.05))
        lh = lh if lh < 3 else 1.05
    except (TypeError, ValueError):
        lh = 1.05
    rounded = getattr(entry, "rounded", None) or {}
    return DesignTokens(canvas=canvas, surface=surface, ink=ink, ink_muted=ink_muted, hairline=hairline, primary=primary,
                        on_primary=on_primary, success=_pick(colors, _ROLE_KEYS["success"]) or d.success,
                        warning=_pick(colors, _ROLE_KEYS["warning"]) or d.warning, error=_pick(colors, _ROLE_KEYS["error"]) or d.error,
                        font_display=display, font_body=body, display_weight=weight, display_tracking=tracking, display_line_height=lh,
                        radius_sm=str(rounded.get("sm") or d.radius_sm), radius_md=str(rounded.get("md") or d.radius_md),
                        radius_lg=str(rounded.get("lg") or d.radius_lg), radius_pill=str(rounded.get("pill") or d.radius_pill),
                        source=getattr(entry, "slug", "entry"))


def apply_theme(t: DesignTokens, theme: str) -> DesignTokens:
    """'light' | 'dark' | 'auto' (keep). Flipping derives the counterpart surfaces; the accent stays."""
    if theme not in ("light", "dark") or (theme == "dark") == t.is_dark:
        return t
    if theme == "dark":
        canvas = mix(t.ink, "#000000", 0.6) if luminance(t.ink) < 0.3 else "#0e0f12"
        ink = "#f4f5f7"
    else:
        canvas = "#ffffff"
        ink = mix(t.canvas, "#000000", 0.7) if luminance(t.canvas) < 0.2 else "#111318"
    primary = t.primary
    if contrast(primary, canvas) < 2.5:    # accent invisible on the new canvas: pull it toward the ink
        primary = mix(primary, ink, 0.45)
    on_primary = "#ffffff" if luminance(primary) < 0.4 else "#111111"
    dark = theme == "dark"
    return replace(t, canvas=canvas, ink=ink, surface=mix(canvas, ink, 0.07 if dark else 0.04), hairline=mix(canvas, ink, 0.2 if dark else 0.12),
                   ink_muted=mix(ink, canvas, 0.4), primary=primary, on_primary=on_primary)


def apply_overrides(t: DesignTokens, overrides: dict | None) -> DesignTokens:
    """Brand constraints from the interview (fixed colours, fonts) win over the catalogue base."""
    if not overrides:
        return t
    clean = {}
    for k, v in overrides.items():
        if k not in DesignTokens.__dataclass_fields__ or v in (None, ""):
            continue
        if k in t.palette():
            v = _norm(str(v))
            if not v:
                continue
        clean[k] = v
    return replace(t, **clean) if clean else t
