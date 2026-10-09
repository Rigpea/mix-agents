"""Project paths and a strict .env loader.

Secrets are read here and nowhere else. Agents receive capability names,
never key material (see docs/ARCHITECTURE.md, trust boundaries).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
STATE_DIR = ROOT / "state" / "local"
import os as _os
# Worktrees live OUTSIDE the fleet repository: a builder's writable workspace (Codex workspace-write) is resolved from its
# cwd upward and must never include the fleet's own source (2026-10-09: a builder patched the fleet's compliance checker).
WORKTREES_DIR = Path(_os.environ.get("MIX_WORKTREES_DIR") or (Path.home() / ".mix-agents" / "worktrees")).expanduser()

# the department checks run as `python -m mix_agents...` inside project worktrees: make the package importable in every
# subprocess (measured 2026-10-07: a builder could not run the devops checks, and the CEO then invented "install the fleet" tasks)
_os.environ["PYTHONPATH"] = str(ROOT) + ((_os.pathsep + _os.environ["PYTHONPATH"]) if _os.environ.get("PYTHONPATH") else "")

LEDGER_PATH = STATE_DIR / "spend_ledger.jsonl"
TELEMETRY_PATH = STATE_DIR / "telemetry.jsonl"   # legacy JSONL sink
TELEMETRY_DB = STATE_DIR / "telemetry.sqlite3"


def parse_dotenv(text: str) -> dict[str, str]:
    """KEY=VALUE lines only. Never shells out; never evaluates values."""
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if " #" in v and not v.startswith(("'", '"')):
            v = v.split(" #", 1)[0].rstrip()
        out[k] = v
    return out


@lru_cache(maxsize=1)
def env() -> dict[str, str]:
    """Merged view: .env values, overridden by the process environment."""
    merged: dict[str, str] = {}
    p = ROOT / ".env"
    if p.exists():
        merged.update(parse_dotenv(p.read_text()))
    merged.update(os.environ)
    return merged


def secret(name: str) -> str | None:
    v = env().get(name)
    return v or None


def flag(name: str, default: bool = False) -> bool:
    v = env().get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def number(name: str, default: float) -> float:
    v = env().get(name)
    try:
        return float(v) if v not in (None, "") else default
    except ValueError:
        return default


def _unhide_venv_pth() -> None:
    """Python 3.12 skips .pth files carrying the macOS hidden flag ("Skipping hidden .pth file"); the venv's editable install then
    vanishes and `import mix_agents` fails outside the repository (measured 2026-10-07). Clear the flag; harmless elsewhere."""
    import stat
    import sys
    try:
        import site
        for sp in site.getsitepackages():
            for p in Path(sp).glob("*.pth"):
                try:
                    if getattr(p.stat(), "st_flags", 0) & getattr(stat, "UF_HIDDEN", 0):
                        _os.chflags(p, p.stat().st_flags & ~stat.UF_HIDDEN)
                except OSError:
                    continue
    except Exception:  # noqa: BLE001
        return


if __import__("sys").platform.startswith("darwin"):
    _unhide_venv_pth()
