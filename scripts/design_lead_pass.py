"""Design-lead pass: the lead (Opus, subscription) works directly in the repo on the parts that need craft (hero,
decorative shapes, motion), with the design checks available as commands. Used when the cheap workers' build passes the
audit but not the taste bar. Records telemetry; prints the receipt. Review the diff and commit it yourself.

    env -u ANTHROPIC_API_KEY env -u CLAUDECODE uv run python scripts/design_lead_pass.py --repo DIR --brief "what to improve" [--ref IMG ...] [--turns 60]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SYSTEM = ("You are a senior product designer who codes. You work directly in this repository on plain HTML/CSS/JS. Read DESIGN.md and "
          "CONTENT.md first. Every colour, font and radius comes from DESIGN.md; copy comes from CONTENT.md and must not be invented. "
          "Craft matters: layered radial gradients with highlights and rim light for glossy shapes, deliberate spacing, type that fits. "
          "Motion is transform/opacity only, disabled under prefers-reduced-motion, and never causes horizontal overflow. Write complete "
          "files. Before finishing run the two checks on every page you touched and fix every finding.")


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True); ap.add_argument("--brief", required=True)
    ap.add_argument("--ref", action="append", default=[]); ap.add_argument("--turns", type=int, default=60); ap.add_argument("--role", default="technical_manager")
    a = ap.parse_args()
    from mix_agents.orchestrator.app import build_fleet_context
    from mix_agents.providers.claude_runtime import ClaudeRuntime
    from mix_agents.telemetry import ExecutionRecord
    fleet = build_fleet_context()
    repo = Path(a.repo).resolve()
    chk = ROOT / "scripts" / "design_check.py"
    base = fleet.runtimes[a.role]
    rt = ClaudeRuntime(a.role, model=base.model, cwd=repo, permission_mode="acceptEdits", max_turns=a.turns, allow_api_fallback=False)
    tools = ["Read", "Edit", "Write", "Glob", "Grep", "Bash(ls*)", "Bash(cat*)", f"Bash(python {chk}*)", f"Bash(python3 {chk}*)",
             "Bash(env -u ANTHROPIC_API_KEY env -u CLAUDECODE uv run python " + str(chk) + "*)"]
    refs = "\n".join(f"- {Path(r).resolve()}" for r in a.ref)
    prompt = (a.brief + ("\n\nReference images (read them with your Read tool before you start):\n" + refs if refs else "") +
              f"\n\nChecks (run from the repo root, both must print PASS for every page you touched):\n"
              f"  python {chk} layout index.html --root {repo}\n  python {chk} tokens style.css index.html --root {repo}\n")
    rec = ExecutionRecord(task_id=f"lead-pass-{repo.name}", agent_role=a.role, capability="design.lead_pass", model=rt.model, provider="claude_code",
                          task_class="design_lead_pass", runtime_kind="subscription", cost_source="subscription", source="design_lead_pass")
    res = asyncio.run(rt.run_async(prompt, system_prompt=SYSTEM, allowed_tools=tools, add_dirs=[Path(r).resolve().parent for r in a.ref]))
    rec.input_tokens, rec.cached_tokens, rec.output_tokens, rec.nominal_cost_usd = res.input_tokens, res.cached_tokens, res.output_tokens, res.nominal_cost_usd
    fleet.telemetry.write(rec.finish("succeeded" if not res.is_error else "failed"))
    print(res.text[-1500:])
    print(f"\n--- lead pass: {res.num_turns} turns, {res.duration_s:.0f}s, nominal ~${res.nominal_cost_usd or 0:.3f} ({rt.model}) ---")
    return 0


if __name__ == "__main__":
    sys.exit(main())
