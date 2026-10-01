#!/usr/bin/env python3
"""Refresh config/prices_openrouter.json from OpenRouter's public model list.

Only models referenced in config/capabilities.yaml are kept, so the budget
guard stays fail-closed for anything not deliberately allowed.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "config" / "prices_openrouter.json"


def main() -> int:
    caps = yaml.safe_load((ROOT / "config" / "capabilities.yaml").read_text())
    wanted = {c["model"] for spec in caps["capabilities"].values() for c in spec["candidates"]}
    with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=30) as r:
        models = json.loads(r.read())["data"]
    out, missing = {}, set(wanted)
    for m in models:
        if m["id"] in wanted:
            p = m["pricing"]
            out[m["id"]] = {
                "input_per_1m": round(float(p["prompt"]) * 1e6, 6),
                "output_per_1m": round(float(p["completion"]) * 1e6, 6),
                "context_length": m.get("context_length"),
            }
            missing.discard(m["id"])
    OUT.write_text(json.dumps({"_source": "https://openrouter.ai/api/v1/models", "_fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "_note": "USD per 1M tokens, listed price (actual charge may be lower via caching/discounts). Guard uses these as worst-case.",
                               "models": out}, indent=2) + "\n")
    print(f"wrote {len(out)} models to {OUT.relative_to(ROOT)}")
    if missing:
        print("WARNING not found on OpenRouter:", ", ".join(sorted(missing)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
