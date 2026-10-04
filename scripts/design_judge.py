"""Blind judge of a built site against a reference concept: the design lead (Opus, subscription) reads downscaled copies
of the reference images and the built pages' screenshots and scores a fidelity rubric 0/1 per item, plus the standard
taste rubric. Used to judge reference-driven builds ("make it in the concept of X").

    env -u ANTHROPIC_API_KEY env -u CLAUDECODE uv run python scripts/design_judge.py --repo DIR --ref IMG [--ref IMG ...] [--pages index.html ...]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MOTION = [
    "Scroll choreography is visible in the frames: scenes change with scroll (pinned hero, reveals, a rail or a pile entering), not a static page",
    "The motion serves the content: things settle into readable states; nothing is mid-animation garbage or overlapping text",
]
FIDELITY = [
    "Canvas and mood match the reference (background tone, contrast, overall atmosphere)",
    "Type treatment matches: display face character, weight, scale and any decorative devices (underlines, mixed-colour words)",
    "Decorative devices from the reference are present and look deliberate (floating shapes, scribbles, cards, pills), not clip-art",
    "Composition matches: hero arrangement, placement of navigation, section rhythm, use of asymmetry",
    "Palette matches the reference's accents and the way they are used (where colour appears, how much)",
    "The page reads as a sibling of the reference, not a generic template with the reference's colours",
]
TASTE = [
    "Clear visual hierarchy: one dominant headline, then sections you can scan in order",
    "Spacing rhythm looks deliberate and even",
    "Typography quality: headline fits without awkward wraps, comfortable measure and sizes",
    "Would ship: a product team could put this in front of customers without a redesign pass",
]
SYSTEM = ("You are a senior product designer judging a built page against a reference concept, blind to who built it. Read every "
          "image with your Read tool. For EACH rubric item answer 1 (clearly true) or 0. Be strict. Answer with ONLY a JSON object: "
          "{\"fidelity\": [0 or 1, ...], \"taste\": [0 or 1, ...], \"motion\": [0 or 1, ...] (only when a motion rubric is given), \"note\": \"<= 60 words: the biggest gap and the biggest win\"}")


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True); ap.add_argument("--ref", action="append", required=True)
    ap.add_argument("--pages", nargs="*", default=["index.html"]); ap.add_argument("--judge", default="technical_manager")
    ap.add_argument("--scroll-frames", type=int, default=0, help="also capture N mid-scroll frames of the first page with animations running (judge sees scroll scenes)")
    a = ap.parse_args()
    from mix_agents.bench.harness import _judge_copies
    from mix_agents.orchestrator.app import build_fleet_context
    from mix_agents.tools.screenshot import capture
    from mix_agents.agents.manager import parse_json_block
    from mix_agents.telemetry import ExecutionRecord
    fleet = build_fleet_context()
    repo = Path(a.repo).resolve()
    work = Path(tempfile.mkdtemp(prefix="mix-judge-"))
    shots = []
    for page in a.pages:
        for name, w, h in (("desktop", 1440, 2600), ("mobile", 390, 3200)):
            shots.append(capture(repo / page, work / f"{Path(page).stem}-{name}.png", width=w, height=h, allowed_roots=(repo,)).path)
    frames = []
    if a.scroll_frames:
        page = repo / a.pages[0]
        for k in range(1, a.scroll_frames + 1):
            frames.append(capture(page, work / f"{page.stem}-scroll{k}.png", width=1440, height=900, allowed_roots=(repo,), scroll_y=k * 700, motion=True).path)
    refs = [Path(r).resolve() for r in a.ref]
    small_refs = _judge_copies(refs); small_shots = _judge_copies(shots); small_frames = _judge_copies(frames)
    prompt = ("Reference concept images (read all):\n" + "\n".join(f"- {p}" for p in small_refs) +
              "\n\nBuilt pages (read all):\n" + "\n".join(f"- {p}" for p in small_shots) +
              ("\n\nMid-scroll frames of the home page with animations running (judge the scroll choreography: pinned scenes, reveals, rails):\n"
               + "\n".join(f"- {p}" for p in small_frames) if small_frames else "") +
              "\n\nFidelity rubric:\n" + "\n".join(f"{i + 1}. {r}" for i, r in enumerate(FIDELITY)) +
              "\n\nTaste rubric:\n" + "\n".join(f"{i + 1}. {r}" for i, r in enumerate(TASTE)) +
              ("\n\nMotion rubric (only from the mid-scroll frames):\n" + "\n".join(f"{i + 1}. {r}" for i, r in enumerate(MOTION)) if small_frames else ""))
    rt = fleet.runtimes[a.judge]
    rec = ExecutionRecord(task_id=f"judge-{repo.name}", agent_role=a.judge, capability="judge:fidelity", model=rt.model, provider="claude_code",
                          task_class="fidelity_judge", runtime_kind="subscription", cost_source="subscription", source="design_judge")
    res = asyncio.run(rt.run_async(prompt, system_prompt=SYSTEM, allowed_tools=["Read"], add_dirs=sorted({p.parent for p in small_refs + small_shots})))
    rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
    try:
        d = parse_json_block(res.text or "")
    except ValueError:
        fleet.telemetry.write(rec.finish("failed", error="unparseable")); print(res.text[:800]); return 1
    fleet.telemetry.write(rec.finish("succeeded"))
    f, t = [int(bool(x)) for x in d.get("fidelity", [])], [int(bool(x)) for x in d.get("taste", [])]
    mo = [int(bool(x)) for x in d.get("motion", [])]
    if mo:
        print(f"motion {sum(mo)}/{len(MOTION)}: " + ", ".join(f"{'✓' if v else '✗'} {r[:48]}" for v, r in zip(mo, MOTION)))
    print(f"fidelity {sum(f)}/{len(FIDELITY)}: " + ", ".join(f"{'✓' if v else '✗'} {r[:48]}" for v, r in zip(f, FIDELITY)))
    print(f"taste {sum(t)}/{len(TASTE)}: " + ", ".join(f"{'✓' if v else '✗'} {r[:40]}" for v, r in zip(t, TASTE)))
    print("note:", d.get("note", "")); print(f"judge nominal ~${res.nominal_cost_usd or 0:.3f}; screenshots in {work}")
    print(json.dumps({"fidelity": f, "taste": t, "motion": mo, "note": d.get("note", "")}))
    import time
    from mix_agents import settings
    log = settings.STATE_DIR / "design_judge.jsonl"
    with log.open("a") as fh:
        fh.write(json.dumps({"ts": time.time(), "repo": str(repo), "branch": _branch(repo), "pages": a.pages, "refs": [str(r) for r in refs],
                             "fidelity": f, "taste": t, "motion": mo, "note": d.get("note", ""), "nominal_usd": res.nominal_cost_usd, "model": rt.model}) + "\n")
    return 0


def _branch(repo: Path) -> str:
    import subprocess
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or "?"


if __name__ == "__main__":
    sys.exit(main())
