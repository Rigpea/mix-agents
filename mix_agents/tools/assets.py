"""Operator-approved asset fetch (owner's backlog 2026-10-08): builders have no network, so a library file they need (htmx, a font,
an icon set) is fetched by the operator from an allowlisted host, pinned by URL, hashed, recorded in docs/assets/ASSETS.md of the
project and committed. Builders ask for one by writing `NEEDS-ASSET: <url> -> <relative path>` in their result and carry on."""
from __future__ import annotations

import hashlib
import re
import urllib.request
from pathlib import Path

ALLOWED_HOSTS = ("unpkg.com", "cdn.jsdelivr.net", "cdnjs.cloudflare.com", "fonts.googleapis.com", "fonts.gstatic.com",
                 "raw.githubusercontent.com", "github.com", "objects.githubusercontent.com")
MAX_BYTES = 25_000_000
NEEDS_ASSET = re.compile(r"NEEDS-ASSET:\s*(https?://\S+)\s*->\s*(\S+)")


def needs_from_output(text: str) -> list[tuple[str, str]]:
    """(url, relative path) pairs a builder asked for in its result."""
    return [(m.group(1).rstrip(".,;"), m.group(2).rstrip(".,;")) for m in NEEDS_ASSET.finditer(text or "")]


def fetch_asset(url: str, repo: Path, rel_path: str, *, timeout: float = 120.0) -> dict:
    """Download from an allowlisted host into the repository (never outside it), record sha256 and source in docs/assets/ASSETS.md."""
    host = re.sub(r"^https?://", "", url).split("/", 1)[0].lower()
    if not any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS):
        raise ValueError(f"host {host!r} is not in the asset allowlist ({', '.join(ALLOWED_HOSTS)})")
    repo = Path(repo).resolve()
    dest = (repo / rel_path).resolve()
    if repo not in dest.parents:
        raise ValueError("destination escapes the repository")
    req = urllib.request.Request(url, headers={"User-Agent": "mix-agents asset fetch"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"asset over {MAX_BYTES // 1_000_000} MB")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    rec = repo / "docs" / "assets" / "ASSETS.md"
    rec.parent.mkdir(parents=True, exist_ok=True)
    if not rec.exists():
        rec.write_text("# Vendored assets (fetched by the operator; builders have no network)\n\n| path | source | sha256 | bytes |\n|---|---|---|---|\n")
    line = f"| {dest.relative_to(repo).as_posix()} | {url} | {digest} | {len(data)} |\n"
    body = rec.read_text()
    if line not in body:
        rec.write_text(body.rstrip("\n") + "\n" + line)
    return {"path": dest.relative_to(repo).as_posix(), "sha256": digest, "bytes": len(data), "record": rec.relative_to(repo).as_posix()}
