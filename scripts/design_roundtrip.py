"""Phase A proof for the design department: screenshot a local page with headless Chrome, send the image plus a short
extraction instruction to the `design.extractor` capability (Gemini via OPENROUTER_KEY_VISUAL), and print the model's
answer and a receipt from the ledger/telemetry. Costs a few tenths of a cent; budget-guarded like every other call.

    env -u ANTHROPIC_API_KEY env -u CLAUDECODE uv run python scripts/design_roundtrip.py [--target FILE_OR_URL]
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mix_agents.departments import load_department  # noqa: E402
from mix_agents.fleet import build_router  # noqa: E402
from mix_agents.providers import Message, image_part_from_file, text_part  # noqa: E402
from mix_agents.tools.screenshot import capture  # noqa: E402

SAMPLE = """<!doctype html><html><head><meta charset="utf-8"><title>sample</title><style>
body{margin:0;font-family:Georgia,serif;background:#0d253d;color:#f6f9fc}header{padding:96px 48px;max-width:1100px}
h1{font-size:clamp(2.5rem,5vw,5rem);line-height:1.03;letter-spacing:-0.02em;margin:0 0 24px;font-weight:300}
p{font-size:1.25rem;max-width:60ch;color:#b9c3d6}.cta{display:inline-block;margin-top:32px;padding:14px 28px;border-radius:999px;background:#533afd;color:#fff;text-decoration:none}
</style></head><body><header><h1>Infrastructure for the internet's money</h1><p>A deliberately simple sample page used only to prove the screenshot and vision round trip.</p><a class="cta" href="#">Start now</a></header></body></html>"""

ASK = ("Step 1 Measure only, from this desktop screenshot (1440px wide). Report: canvas colour (hex), text colours (hex), "
       "accent colour (hex), font classification (serif/sans), approximate H1 size in px and number of lines, button shape "
       "and radius, left/center alignment. Max 8 lines, values only, no prose.")


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--target"); a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="mix-design-rt-") as td:
        tdp = Path(td)
        target = a.target or str((tdp / "sample.html").write_text(SAMPLE) and (tdp / "sample.html"))
        shot = capture(target, tdp / "desktop.png", width=1440, height=900, allowed_roots=(tdp,))
        print(f"screenshot: {shot.width}x{shot.height}, {shot.path.stat().st_size} bytes")
        router = build_router()
        dept = load_department("design")
        since = router.sink._rows("SELECT COALESCE(MAX(id),0) AS m FROM executions")[0]["m"]
        msgs = [Message("system", dept.prompt("design.extractor")),
                Message("user", [text_part(ASK), image_part_from_file(shot.path)])]
        t0 = time.time()
        res, rec = router.complete("design.extractor", msgs, task_id=f"design-rt-{int(t0)}", task_class="design_extraction",
                                   source="design_roundtrip")
        print(f"\n--- {res.model} via {res.provider} in {res.latency_s:.1f}s ---\n{(res.content or '').strip()}\n")
        rows = router.sink._rows("SELECT model, input_tokens, cached_tokens, output_tokens, cost_usd, final_status AS status FROM executions WHERE id > ?", (since,))
        print("--- receipt ---")
        for r in rows:
            print(f"{r['model']:34s} in={r['input_tokens']:>6} cached={r['cached_tokens']:>4} out={r['output_tokens']:>5} "
                  f"cost=${(r['cost_usd'] or 0):.6f} {r['status']}")
        print(f"API cost this run: ${sum((r['cost_usd'] or 0) for r in rows):.6f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
