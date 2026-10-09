"""Video references: frames at scene changes, a measured motion profile, registration in the interview, the describer's
choreography landing in DESIGN.md. Uses a synthetic ffmpeg video (moving test pattern, then a still colour)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not installed")


def _synthetic(tmp_path: Path) -> Path:
    v = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=10:duration=3",
                    "-f", "lavfi", "-i", "color=c=gray:size=320x180:rate=10:duration=3",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-pix_fmt", "yuv420p", str(v)], check=True, capture_output=True)
    return v


@ffmpeg
def test_frames_and_motion_profile(tmp_path):
    from mix_agents.departments.design import video as V
    clip = _synthetic(tmp_path)
    frames = V.extract_frames(clip, tmp_path / "out", max_frames=6, prefix="clip-frame")
    assert 3 <= len(frames) <= 6 and all(f.suffix == ".png" and f.stat().st_size > 0 for f in frames)
    mp = V.motion_profile(clip)
    assert 1 <= mp["level"] <= 10 and 0.2 < mp["active_share"] < 0.8 and mp["samples"] > 10   # moving half, still half
    assert mp["longest_burst_ms"] >= 1000 and "motion level" in V.motion_sentence(mp)


def test_find_sources_and_best_variant():
    from mix_agents.departments.design import video as V
    dom = '<video src="https://cdn.x/items/a/480x270.mp4" poster="https://cdn.x/p.webp"></video><source src="https://cdn.x/items/a/1280x720.webm">'
    assert V.find_video_sources("https://x", dom=dom)[0].endswith("1280x720.webm")
    seen = []
    assert V.best_variant("https://cdn.x/items/a/480x270.mp4", probe=lambda u, t: seen.append(u) or u.endswith("1920x1080.mp4")).endswith("1920x1080.mp4")
    assert V.best_variant("https://cdn.x/items/a/clip.mp4", probe=lambda u, t: True) == "https://cdn.x/items/a/clip.mp4"


@ffmpeg
def test_interview_registers_video_and_describer_choreography_lands_in_the_brief(tmp_path):
    from mix_agents.departments.design.interview import InterviewSession
    clip = _synthetic(tmp_path)
    s = InterviewSession.create(None, fleet=None, root=tmp_path / "sessions", product="Clip")
    res = s.add_video("clip.mp4", clip.read_bytes())
    assert res["frames"] and s.brief.references["videos"][0]["slug"] == res["slug"] and s.brief.dials["motion"] == res["motion"]["level"]
    assert set(res["frames"]) <= set(s.brief.references["images"])
    s.answer("references", {"urls": [], "images": s.brief.references["images"], "code": False})
    assert s.brief.references["videos"], "videos survive the references answer"

    class R:
        @staticmethod
        def complete(cap, msgs, **kw):
            assert cap == "design.extractor" and "choreography" in msgs[0].content
            md = ("---\ncolors:\n  primary: '#111111'\n---\n## Design Map\nx\n## Taste DNA\ncalm\n## Animation choreography\n"
                  "1. on load: headline fades up ~240 ms ease-out\n2. on hover: card lifts 1 px, 150 ms\n")
            return type("X", (), {"content": md, "model": "fake", "cost_usd": 0.0})(), None
    s.fleet = type("F", (), {"router": R})()
    out = s.extract("video", res["slug"])
    assert "choreography" in s.brief.motion[res["slug"]] and "headline fades up" in s.brief.motion[res["slug"]]["choreography"]
    md = s.compose()
    assert "Measured from the reference video" in md and "headline fades up" in md and "Video: clip.mp4" in md
