"""Haikei-style generative SVG assets, deterministic by seed, in the brief's colours: blobs, layered waves, blurry
gradients, circle and blob scatters, low-poly grids. Haikei (haikei.app) has no API, so the generators are our own; the
output is plain SVG that a page inlines or references, so the auditor's token check still applies to the colours used."""
from __future__ import annotations

import math
import random
from xml.sax.saxutils import escape

KINDS = ("blob", "waves", "blurry-gradient", "circle-scatter", "blob-scatter", "low-poly")


def _blob_path(cx: float, cy: float, r: float, rng: random.Random, points: int = 7, wobble: float = 0.35) -> str:
    """Smooth closed blob: points on a jittered circle joined by a Catmull-Rom spline converted to cubic Beziers."""
    pts = []
    for i in range(points):
        a = 2 * math.pi * i / points
        rr = r * (1 + rng.uniform(-wobble, wobble))
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    n = len(pts)
    d = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d.append(f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}")
    return " ".join(d) + "Z"


def _wave_path(w: float, y: float, amp: float, rng: random.Random, segments: int = 5, bottom: float | None = None) -> str:
    xs = [w * i / segments for i in range(segments + 1)]
    ys = [y + rng.uniform(-amp, amp) for _ in xs]
    d = [f"M0,{ys[0]:.1f}"]
    for i in range(segments):
        x0, x1 = xs[i], xs[i + 1]
        mx = (x0 + x1) / 2
        d.append(f"C{mx:.1f},{ys[i]:.1f} {mx:.1f},{ys[i + 1]:.1f} {x1:.1f},{ys[i + 1]:.1f}")
    b = bottom if bottom is not None else y + amp * 4
    d.append(f"L{w:.1f},{b:.1f} L0,{b:.1f}Z")
    return " ".join(d)


def make_svg(kind: str, colors: list[str], *, width: int = 1440, height: int = 600, seed: int = 1, background: str | None = None,
             count: int = 5, opacity: float = 1.0) -> str:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if not colors:
        raise ValueError("at least one colour")
    rng = random.Random(seed)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-hidden="true">']
    defs: list[str] = []
    body: list[str] = []
    if background:
        body.append(f'<rect width="{width}" height="{height}" fill="{escape(background)}"/>')
    if kind == "blob":
        for i in range(max(1, count)):
            c = colors[i % len(colors)]
            cx, cy = rng.uniform(width * 0.25, width * 0.75), rng.uniform(height * 0.3, height * 0.7)
            r = min(width, height) * rng.uniform(0.18, 0.32)
            defs.append(f'<radialGradient id="g{i}" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="#ffffff" stop-opacity=".55"/>'
                        f'<stop offset=".35" stop-color="{c}"/><stop offset="1" stop-color="{c}" stop-opacity=".85"/></radialGradient>')
            body.append(f'<path d="{_blob_path(cx, cy, r, rng)}" fill="url(#g{i})" opacity="{opacity}"/>')
    elif kind == "waves":
        layers = max(2, min(count, 6))
        for i in range(layers):
            c = colors[i % len(colors)]
            y = height * (0.35 + 0.5 * i / layers)
            body.append(f'<path d="{_wave_path(width, y, height * 0.08, rng, segments=4 + i % 3, bottom=height)}" fill="{c}" opacity="{min(1.0, opacity * (0.55 + 0.45 * i / max(1, layers - 1))):.2f}"/>')
    elif kind == "blurry-gradient":
        defs.append('<filter id="blur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="90"/></filter>')
        for i in range(max(2, count)):
            c = colors[i % len(colors)]
            body.append(f'<ellipse cx="{rng.uniform(0, width):.0f}" cy="{rng.uniform(0, height):.0f}" rx="{width * rng.uniform(0.18, 0.35):.0f}" '
                        f'ry="{height * rng.uniform(0.25, 0.5):.0f}" fill="{c}" opacity="{0.8 * opacity:.2f}" filter="url(#blur)"/>')
    elif kind == "circle-scatter":
        for i in range(max(3, count * 6)):
            c = colors[i % len(colors)]
            body.append(f'<circle cx="{rng.uniform(0, width):.0f}" cy="{rng.uniform(0, height):.0f}" r="{rng.uniform(4, min(width, height) * 0.06):.0f}" fill="{c}" opacity="{rng.uniform(0.35, 0.9) * opacity:.2f}"/>')
    elif kind == "blob-scatter":
        for i in range(max(3, count * 3)):
            c = colors[i % len(colors)]
            body.append(f'<path d="{_blob_path(rng.uniform(0, width), rng.uniform(0, height), rng.uniform(20, min(width, height) * 0.12), rng, points=6)}" fill="{c}" opacity="{rng.uniform(0.4, 0.9) * opacity:.2f}"/>')
    elif kind == "low-poly":
        cols, rows = max(4, count * 2), max(3, count)
        cw, rh = width / cols, height / rows
        grid = [[(c * cw + (rng.uniform(-0.35, 0.35) * cw if 0 < c < cols else 0), r * rh + (rng.uniform(-0.35, 0.35) * rh if 0 < r < rows else 0))
                 for c in range(cols + 1)] for r in range(rows + 1)]
        for r in range(rows):
            for c in range(cols):
                a, b, d_, e = grid[r][c], grid[r][c + 1], grid[r + 1][c], grid[r + 1][c + 1]
                for tri in ((a, b, d_), (b, e, d_)):
                    col = colors[rng.randrange(len(colors))]
                    body.append(f'<polygon points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in tri)}" fill="{col}" opacity="{rng.uniform(0.6, 1.0) * opacity:.2f}"/>')
    if defs:
        parts.append("<defs>" + "".join(defs) + "</defs>")
    parts += body
    parts.append("</svg>")
    return "\n".join(parts)
