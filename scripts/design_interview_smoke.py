"""Headless walk of the design interview through its Python API with the real fleet: catalogue direction, dials, constraints,
approval with the Opus lead pass. Prints whether the lead rewrite was accepted and the receipt. No browser needed.

    env -u ANTHROPIC_API_KEY env -u CLAUDECODE uv run python scripts/design_interview_smoke.py [--repo DIR] [--base stripe]
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mix_agents.departments.design.interview import InterviewSession  # noqa: E402
from mix_agents.orchestrator.app import build_fleet_context  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--repo"); ap.add_argument("--base", default="stripe"); ap.add_argument("--no-lead", action="store_true")
    ap.add_argument("--product", default="Harbor"); ap.add_argument("--kind", default="marketing"); ap.add_argument("--theme", default="light")
    ap.add_argument("--variance", type=int, default=6); ap.add_argument("--density", type=int, default=5); ap.add_argument("--motion", type=int, default=4)
    ap.add_argument("--nogo", default="no carousels; no stock photography"); ap.add_argument("--typography-from")
    ap.add_argument("--image", action="append", default=[], help="reference image(s): extracted with the vision worker; direction becomes 'extracted' unless --base is given explicitly")
    a = ap.parse_args()
    fleet = build_fleet_context()
    since = fleet.telemetry._rows("SELECT COALESCE(MAX(id),0) AS m FROM executions")[0]["m"]
    repo = a.repo or tempfile.mkdtemp(prefix="mix-interview-smoke-")
    s = InterviewSession.create(repo, fleet=fleet, product=a.product)
    s.answer("kind", {"kind": a.kind, "product": a.product})
    names = [s.add_image(Path(i).name, Path(i).read_bytes()) for i in a.image]
    s.answer("references", {"urls": [], "images": names, "code": False, "analyse_only": True})
    for n in names:
        r = s.extract("image", n)
        print(f"extracted {n}: {r.get('model')} ${r.get('cost_usd') or 0:.4f} tokens={'yes' if r.get('tokens') else 'no'}")
    s.answer("references", {"urls": [], "images": names, "code": False})
    base = "extracted" if (names and a.base == "stripe") else a.base
    s.answer("direction", {"base_slug": base, "mix": {"typography_from": a.typography_from} if a.typography_from else {}})
    s.answer("dials", {"variance": a.variance, "density": a.density, "motion": a.motion, "theme": a.theme})
    s.answer("constraints", {"stack": "plain", "fonts": "", "brand_colors": {}, "a11y": "AA", "viewports": [390, 834, 1440],
                             "nogo": a.nogo, "lead_refine": not a.no_lead})
    out = s.approve()
    print("session", s.brief.id, "->", out["design_md"])
    lead = out.get("lead")
    print("lead refinement:", "off" if lead is None else ("ACCEPTED" if lead.get("accepted") else f"rejected: {lead.get('problems')} (kept at {lead.get('rejected_path')})"))
    print("validation:", out.get("validation") or "clean")
    rows = fleet.telemetry._rows("SELECT runtime_kind, agent_role, model, input_tokens, output_tokens, cost_usd, nominal_cost_usd, final_status FROM executions WHERE id > ?", (since,))
    for r in rows:
        print(f"  {r['runtime_kind']:12s} {r['agent_role']:18s} {r['model'][:28]:28s} in={r['input_tokens']:>6} out={r['output_tokens']:>5} "
              f"{'$%.5f' % (r['cost_usd'] or 0) if r['runtime_kind']=='api' else 'sub ~$%.4f' % (r['nominal_cost_usd'] or 0)} {r['final_status']}")
    return 0 if (lead is None or lead.get("accepted")) else 1


if __name__ == "__main__":
    sys.exit(main())
