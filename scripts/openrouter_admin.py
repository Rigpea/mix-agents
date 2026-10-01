#!/usr/bin/env python3
"""OpenRouter key administration via the management API.

Reads OPENROUTER_MANAGEMENT_KEY from .env. Never prints any secret: created
keys are written straight into .env under the requested variable name.

Usage:
  python3 scripts/openrouter_admin.py list
  python3 scripts/openrouter_admin.py create <ENV_VAR> <name> <limit_usd> [daily|weekly|monthly] [expires_days]
  python3 scripts/openrouter_admin.py probe <ENV_VAR>      # GET /api/v1/key with that key (limits/usage)
  python3 scripts/openrouter_admin.py delete <name>        # delete a key by its display name
  python3 scripts/openrouter_admin.py setlimit <name> <usd> # change a key's credit cap (monthly reset kept)
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
API = "https://openrouter.ai/api/v1"
SECRET_RE = re.compile(r"sk-or-[A-Za-z0-9\-]{20,}")


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if ENV.exists():
        for raw in ENV.read_text().splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("\"'")
    return env


def set_env(name: str, value: str) -> None:
    lines = [l for l in ENV.read_text().splitlines() if not l.startswith(f"{name}=")] if ENV.exists() else []
    lines.append(f"{name}={value}")
    ENV.write_text("\n".join(lines) + "\n")
    os.chmod(ENV, 0o600)


def redact(obj):
    s = json.dumps(obj)
    return json.loads(SECRET_RE.sub("sk-or-<REDACTED>", s))


def call(method: str, path: str, token: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        f"{API}{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = SECRET_RE.sub("sk-or-<REDACTED>", e.read().decode(errors="replace"))
        raise SystemExit(f"HTTP {e.code} on {method} {path}: {detail[:500]}")


def main(argv: list[str]) -> int:
    env = load_env()
    mgmt = env.get("OPENROUTER_MANAGEMENT_KEY")
    if not mgmt:
        print("OPENROUTER_MANAGEMENT_KEY missing in .env"); return 2
    cmd = argv[1] if len(argv) > 1 else "list"

    if cmd == "list":
        data = call("GET", "/keys?offset=0", mgmt).get("data", [])
        print(f"{'name':24s} {'limit':>8s} {'remaining':>10s} {'usage':>8s} {'reset':>8s} {'disabled':>8s}")
        for k in data:
            print(f"{str(k.get('name'))[:24]:24s} {str(k.get('limit')):>8s} {str(k.get('limit_remaining')):>10s} "
                  f"{str(k.get('usage')):>8s} {str(k.get('limit_reset')):>8s} {str(k.get('disabled')):>8s}")
        return 0

    if cmd == "create":
        var, name, limit = argv[2], argv[3], float(argv[4])
        reset = argv[5] if len(argv) > 5 else "monthly"
        days = int(argv[6]) if len(argv) > 6 else 90
        body = {"name": name, "limit": limit, "limit_reset": reset, "include_byok_in_limit": False,
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()}
        try:
            resp = call("POST", "/keys", mgmt, body)
        except SystemExit as e:
            if "expires_at" in str(e):
                body.pop("expires_at"); resp = call("POST", "/keys", mgmt, body)
            else:
                raise
        m = SECRET_RE.search(json.dumps(resp))
        if not m:
            print("no key found in response:", redact(resp)); return 1
        set_env(var, m.group(0))
        meta = redact(resp.get("data", resp))
        print(f"created {name}: limit={meta.get('limit')} reset={meta.get('limit_reset')} "
              f"expires={meta.get('expires_at')} -> stored as {var} ({len(m.group(0))} chars)")
        return 0

    if cmd == "probe":
        key = env.get(argv[2])
        if not key:
            print(f"{argv[2]} missing in .env"); return 2
        info = call("GET", "/key", key).get("data", {})
        print(json.dumps(redact(info), indent=2))
        return 0

    if cmd == "setlimit":
        name, limit = argv[2], float(argv[3])
        data = call("GET", "/keys?offset=0", mgmt).get("data", [])
        match = [k for k in data if k.get("name") == name]
        if len(match) != 1:
            print(f"expected exactly one key named {name!r}, found {len(match)}"); return 1
        resp = call("PATCH", f"/keys/{match[0]['hash']}", mgmt, {"limit": limit, "limit_reset": match[0].get("limit_reset") or "monthly"})
        d = redact(resp.get("data", resp))
        print(f"{name}: limit={d.get('limit')} reset={d.get('limit_reset')}")
        return 0

    if cmd == "delete":
        name = argv[2]
        data = call("GET", "/keys?offset=0", mgmt).get("data", [])
        match = [k for k in data if k.get("name") == name]
        if len(match) != 1:
            print(f"expected exactly one key named {name!r}, found {len(match)}"); return 1
        call("DELETE", f"/keys/{match[0]['hash']}", mgmt)
        print(f"deleted key {name!r}")
        return 0

    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
