"""Local preview renderer: tokens + dials -> a complete standalone HTML page (no network, no model).

Used by the interview to show every catalogue candidate and every dial as a live sample, and by the brief to render the
approval page. Two page kinds: `marketing` (nav, hero, features, proof, CTA, footer) and `app` (sidebar shell, stat
cards, table, form). Both end with a component sheet so buttons, inputs, badges and cards are visible in every sample.

Dials (1-10): DESIGN_VARIANCE picks the hero architecture (centred cinematic / editorial split / artistic asymmetry),
VISUAL_DENSITY scales spacing and grid columns, MOTION_INTENSITY adds entrance and hover motion (always behind
prefers-reduced-motion)."""
from __future__ import annotations

from html import escape

from mix_agents.departments.design.tokens import DesignTokens, mix

COPY = {
    "eyebrow": "Launching this quarter",
    "h1": ["Infrastructure for teams that ship every day", "Plan the work. See the work. Finish the work.",
           "A calmer way to run a growing product"],
    "sub": "Built for operators who want fewer tools, clearer numbers and no surprises at the end of the month.",
    "cta": "Start for free", "cta2": "Read the docs",
    "features": [("Measured, not guessed", "Every number on the page is computed from your data at render time."),
                 ("One accent, used sparingly", "Colour marks the action you should take next, nothing else."),
                 ("Fast on a small laptop", "Readable at 390px wide; no horizontal scroll, ever."),
                 ("Works with your stack", "Plain HTML, CSS and JavaScript. Bring your own framework later.")],
    "proof": [("47.2%", "less time in status meetings"), ("3,184", "teams on the platform"), ("12 ms", "median page response")],
}


def _density(d: int) -> tuple[float, int]:
    """spacing multiplier and feature-grid columns."""
    d = max(1, min(10, int(d)))
    return (1.6 - (d - 1) * 0.09, 2 if d <= 3 else 3 if d <= 7 else 4)


def _css(t: DesignTokens, variance: int, density: int, motion: int) -> str:
    sp, cols = _density(density)
    base = t.spacing_base
    section = int(base * 12 * sp)
    accent_soft = mix(t.primary, t.canvas, 0.85)
    shadow = f"0 1px 2px {mix(t.ink, t.canvas, 0.85)}, 0 12px 32px -12px {mix(t.primary, t.ink, 0.5)}55" if not t.is_dark else \
             f"0 1px 0 {mix(t.canvas, t.ink, 0.12)} inset, 0 20px 40px -24px #000000aa"
    motion_css = ""
    if motion >= 4:
        motion_css += """
.reveal{opacity:0;transform:translateY(14px);animation:rise .7s cubic-bezier(.2,.7,.2,1) forwards}
.reveal:nth-child(2){animation-delay:.08s}.reveal:nth-child(3){animation-delay:.16s}.reveal:nth-child(4){animation-delay:.24s}
@keyframes rise{to{opacity:1;transform:none}}
.btn,.card,.feature{transition:transform .22s ease,background-color .22s ease,border-color .22s ease,box-shadow .22s ease}
.btn:hover{transform:translateY(-1px)}.btn:active{transform:translateY(1px) scale(.985)}"""
    if motion >= 8:
        motion_css += """
.card:hover,.feature:hover{transform:translateY(-3px)}
.orb{animation:drift 14s ease-in-out infinite alternate}@keyframes drift{from{transform:translate3d(0,0,0)}to{transform:translate3d(6%,-4%,0) scale(1.08)}}"""
    motion_css += "\n@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}.reveal{opacity:1;transform:none}}"
    return f"""
:root{{--canvas:{t.canvas};--surface:{t.surface};--ink:{t.ink};--muted:{t.ink_muted};--line:{t.hairline};--primary:{t.primary};
--on-primary:{t.on_primary};--accent-soft:{accent_soft};--success:{t.success};--warning:{t.warning};--error:{t.error};
--r-sm:{t.radius_sm};--r-md:{t.radius_md};--r-lg:{t.radius_lg};--r-pill:{t.radius_pill};--sp:{base}px;--section:{section}px;--shadow:{shadow}}}
*{{box-sizing:border-box}}html{{color-scheme:{'dark' if t.is_dark else 'light'}}}
body{{margin:0;background:var(--canvas);color:var(--ink);font-family:{t.font_body};line-height:{t.body_line_height};-webkit-font-smoothing:antialiased;overflow-x:hidden}}
a{{color:inherit}}img{{max-width:100%}}
.wrap{{width:min(1200px,calc(100% - 2*clamp(16px,4vw,48px)));margin-inline:auto}}
h1,h2,h3{{font-family:{t.font_display};font-weight:{t.display_weight};letter-spacing:{t.display_tracking};line-height:{t.display_line_height};margin:0;text-wrap:balance}}
h1{{font-size:clamp(2.4rem,5.4vw,5rem);max-width:22ch}}h2{{font-size:clamp(1.6rem,3vw,2.6rem)}}h3{{font-size:1.15rem;letter-spacing:-0.01em}}
p{{margin:0}}.lede{{color:var(--muted);font-size:clamp(1.05rem,1.4vw,1.3rem);max-width:60ch;line-height:1.5}}
.skip{{position:absolute;left:-999px;top:0;background:var(--primary);color:var(--on-primary);padding:8px 12px}}.skip:focus{{left:12px;top:12px;z-index:9}}
nav{{display:flex;align-items:center;justify-content:space-between;padding:calc(var(--sp)*2.5) 0;gap:24px}}
.brand{{font-family:{t.font_display};font-weight:700;letter-spacing:-0.02em;display:flex;align-items:center;gap:10px}}
.brand i{{width:22px;height:22px;border-radius:7px;background:var(--primary);display:inline-block}}
nav ul{{display:flex;gap:28px;list-style:none;margin:0;padding:0;color:var(--muted)}}nav ul a{{text-decoration:none}}nav ul a[aria-current]{{color:var(--ink)}}
.btn{{display:inline-flex;align-items:center;gap:8px;padding:12px 20px;border-radius:var(--r-pill);border:1px solid transparent;font:inherit;font-weight:600;text-decoration:none;cursor:pointer;touch-action:manipulation}}
.btn-primary{{background:var(--primary);color:var(--on-primary)}}.btn-secondary{{background:transparent;color:var(--ink);border-color:var(--line)}}
.btn-ghost{{background:transparent;color:var(--primary);padding-inline:8px}}.btn:focus-visible,a:focus-visible,input:focus-visible{{outline:2px solid var(--primary);outline-offset:3px}}
.hero{{padding:calc(var(--section)*0.9) 0 var(--section);position:relative}}
.hero .eyebrow{{color:var(--primary);font-weight:600;font-size:.9rem;letter-spacing:.02em;margin-bottom:18px}}
.hero .ctas{{display:flex;gap:12px;flex-wrap:wrap;margin-top:32px}}
.hero.center{{text-align:center}}.hero.center h1,.hero.center .lede{{margin-inline:auto}}.hero.center .ctas{{justify-content:center}}
.hero.split{{display:grid;grid-template-columns:1.1fr .9fr;gap:48px;align-items:center}}
.hero.asym{{display:grid;grid-template-columns:7fr 5fr;gap:24px;align-items:end}}.hero.asym .visual{{transform:translateY(48px) rotate(-2deg)}}
.visual{{aspect-ratio:4/3;border-radius:var(--r-lg);background:linear-gradient(135deg,var(--accent-soft),var(--surface) 55%,{mix(t.primary, t.surface, 0.6)});border:1px solid var(--line);box-shadow:var(--shadow);position:relative;overflow:hidden}}
.visual::after{{content:"";position:absolute;inset:14% 10% auto 10%;height:52%;border-radius:var(--r-md);background:var(--canvas);border:1px solid var(--line);opacity:.9}}
.orb{{position:absolute;inset:auto -10% -40% auto;width:60vw;max-width:720px;aspect-ratio:1;border-radius:50%;background:radial-gradient(closest-side,{mix(t.primary, t.canvas, 0.7)},transparent 70%);pointer-events:none;z-index:-1}}
section{{padding:var(--section) 0}}section.tight{{padding:calc(var(--section)*.6) 0}}
.grid{{display:grid;grid-template-columns:repeat({cols},minmax(0,1fr));gap:calc(var(--sp)*{2.5 * sp:.1f})}}
.feature{{padding:calc(var(--sp)*{3.5 * sp:.1f});border-radius:var(--r-lg);background:var(--surface);border:1px solid var(--line)}}
.feature .ic{{width:36px;height:36px;border-radius:var(--r-md);background:var(--accent-soft);color:var(--primary);display:grid;place-items:center;font-weight:700;margin-bottom:18px}}
.feature p{{color:var(--muted);margin-top:8px}}
.proof{{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;border-block:1px solid var(--line);padding:calc(var(--sp)*5) 0}}
.proof b{{font-family:{t.font_display};font-size:clamp(2rem,4vw,3.2rem);font-variant-numeric:tabular-nums;letter-spacing:-0.03em;display:block}}
.proof span{{color:var(--muted)}}
.cta-band{{background:var(--ink);color:var(--canvas);border-radius:var(--r-lg);padding:calc(var(--sp)*8) calc(var(--sp)*6);display:flex;justify-content:space-between;align-items:center;gap:32px;flex-wrap:wrap}}
.cta-band h2{{max-width:18ch}}.cta-band .btn-primary{{background:var(--canvas);color:var(--ink)}}
footer{{padding:calc(var(--sp)*6) 0;color:var(--muted);font-size:.92rem;display:flex;justify-content:space-between;flex-wrap:wrap;gap:16px;border-top:1px solid var(--line)}}
footer ul{{display:flex;gap:20px;list-style:none;margin:0;padding:0}}
.sheet{{border-top:1px dashed var(--line);padding:calc(var(--sp)*6) 0}}.sheet h2{{font-size:1rem;color:var(--muted);letter-spacing:.04em;text-transform:uppercase;margin-bottom:24px}}
.row{{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin-bottom:22px}}
.field{{display:grid;gap:6px;max-width:320px}}.field label{{font-size:.9rem;font-weight:600}}
input{{font:inherit;padding:11px 14px;border-radius:var(--r-sm);border:1px solid var(--line);background:var(--canvas);color:var(--ink);width:100%}}
input::placeholder{{color:var(--muted)}}.hint{{color:var(--muted);font-size:.85rem}}.err{{color:var(--error);font-size:.85rem}}
.badge{{display:inline-block;padding:3px 10px;border-radius:var(--r-pill);font-size:.8rem;font-weight:600;background:var(--accent-soft);color:var(--primary)}}
.badge.ok{{background:{mix(t.success, t.canvas, 0.85)};color:var(--success)}}.badge.warn{{background:{mix(t.warning, t.canvas, 0.85)};color:var(--warning)}}.badge.bad{{background:{mix(t.error, t.canvas, 0.85)};color:var(--error)}}
.card{{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-lg);padding:22px;max-width:360px;box-shadow:var(--shadow)}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}th,td{{text-align:left;padding:12px 14px;border-bottom:1px solid var(--line)}}th{{color:var(--muted);font-weight:600;font-size:.85rem}}td.num{{text-align:right}}
.shell{{display:grid;grid-template-columns:240px 1fr;min-height:40vh;border:1px solid var(--line);border-radius:var(--r-lg);overflow:hidden}}
.side{{background:var(--surface);border-right:1px solid var(--line);padding:20px;display:grid;align-content:start;gap:6px}}
.side a{{padding:9px 12px;border-radius:var(--r-md);text-decoration:none;color:var(--muted)}}.side a[aria-current]{{background:var(--accent-soft);color:var(--primary);font-weight:600}}
.main{{padding:28px;display:grid;gap:24px;align-content:start}}.stats{{display:grid;grid-template-columns:repeat({min(cols, 3)},1fr);gap:16px}}
.stat{{padding:18px;border:1px solid var(--line);border-radius:var(--r-lg);background:var(--canvas)}}.stat b{{display:block;font-size:1.8rem;letter-spacing:-0.02em;font-variant-numeric:tabular-nums}}.stat span{{color:var(--muted);font-size:.9rem}}
@media (max-width:900px){{.hero.split,.hero.asym{{grid-template-columns:1fr}}.hero.asym .visual{{transform:none}}.grid{{grid-template-columns:1fr 1fr}}.proof{{grid-template-columns:1fr}}.shell{{grid-template-columns:1fr}}.side{{display:none}}}}
@media (max-width:600px){{.grid{{grid-template-columns:1fr}}nav ul{{display:none}}.stats{{grid-template-columns:1fr}}}}
{motion_css}
"""


def _sheet() -> str:
    return """<section class="sheet wrap" aria-label="Component sheet"><h2>Component sheet</h2>
<div class="row"><button class="btn btn-primary">Save API Key</button><button class="btn btn-secondary">Cancel</button><button class="btn btn-ghost">Learn more</button>
<span class="badge">New</span><span class="badge ok">Healthy</span><span class="badge warn">Degraded</span><span class="badge bad">Failing</span></div>
<div class="row"><div class="field"><label for="em">Work email</label><input id="em" type="email" name="email" autocomplete="email" spellcheck="false" placeholder="name@company.com…"><span class="hint">We never share it.</span></div>
<div class="field"><label for="pw">Project name</label><input id="pw" type="text" name="project" autocomplete="off" placeholder="Northwind…" aria-invalid="true"><span class="err">Name is already taken. Try “Northwind 2”.</span></div></div>
<div class="row"><div class="card"><h3>Usage this month</h3><p class="hint">Updated 4 minutes ago</p><p style="margin-top:12px;font-size:1.6rem;font-variant-numeric:tabular-nums"><b>$1,284.20</b></p><p class="hint">+8.3% vs last month</p></div>
<table aria-label="Recent deployments"><thead><tr><th>Deployment</th><th>Region</th><th>Status</th><th class="num">Duration</th></tr></thead>
<tbody><tr><td>api-gateway 2.14.1</td><td>us-east-1</td><td><span class="badge ok">Live</span></td><td class="num">42 s</td></tr>
<tr><td>web 7.3.0</td><td>eu-west-2</td><td><span class="badge warn">Rolling</span></td><td class="num">1 m 18 s</td></tr>
<tr><td>worker 1.9.4</td><td>ap-south-1</td><td><span class="badge bad">Failed</span></td><td class="num">17 s</td></tr></tbody></table></div></section>"""


def _marketing(variance: int, product: str, n_features: int = 4) -> str:
    v = max(1, min(10, int(variance)))
    cls, h1 = ("center", COPY["h1"][0]) if v <= 3 else ("split", COPY["h1"][1]) if v <= 7 else ("asym", COPY["h1"][2])
    visual = "" if cls == "center" else '<div class="visual reveal" role="img" aria-label="Product screenshot placeholder"></div>'
    orb = '<div class="orb" aria-hidden="true"></div>' if v >= 6 else ""
    feats = "".join(f'<article class="feature reveal"><div class="ic" aria-hidden="true">{i + 1}</div><h3>{escape(t)}</h3><p>{escape(d)}</p></article>'
                    for i, (t, d) in enumerate(COPY["features"][:n_features]))
    proof = "".join(f"<div><b>{escape(n)}</b><span>{escape(l)}</span></div>" for n, l in COPY["proof"])
    return f"""<a class="skip" href="#main">Skip to content</a>
<header class="wrap"><nav aria-label="Primary"><span class="brand"><i aria-hidden="true"></i>{escape(product)}</span>
<ul><li><a href="#" aria-current="page">Product</a></li><li><a href="#">Pricing</a></li><li><a href="#">Docs</a></li><li><a href="#">Changelog</a></li></ul>
<a class="btn btn-secondary" href="#">Sign in</a></nav></header>
<main id="main"><section class="hero {cls} wrap">{orb}<div class="reveal"><p class="eyebrow">{escape(COPY['eyebrow'])}</p><h1>{escape(h1)}</h1>
<p class="lede" style="margin-top:20px">{escape(COPY['sub'])}</p><div class="ctas"><a class="btn btn-primary" href="#">{escape(COPY['cta'])}</a><a class="btn btn-ghost" href="#">{escape(COPY['cta2'])} →</a></div></div>{visual}</section>
<section class="wrap"><h2 style="max-width:24ch;margin-bottom:36px">Everything on one calm page</h2><div class="grid">{feats}</div></section>
<section class="tight wrap"><div class="proof">{proof}</div></section>
<section class="wrap"><div class="cta-band"><h2>Ready when your team is</h2><a class="btn btn-primary" href="#">Create a workspace</a></div></section>
{_sheet()}</main>
<footer class="wrap"><span>© 2026 {escape(product)}</span><ul><li><a href="#">Privacy</a></li><li><a href="#">Terms</a></li><li><a href="#">Status</a></li></ul></footer>"""


def _app(product: str) -> str:
    return f"""<a class="skip" href="#main">Skip to content</a>
<header class="wrap"><nav aria-label="Primary"><span class="brand"><i aria-hidden="true"></i>{escape(product)}</span>
<ul><li><a href="#" aria-current="page">Overview</a></li><li><a href="#">Deployments</a></li><li><a href="#">Usage</a></li><li><a href="#">Settings</a></li></ul>
<a class="btn btn-primary" href="#">New project</a></nav></header>
<main id="main" class="wrap" style="padding-bottom:var(--section)"><div class="shell"><aside class="side" aria-label="Sections"><a href="#" aria-current="page">Overview</a><a href="#">Deployments</a><a href="#">Logs</a><a href="#">Usage</a><a href="#">Members</a><a href="#">Billing</a></aside>
<div class="main"><div><h2>Northwind production</h2><p class="hint">3 regions · last deploy 42 s ago</p></div>
<div class="stats"><div class="stat reveal"><b>99.97%</b><span>uptime, 30 days</span></div><div class="stat reveal"><b>12 ms</b><span>median response</span></div><div class="stat reveal"><b>3,184</b><span>requests per minute</span></div></div>
<table aria-label="Recent deployments"><thead><tr><th>Deployment</th><th>Region</th><th>Status</th><th class="num">Duration</th></tr></thead>
<tbody><tr><td>api-gateway 2.14.1</td><td>us-east-1</td><td><span class="badge ok">Live</span></td><td class="num">42 s</td></tr>
<tr><td>web 7.3.0</td><td>eu-west-2</td><td><span class="badge warn">Rolling</span></td><td class="num">1 m 18 s</td></tr>
<tr><td>worker 1.9.4</td><td>ap-south-1</td><td><span class="badge bad">Failed</span></td><td class="num">17 s</td></tr></tbody></table>
<div class="row"><div class="field"><label for="dn">Domain</label><input id="dn" type="url" name="domain" autocomplete="url" placeholder="https://app.northwind.com…"><span class="hint">DNS verification takes about a minute.</span></div><button class="btn btn-primary">Add domain</button></div>
</div></div>{_sheet()}</main>
<footer class="wrap"><span>© 2026 {escape(product)}</span><ul><li><a href="#">Privacy</a></li><li><a href="#">Terms</a></li><li><a href="#">Status</a></li></ul></footer>"""


def render_preview(tokens: DesignTokens, *, kind: str = "marketing", variance: int = 5, density: int = 5, motion: int = 3,
                   product: str = "Northwind", title: str | None = None) -> str:
    _, cols = _density(density)
    body = _app(product) if kind == "app" else _marketing(variance, product, n_features=3 if cols == 3 else 4)   # gapless grid
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title or f'{product} preview')}</title><meta name="description" content="Design preview rendered from tokens ({escape(tokens.source)})">
<meta name="theme-color" content="{tokens.canvas}"><style>{_css(tokens, variance, density, motion)}</style></head><body>{body}</body></html>"""
