#!/usr/bin/env python3
"""One minimal OpenRouter connectivity check for a given role key and model.

Usage: python3 scripts/check_openrouter.py OPENROUTER_KEY_CODING qwen/qwen3-coder-next
Reports tokens, exact cost from the response's usage.cost, provider served,
and appends a line to the local spend ledger. Never prints the key.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_RE = re.compile(r"sk-or-[A-Za-z0-9\-]{20,}")


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    p = ROOT / ".env"
    if p.exists():
        for raw in p.read_text().splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("\"'")
    return env


def main() -> int:
    var = sys.argv[1] if len(sys.argv) > 1 else "OPENROUTER_KEY_CODING"
    model = sys.argv[2] if len(sys.argv) > 2 else "qwen/qwen3-coder-next"
    key = load_env().get(var, "")
    if not key:
        print(f"FAIL: {var} missing in .env"); return 2
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        "max_tokens": 16,
        "temperature": 0,
        "provider": {"data_collection": "deny", "sort": "price"},
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "HTTP-Referer": "https://github.com/mix-agents", "X-Title": "mix-agents"},
        method="POST",
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        print(f"FAIL: HTTP {e.code}")
        print(SECRET_RE.sub("sk-or-<REDACTED>", e.read().decode(errors="replace"))[:600]); return 1
    latency = time.monotonic() - t0
    u = data.get("usage", {})
    print("SUCCESS")
    print(f"  key var:        {var}")
    print(f"  model:          {data.get('model')}  via {data.get('provider')}")
    print(f"  reply:          {data['choices'][0]['message']['content']!r}")
    print(f"  latency:        {latency:.2f}s")
    print(f"  input tokens:   {u.get('prompt_tokens')}  (cached: {(u.get('prompt_tokens_details') or {}).get('cached_tokens', 0)})")
    print(f"  output tokens:  {u.get('completion_tokens')}")
    print(f"  cost USD:       {u.get('cost')}")
    ledger = ROOT / "state" / "local" / "spend_ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a") as f:
        f.write(json.dumps({"ts": time.time(), "provider": "openrouter", "upstream": data.get("provider"),
                            "model": data.get("model"), "key_var": var,
                            "input_tokens": u.get("prompt_tokens"), "output_tokens": u.get("completion_tokens"),
                            "cost_usd": u.get("cost"), "latency_s": round(latency, 3),
                            "purpose": "connectivity_check"}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
