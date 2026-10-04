"""Headless Chrome screenshots and DOM capture (design department evidence and reference extraction).

Uses the Google Chrome already installed on this machine (the same binary the PDF guide was built with); no
Playwright. Every capture runs in a throw-away profile with extensions disabled, so nothing from the user's browser
(cookies, logins, autofill) reaches the page, and nothing the page does persists. URLs are restricted to http(s) and
local files; file:// targets must live under an allowed root (the sandbox worktree or the design references dir).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium", "chromium-browser",
)
VIEWPORTS: dict[str, tuple[int, int]] = {"mobile": (390, 2400), "tablet": (834, 2400), "desktop": (1440, 2400)}


class ScreenshotError(RuntimeError):
    pass


def find_chrome() -> str | None:
    for c in CHROME_CANDIDATES:
        if c.startswith("/") and Path(c).exists():
            return c
        if not c.startswith("/") and shutil.which(c):
            return shutil.which(c)
    return None


def _target(target: str | Path, allowed_roots: tuple[Path, ...]) -> str:
    """http(s) URL unchanged; a local path becomes file:// only when it is inside an allowed root."""
    s = str(target)
    u = urlparse(s)
    if u.scheme in ("http", "https"):
        return s
    if u.scheme and u.scheme != "file":
        raise ScreenshotError(f"refusing scheme {u.scheme!r}")
    p = Path(u.path if u.scheme == "file" else s).resolve()
    if not p.exists():
        raise ScreenshotError(f"no such file {p}")
    if not any(p == r.resolve() or r.resolve() in p.parents for r in allowed_roots):
        raise ScreenshotError(f"{p} is outside the allowed roots")
    return p.as_uri()


@dataclass
class Shot:
    name: str
    path: Path
    width: int
    height: int


MIN_WINDOW_WIDTH = 500   # headless Chrome clamps --window-size below this; narrower local pages are framed in an iframe wrapper


def _wrapper(page: Path, width: int, height: int, *, copy_probe: bool = False) -> Path:
    """A temporary page beside `page` that frames it at exactly `width` px, so media queries and vw units see the real
    viewport. With copy_probe the wrapper copies the framed page's probe output into its own DOM for --dump-dom."""
    script = ""
    if copy_probe:
        # the framed page runs its probe after load (+400 ms, so deferred libraries are present): poll for it, up to ~3 s
        script = """<script>var f=document.getElementById('f');f.addEventListener('load',function(){var tries=0;var pre=document.createElement('pre');pre.id='__mix_probe';
var iv=setInterval(function(){tries++;var txt=null;try{var t=f.contentDocument.getElementById('__mix_probe');if(t)txt=t.textContent}catch(e){txt='{"error":"'+String(e).replace(/"/g,"'")+'"}'}
if(txt||tries>30){clearInterval(iv);pre.textContent=txt||'{"error":"no probe output in frame"}';document.body.appendChild(pre)}},100)});</script>"""
    html = (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;padding:0;background:#fff;overflow:hidden}}</style></head>'
            f'<body><iframe id="f" src="{page.name}" style="display:block;width:{width}px;height:{height}px;border:0"></iframe>{script}</body></html>')
    tmp = page.with_name(f".mixwrap-{os.getpid()}-{width}-{page.stem}.html")
    tmp.write_text(html, encoding="utf-8")
    return tmp


def _run(chrome: str, args: list[str], timeout: float, base_motion: bool = False) -> None:
    with tempfile.TemporaryDirectory(prefix="mix-chrome-") as prof:
        # screenshots force prefers-reduced-motion (passed by the caller) so pages show their final states (measured
        # 2026-10-03: a judge saw blank heroes because reveal animations had not fired at capture time); motion frames do not
        base = ["--virtual-time-budget=6000"] if not base_motion else []
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
               "--disable-sync", "--incognito", "--hide-scrollbars", "--mute-audio", f"--user-data-dir={prof}", *base, *args]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise ScreenshotError(f"chrome timed out after {timeout}s") from e
        if r.returncode != 0:
            raise ScreenshotError(f"chrome exited {r.returncode}: {r.stderr[-300:]}")


def capture(target: str | Path, out_png: Path, *, width: int = 1440, height: int = 2400,
            allowed_roots: tuple[Path, ...] = (), timeout: float = 60.0, chrome: str | None = None,
            scroll_y: int | None = None, motion: bool = False) -> Shot:
    """Screenshot. By default reduced motion is forced (final states). With motion=True and scroll_y the page is captured
    mid-scroll with animations running: a local copy gets a script that scrolls to scroll_y and waits ~1.5 s, so
    scroll-linked scenes (pinned heroes, rails, reveals) are visible to a judge."""
    chrome = chrome or find_chrome()
    if not chrome:
        raise ScreenshotError("no Chrome/Chromium binary found")
    out_png = Path(out_png); out_png.parent.mkdir(parents=True, exist_ok=True)
    url = _target(target, allowed_roots)
    wrapper = None
    frame_copy = None
    if (scroll_y or motion) and url.startswith("file://"):
        page = Path(urlparse(url).path)
        src = page.read_text(encoding="utf-8", errors="replace")
        # headless virtual time does not play rAF-driven tweens: finish entrance tweens (not scroll-scrubbed ones), mark
        # reveal targets visible, then scroll and let ScrollTrigger place its scenes for that offset
        inject = ("<script>window.addEventListener('load',function(){setTimeout(function(){var y=%d;"
                  "try{if(window.gsap){window.gsap.ticker.tick();window.gsap.globalTimeline.getChildren(true,true,true).forEach(function(t){"
                  "if(!t.scrollTrigger&&!(t.vars&&t.vars.repeat===-1)){t.progress(1)}});}}catch(e){}"
                  "document.querySelectorAll('.reveal,[data-text-effect],.pile,[data-reveal]').forEach(function(e){e.classList.add('is-visible')});"
                  "try{if(window.ScrollTrigger){window.ScrollTrigger.refresh(true)}}catch(e){}"
                  "var steps=Math.max(1,Math.round(y/150));for(var i=1;i<=steps;i++){var yy=Math.round(y*i/steps);"
                  "try{if(window.lenis&&window.lenis.scrollTo){window.lenis.scrollTo(yy,{immediate:true,force:true})}}catch(e){}"
                  "window.scrollTo(0,yy);document.documentElement.scrollTop=yy;window.dispatchEvent(new Event('scroll'));"
                  "try{if(window.ScrollTrigger){window.ScrollTrigger.update();window.gsap.ticker.tick();}}catch(e){}}"
                  "try{window.gsap.globalTimeline.getChildren(true,true,true).forEach(function(t){if(t.scrollTrigger&&!t.scrollTrigger.vars.scrub&&t.scrollTrigger.isActive!==undefined&&t.progress()>0){t.progress(1)}});}catch(e){}"
                  "document.querySelectorAll('.reveal,[data-text-effect],.pile,[data-reveal]').forEach(function(e){e.classList.add('is-visible')});"
                  "document.querySelectorAll('body *').forEach(function(e){var cs=getComputedStyle(e);if(cs.opacity==='0'&&e.getBoundingClientRect().top<innerHeight*1.2){e.style.opacity='1';if(cs.visibility==='hidden')e.style.visibility='visible'}});"
                  "},600);});</script>" % int(scroll_y or 0))
        low = src.lower(); i = low.rfind("</body>")
        frame_copy = page.with_name(f".mixframe-{os.getpid()}-{int(scroll_y or 0)}-{page.stem}.html")
        frame_copy.write_text((src[:i] + inject + src[i:]) if i >= 0 else src + inject, encoding="utf-8")
        url = frame_copy.as_uri()
    try:
        extra = ["--force-prefers-reduced-motion"] if not motion else ["--virtual-time-budget=4500"]
        if width < MIN_WINDOW_WIDTH and url.startswith("file://"):
            wrapper = _wrapper(Path(urlparse(url).path), width, height)
            url = wrapper.as_uri()
            _run(chrome, [f"--screenshot={out_png}", f"--window-size={MIN_WINDOW_WIDTH},{height}", "--allow-file-access-from-files", *extra, url], timeout, base_motion=motion)
            _crop_png(out_png, width)
        else:
            _run(chrome, [f"--screenshot={out_png}", f"--window-size={width},{height}", *extra, url], timeout, base_motion=motion)
    finally:
        for f in (wrapper, frame_copy):
            if f is not None:
                try:
                    f.unlink()
                except OSError:
                    pass
    if not out_png.exists() or out_png.stat().st_size == 0:
        raise ScreenshotError("chrome produced no screenshot")
    return Shot(name=out_png.stem, path=out_png, width=width, height=height)


def _crop_png(path: Path, width: int) -> None:
    """Crop a screenshot to `width` px from the left (Pillow when available; otherwise the wider frame is kept)."""
    try:
        from PIL import Image
    except ImportError:
        return
    with Image.open(path) as im:
        if im.width > width:
            im.crop((0, 0, width, im.height)).save(path)


def capture_viewports(target: str | Path, out_dir: Path, *, viewports: dict[str, tuple[int, int]] | None = None,
                      allowed_roots: tuple[Path, ...] = (), timeout: float = 60.0) -> list[Shot]:
    """The three viewports the auditor looks at: mobile, tablet, desktop (tall windows so the first screens are in frame)."""
    out_dir = Path(out_dir)
    shots = []
    for name, (w, h) in (viewports or VIEWPORTS).items():
        shots.append(capture(target, out_dir / f"{name}-{w}.png", width=w, height=h, allowed_roots=allowed_roots, timeout=timeout))
    return shots


def dump_dom(target: str | Path, *, allowed_roots: tuple[Path, ...] = (), timeout: float = 60.0, chrome: str | None = None,
             max_chars: int = 400_000) -> str:
    """Rendered DOM (after scripts ran) as HTML text, for token extraction alongside the screenshot."""
    chrome = chrome or find_chrome()
    if not chrome:
        raise ScreenshotError("no Chrome/Chromium binary found")
    url = _target(target, allowed_roots)
    with tempfile.TemporaryDirectory(prefix="mix-chrome-") as prof:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-sync", "--incognito",
               f"--user-data-dir={prof}", "--virtual-time-budget=4000", "--dump-dom", url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise ScreenshotError(f"chrome timed out after {timeout}s") from e
    if r.returncode != 0:
        raise ScreenshotError(f"chrome exited {r.returncode}: {r.stderr[-300:]}")
    return r.stdout[:max_chars]


# ---- layout probe ------------------------------------------------------------------------------------------------------
PROBE_JS = r"""
(function(){function run(){function sel(e){var s=e.tagName.toLowerCase();if(e.id)s+='#'+e.id;else if(e.className&&typeof e.className==='string'&&e.className.trim())s+='.'+e.className.trim().split(/\s+/).slice(0,2).join('.');return s}
var w=window.innerWidth,sw=document.documentElement.scrollWidth,all=[];
document.querySelectorAll('body *').forEach(function(e){if(e.id==='__mix_probe')return;var r=e.getBoundingClientRect();if(r.width>0&&r.height>0&&r.right>w+1)all.push(e)});
var leaf=all.filter(function(e){return !all.some(function(x){return x!==e&&e.contains(x)})});
var o=leaf.slice(0,12).map(function(e){var r=e.getBoundingClientRect();return {sel:sel(e),right:Math.round(r.right),width:Math.round(r.width)}});
var h1=document.querySelector('h1'),h1l=null;if(h1){var cs=getComputedStyle(h1),lh=parseFloat(cs.lineHeight);if(!isNaN(lh)&&lh>0)h1l=Math.round(h1.getBoundingClientRect().height/lh)}
var small=0;document.querySelectorAll('p,li,a,span,td,th,label,button,small').forEach(function(e){if(e.textContent.trim()&&e.getBoundingClientRect().width>0&&parseFloat(getComputedStyle(e).fontSize)<12)small++});
var bullets=0;document.querySelectorAll('ul,ol').forEach(function(l){var st=getComputedStyle(l).listStyleType;if(st!=='none'&&l.querySelector('li')&&l.closest('nav,.card,.feature,.grid,footer,header'))bullets++});
var anim=0,trans=0,bad=0;document.querySelectorAll('body *').forEach(function(e){var cs=getComputedStyle(e);if(cs.animationName&&cs.animationName!=='none')anim++;var tp=cs.transitionProperty||'';var td=parseFloat(cs.transitionDuration)||0;if(td>0&&tp!=='none'){trans++;if(/\ball\b|width|height|top|left|margin|padding/.test(tp))bad++}});
var reveal=document.querySelectorAll('.reveal,[data-reveal],[data-text-effect],[data-count],.pile').length;
var libs={gsap:!!window.gsap,scrollTrigger:!!window.ScrollTrigger,lenis:!!window.Lenis,vanta:!!window.VANTA,three:!!window.THREE};
var pinned=document.querySelectorAll('.pin-spacer').length;
var pre=document.createElement('pre');pre.id='__mix_probe';pre.textContent=JSON.stringify({innerWidth:w,scrollWidth:sw,overflow:o,h1Lines:h1l,smallText:small,decoratedLists:bullets,docHeight:document.documentElement.scrollHeight,animated:anim,transitions:trans,badTransitions:bad,revealTargets:reveal,libs:libs,pinned:pinned});document.body.appendChild(pre)}
if(document.readyState==='complete'){setTimeout(run,400)}else{window.addEventListener('load',function(){setTimeout(run,400)})}})();
"""


def layout_probe(page: Path, width: int, *, height: int = 1200, allowed_roots: tuple[Path, ...] = (), timeout: float = 60.0,
                 chrome: str | None = None) -> dict:
    """Render the page at `width` with a probe script injected into a temporary copy (same directory, so relative assets
    resolve) and return measured facts: scrollWidth vs innerWidth, the leaf elements that overflow the viewport (by
    selector), the hero headline's line count, text under 12px, decorated lists inside cards/nav. The copy is deleted."""
    import html as _html
    import json
    chrome = chrome or find_chrome()
    if not chrome:
        raise ScreenshotError("no Chrome/Chromium binary found")
    page = Path(page)
    src = page.read_text(encoding="utf-8", errors="replace")
    inject = f"<script>{PROBE_JS}</script>"
    low = src.lower()
    i = low.rfind("</body>")
    probed = (src[:i] + inject + src[i:]) if i >= 0 else src + inject
    tmp = page.with_name(f".mixprobe-{os.getpid()}-{page.stem}.html")
    wrapper = None
    try:
        tmp.write_text(probed, encoding="utf-8")
        extra: list[str] = []
        win = width
        if width < MIN_WINDOW_WIDTH:
            wrapper = _wrapper(tmp, width, height, copy_probe=True)
            url = _target(wrapper, allowed_roots)
            extra, win = ["--allow-file-access-from-files"], MIN_WINDOW_WIDTH
        else:
            url = _target(tmp, allowed_roots)
        with tempfile.TemporaryDirectory(prefix="mix-chrome-") as prof:
            cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-sync", "--incognito",
                   "--hide-scrollbars", f"--user-data-dir={prof}", f"--window-size={win},{height}", "--virtual-time-budget=4000", *extra, "--dump-dom", url]
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            except subprocess.TimeoutExpired as e:
                raise ScreenshotError(f"chrome timed out after {timeout}s") from e
        if r.returncode != 0:
            raise ScreenshotError(f"chrome exited {r.returncode}: {r.stderr[-300:]}")
        m = re.search(r'<pre id="__mix_probe">(.*?)</pre>', r.stdout, flags=re.S)
        if not m:
            raise ScreenshotError("probe produced no output (script blocked?)")
        return json.loads(_html.unescape(m.group(1)))
    finally:
        for f in (tmp, wrapper):
            if f is not None:
                try:
                    f.unlink()
                except OSError:
                    pass
