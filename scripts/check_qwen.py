#!/usr/bin/env python3
"""One minimal Qwen connectivity check against Alibaba Cloud Model Studio.

Reads QWEN_API_KEY / QWEN_API_BASE / QWEN_CODING_MODEL from .env (never
prints them). Makes a single tiny chat completion, reports token usage and an
estimated cost using the price table in config/prices.json.

Usage:  uv run scripts/check_qwen.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_OUTPUT_TOKENS = 32  # hard ceiling for this check; keeps cost ~ $0.00001


def load_dotenv(path: Path) -> dict[str, str]:
    """Strict .env parser: KEY=VALUE lines only; never uses `source`."""
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        env[k] = v
    return env


def redact(s: str) -> str:
    return f"<{len(s)} chars, redacted>" if s else "<empty>"


def main() -> int:
    env = {**load_dotenv(ROOT / ".env"), **os.environ}
    key = env.get("QWEN_API_KEY", "")
    base = env.get("QWEN_API_BASE", "").rstrip("/")
    model = env.get("QWEN_CODING_MODEL", "")

    missing = [n for n, v in [("QWEN_API_KEY", key), ("QWEN_API_BASE", base),
                              ("QWEN_CODING_MODEL", model)] if not v]
    if missing:
        print(f"FAIL: missing in .env: {', '.join(missing)}")
        return 2
    if "{WorkspaceId}" in base:
        print("FAIL: QWEN_API_BASE still contains the {WorkspaceId} placeholder")
        return 2

    print(f"key:   {redact(key)}")
    print(f"base:  {base}")
    print(f"model: {model}")

    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        "max_tokens": MAX_OUTPUT_TOKENS,
        "temperature": 0,
    }).encode()
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:600]
        print(f"FAIL: HTTP {e.code}")
        print(detail.replace(key, "<redacted>"))
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: {type(e).__name__}: {str(e).replace(key, '<redacted>')}")
        return 1
    latency = time.monotonic() - t0

    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    p_in = usage.get("prompt_tokens")
    p_out = usage.get("completion_tokens")
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)

    prices = json.loads((ROOT / "config" / "prices.json").read_text())
    price = prices.get("qwen", {}).get(model)
    cost = None
    if price and p_in is not None and p_out is not None:
        cost = (p_in * price["input_per_1m"] + p_out * price["output_per_1m"]) / 1e6

    print("SUCCESS")
    print(f"  reply:          {content!r}")
    print(f"  served model:   {data.get('model')}")
    print(f"  latency:        {latency:.2f}s")
    print(f"  input tokens:   {p_in}  (cached: {cached})")
    print(f"  output tokens:  {p_out}")
    print(f"  est. cost USD:  {cost:.8f}" if cost is not None
          else "  est. cost USD:  unknown (no price entry for this model)")

    # Append a telemetry line (no secrets) for the local budget ledger.
    ledger = ROOT / "state" / "local" / "spend_ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a") as f:
        f.write(json.dumps({
            "ts": time.time(), "provider": "qwen", "model": data.get("model"),
            "input_tokens": p_in, "cached_tokens": cached,
            "output_tokens": p_out, "est_cost_usd": cost,
            "latency_s": round(latency, 3), "purpose": "connectivity_check",
        }) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
