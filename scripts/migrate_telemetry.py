#!/usr/bin/env python3
"""One-time import of the legacy JSONL telemetry into the SQLite store (idempotent by task_id+started_at)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mix_agents import settings
from mix_agents.telemetry import ExecutionRecord, TelemetryStore

def main() -> int:
    src = settings.TELEMETRY_PATH
    if not src.exists():
        print("no legacy telemetry"); return 0
    ts = TelemetryStore(settings.TELEMETRY_DB)
    have = {(r["task_id"], r["started_at"]) for r in ts.read_all()}
    n = 0
    fields = set(ExecutionRecord.__dataclass_fields__)
    for line in src.read_text().splitlines():
        if not line.strip(): continue
        d = json.loads(line)
        if (d.get("task_id"), d.get("started_at")) in have: continue
        rec = ExecutionRecord(**{k: v for k, v in d.items() if k in fields})
        ts.write(rec); n += 1
    print(f"imported {n} records into {settings.TELEMETRY_DB.name}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
