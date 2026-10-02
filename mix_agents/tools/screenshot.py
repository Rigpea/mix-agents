"""Headless Chrome screenshots and DOM capture (design department evidence and reference extraction).

Uses the Google Chrome already installed on this machine (the same binary the PDF guide was built with); no
Playwright. Every capture runs in a throw-away profile with extensions disabled, so nothing from the user's browser
(cookies, logins, autofill) reaches the page, and nothing the page does persists. URLs are restricted to http(s) and
local files; file:// targets must live under an allowed root (the sandbox worktree or the design references dir).
"""
from __future__ import annotations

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


def _run(chrome: str, args: list[str], timeout: float) -> None:
    with tempfile.TemporaryDirectory(prefix="mix-chrome-") as prof:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
               "--disable-sync", "--incognito", "--hide-scrollbars", "--mute-audio", f"--user-data-dir={prof}",
               "--virtual-time-budget=4000", *args]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise ScreenshotError(f"chrome timed out after {timeout}s") from e
        if r.returncode != 0:
            raise ScreenshotError(f"chrome exited {r.returncode}: {r.stderr[-300:]}")


def capture(target: str | Path, out_png: Path, *, width: int = 1440, height: int = 2400,
            allowed_roots: tuple[Path, ...] = (), timeout: float = 60.0, chrome: str | None = None) -> Shot:
    chrome = chrome or find_chrome()
    if not chrome:
        raise ScreenshotError("no Chrome/Chromium binary found")
    out_png = Path(out_png); out_png.parent.mkdir(parents=True, exist_ok=True)
    url = _target(target, allowed_roots)
    _run(chrome, [f"--screenshot={out_png}", f"--window-size={width},{height}", url], timeout)
    if not out_png.exists() or out_png.stat().st_size == 0:
        raise ScreenshotError("chrome produced no screenshot")
    return Shot(name=out_png.stem, path=out_png, width=width, height=height)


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
