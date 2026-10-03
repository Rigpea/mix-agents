"""The design department's two worker checks as a command, for workers that run through Claude Code (the senior engineer)
rather than the API tool loop. Same code as the check_layout / check_tokens tools.

    python scripts/design_check.py layout PAGE.html [--root DIR]
    python scripts/design_check.py tokens FILE [FILE ...] [--root DIR]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["layout", "tokens"]); ap.add_argument("paths", nargs="+"); ap.add_argument("--root", default=".")
    a = ap.parse_args()
    from mix_agents.departments.design.worker_tools import design_tools
    from mix_agents.tools import Sandbox
    sb = Sandbox(root=Path(a.root).resolve())
    tools = design_tools(sb)
    if a.kind == "layout":
        out = "\n\n".join(tools["check_layout"][1](p) for p in a.paths)
    else:
        out = tools["check_tokens"][1](a.paths)
    print(out)
    return 0 if " PASS" in out and "FAIL" not in out else 1


if __name__ == "__main__":
    sys.exit(main())
