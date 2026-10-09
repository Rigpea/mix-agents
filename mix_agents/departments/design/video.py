"""Video references for the design interview (owner's direction 2026-10-08): video -> frames for the look + a measured motion
profile for the feel -> a structured description with the animation choreography -> a reference the build re-creates on our
own pages. Timing, easing and choreography are recovered; artwork and implementation are not copied.

Pure ffmpeg/ffprobe plus standard-library Python; no network except `download`/`find_video_sources` (which the operator or the
interview page calls explicitly)."""
from __future__ import annotations

import json
import re
import shutil
import statistics
import subprocess
import urllib.request
from pathlib import Path

VIDEO_EXTS = (".mp4", ".webm", ".mov", ".m4v")
MAX_VIDEO_BYTES = 200_000_000
FRAME_FPS = 4            # sampling rate of the motion pass
PIXEL_DELTA = 20         # a pixel counts as changed when its grey value moves more than this (0-255)
ACTIVE_FRACTION = 0.004  # a sample counts as "moving" when more than 0.4% of its pixels changed


def ffmpeg_available() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


# ---- sources ------------------------------------------------------------------------------------------------------------------
_RES = re.compile(r"(\d{3,4})x(\d{3,4})")


def find_video_sources(page_url: str, *, dom: str | None = None, timeout: float = 60.0) -> list[str]:
    """Video file URLs on a page (rendered DOM: <video src>, <source src>, og:video), largest resolution token first."""
    if dom is None:
        dom = _dump_dom_fast(page_url, timeout=timeout)
    urls = set(re.findall(r"""(?:src|content)=["'](https?://[^"'\s]+\.(?:mp4|webm|mov|m4v)(?:\?[^"'\s]*)?)["']""", dom, flags=re.I))

    def area(u: str) -> int:
        m = _RES.search(u)
        return int(m.group(1)) * int(m.group(2)) if m else 0
    return sorted(urls, key=area, reverse=True)


def _dump_dom_fast(url: str, *, timeout: float = 60.0) -> str:
    """Rendered DOM with a bounded virtual-time budget: pages with autoplaying video never reach network idle, so the fleet's
    screenshot dump (which waits for it) times out on exactly the pages that carry videos (measured 2026-10-08)."""
    from mix_agents.tools.screenshot import find_chrome
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("Chrome not found")
    import shutil as _sh
    import tempfile
    prof = tempfile.mkdtemp(prefix="mix-video-chrome-")     # a private profile: without one headless Chrome waits on the owner's running
    try:                                                    # Chrome's profile lock and never returns (measured 2026-10-08)
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-sync",
               f"--user-data-dir={prof}", "--virtual-time-budget=15000", "--window-size=1440,2000", "--dump-dom", url]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=min(timeout, 90))
        return r.stdout or ""
    finally:
        _sh.rmtree(prof, ignore_errors=True)


def best_variant(url: str, *, timeout: float = 15.0, probe=None) -> str:
    """When the URL carries a WxH token, try the larger standard sizes the same CDN usually serves (HEAD) and keep the largest."""
    m = _RES.search(url)
    if not m:
        return url
    cur = int(m.group(1)) * int(m.group(2))
    probe = probe or _head_ok
    best = url
    for w, h in ((1920, 1080), (1280, 720), (1080, 1920), (1440, 1080)):
        if w * h <= cur:
            continue
        cand = url[:m.start()] + f"{w}x{h}" + url[m.end():]
        if probe(cand, timeout):
            return cand
    return best


def _head_ok(url: str, timeout: float) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def download(url: str, dest: Path, *, max_bytes: int = MAX_VIDEO_BYTES, timeout: float = 120.0) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r, dest.open("wb") as f:
        total = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                f.close(); dest.unlink(missing_ok=True)
                raise ValueError(f"video over {max_bytes // 1_000_000} MB")
            f.write(chunk)
    return dest


# ---- frames and motion ----------------------------------------------------------------------------------------------------------
def probe(video: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", str(video)], capture_output=True, text=True, timeout=60)
    d = json.loads(r.stdout or "{}")
    st = (d.get("streams") or [{}])[0]
    return {"width": int(st.get("width") or 0), "height": int(st.get("height") or 0),
            "duration": float((d.get("format") or {}).get("duration") or 0.0)}


def extract_frames(video: Path, out_dir: Path, *, max_frames: int = 6, prefix: str = "frame", scene: float = 0.3) -> list[Path]:
    """Scene-change frames first (ffmpeg select), evenly spaced ones to fill up to max_frames; PNG, named <prefix>-NN.png."""
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    dur = max(info["duration"], 0.1)
    times: list[float] = []
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(video), "-vf", f"select='gt(scene,{scene})',showinfo", "-vsync", "vfr",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    for m in re.finditer(r"pts_time:([\d.]+)", r.stderr or ""):
        t = float(m.group(1))
        if all(abs(t - x) > 0.4 for x in times):
            times.append(t)
    times = times[: max_frames - 1]
    even = [dur * (i + 0.5) / max_frames for i in range(max_frames)]
    for t in even:
        if len(times) >= max_frames:
            break
        if all(abs(t - x) > 0.4 for x in times):
            times.append(t)
    times = sorted(times)[:max_frames]
    out: list[Path] = []
    for i, t in enumerate(times, 1):
        p = out_dir / f"{prefix}-{i:02d}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(p)],
                       capture_output=True, text=True, timeout=120)
        if p.exists():
            out.append(p)
    return out


def motion_profile(video: Path, *, fps: int = FRAME_FPS, width: int = 96) -> dict:
    """Share of pixels that change between consecutive low-resolution grey samples (hairline animations on a white canvas move
    few pixels, so a mean-luma difference misses them). Returns the measured motion level (1-10), the share of time with
    movement, the typical and longest movement burst, and the per-sample series (percent of pixels changed)."""
    info = probe(video)
    h = max(2, int(round(width * (info["height"] or 9) / (info["width"] or 16))))
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={width}:{h},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=300)
    raw = r.stdout
    n = width * h
    frames = [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]
    changed: list[float] = []
    for a, b in zip(frames, frames[1:]):
        changed.append(sum(1 for x, y in zip(a, b) if abs(x - y) > PIXEL_DELTA) / n)
    if not changed:
        return {"level": 1, "active_share": 0.0, "typical_burst_ms": 0, "longest_burst_ms": 0, "samples": 0, "fps": fps, "series": []}
    active = [c > ACTIVE_FRACTION for c in changed]
    share = sum(active) / len(active)
    runs: list[int] = []
    cur = 0
    for a in active + [False]:
        if a:
            cur += 1
        elif cur:
            runs.append(cur); cur = 0
    intensity = (statistics.mean([c for c, a in zip(changed, active) if a]) / 0.25) if any(active) else 0.0
    level = int(round(1 + 9 * min(1.0, 0.6 * share + 0.4 * min(1.0, intensity))))
    typical = int(1000 * statistics.median(runs) / fps) if runs else 0
    longest = int(1000 * max(runs) / fps) if runs else 0
    return {"level": max(1, min(10, level)), "active_share": round(share, 3), "typical_burst_ms": typical, "longest_burst_ms": longest,
            "samples": len(changed), "fps": fps, "series": [round(100 * c, 2) for c in changed]}


def motion_sentence(mp: dict) -> str:
    lvl, share = mp.get("level", 1), mp.get("active_share", 0.0)
    if lvl <= 3:
        feel = "mostly still; movement is rare and short"
    elif lvl <= 6:
        feel = "measured movement in short bursts between still states"
    else:
        feel = "continuous or frequent movement"
    return (f"Measured from the reference video: motion level {lvl}/10, movement during {int(share * 100)}% of the time, typical burst "
            f"about {mp.get('typical_burst_ms', 0)} ms, longest {mp.get('longest_burst_ms', 0)} ms: {feel}.")


DESCRIBE_PROMPT = (
    "You are describing a reference video for a design brief. You see several frames in time order and a measured motion profile. "
    "Produce Markdown with: YAML front matter exactly as for an image reference (colors, typography, rounded, spacing, values only); "
    "'## Design Map' (layout, type, colour, iconography style, surfaces); '## Taste DNA' (five adjectives and one sentence); "
    "'## Animation choreography': a numbered list of the movements you can infer from the frame sequence and the profile, each as "
    "'trigger: element, movement, duration, easing' (for example 'on load: headline fades up 240 ms ease-out; icons draw in 60 ms apart'), "
    "marking any duration you estimate with '~'. Describe timing, easing and choreography only; never the artwork itself as something to copy. "
    "Values only, no prose outside the sections."
)
