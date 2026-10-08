"""Vendor the Delivery (Project & Delivery Management) department's third-party texts (GitHub Projects docs, DORA site content, the Scrum Guide) at pinned commits / dated URL fetches.

Reads mix_agents/departments/delivery/VENDORED.yaml (source repo, pinned sha, files or directory globs, licence path)
and writes the files under rubrics/vendor/<name>/ with each source's LICENSE beside it.
Uses `gh api` (authenticated GitHub CLI) so no token handling happens here. Re-run after bumping a sha.

    uv run python scripts/vendor_delivery_assets.py            # fetch everything in VENDORED.yaml
    uv run python scripts/vendor_delivery_assets.py --check    # only report what is missing
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "mix_agents" / "departments" / "delivery"
MANIFEST = DESIGN / "VENDORED.yaml"


def gh_json(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"gh api {path} failed: {r.stderr.strip()[:200]}")
    return json.loads(r.stdout)


def fetch_blob(repo: str, path: str, ref: str) -> bytes:
    d = gh_json(f"repos/{repo}/contents/{path}?ref={ref}")
    if d.get("encoding") != "base64":
        raise SystemExit(f"unexpected encoding for {repo}/{path}")
    return base64.b64decode(d["content"])


def tree_paths(repo: str, ref: str) -> list[str]:
    d = gh_json(f"repos/{repo}/git/trees/{ref}?recursive=1")
    return [t["path"] for t in d["tree"] if t["type"] == "blob"]


def vendor_source(name: str, src: dict, check: bool) -> int:
    repo, sha = src["repo"], src["sha"]
    dest = DESIGN / src["dest"]
    wrote = 0
    files: list[tuple[str, Path]] = []
    if src.get("license_text"):
        # repositories without a LICENSE file: the licence as stated on the site, recorded verbatim beside the copy
        if not (dest / "LICENSE").exists() or not check:
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "LICENSE").write_text(src["license_text"])
    else:
        files.append((src.get("license", "LICENSE"), dest / "LICENSE"))
    for f in src.get("files", []):
        files.append((f, dest / Path(f).name if not src.get("keep_paths") else dest / f))
    if src.get("tree_prefix"):
        prefix, pick = src["tree_prefix"], src.get("pick", "DESIGN.md")
        for pth in tree_paths(repo, sha):
            if pth.startswith(prefix) and pth.endswith("/" + pick):
                slug = pth[len(prefix):].split("/")[0]
                files.append((pth, dest / slug / pick))
    for remote, local in files:
        if local.exists() and check:
            continue
        if check:
            print(f"missing: {local.relative_to(ROOT)}"); wrote += 1; continue
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(fetch_blob(repo, remote, sha)); wrote += 1
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "SOURCE.txt").write_text(f"{name}\nrepo: https://github.com/{repo}\ncommit: {sha}\nlicence: see LICENSE in this directory\n")
    return wrote


def vendor_url_text(name: str, src: dict, check: bool) -> int:
    """A page without a repository (the Scrum Guide): fetched from its URL, HTML stripped to plain text, stored with the licence
    statement the page carries and the fetch date. CC BY-SA requires attribution and share-alike; the text is kept unmodified
    apart from tag removal."""
    import html as _html
    import re
    import urllib.request
    dest = DESIGN / src["dest"]
    target = dest / src["file"]
    if check:
        if target.exists():
            return 0
        print(f"missing: {target.relative_to(ROOT)}"); return 1
    req = urllib.request.Request(src["url"], headers={"User-Agent": "Mozilla/5.0 (mix-agents vendoring)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read().decode("utf-8", errors="replace")
    body = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", "", raw)
    text = _html.unescape(re.sub(r"<[^>]+>", "\n", body))
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    dest.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (dest / "LICENSE").write_text(src["license_text"])
    import datetime
    (dest / "SOURCE.txt").write_text(f"{name}\nurl: {src['url']}\nfetched: {datetime.date.today().isoformat()}\nlicence: see LICENSE in this directory\n")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); ap.add_argument("--only")
    a = ap.parse_args()
    man = yaml.safe_load(MANIFEST.read_text())
    total = 0
    for name, src in man["sources"].items():
        if a.only and name != a.only:
            continue
        n = vendor_source(name, src, a.check)
        print(f"{name}: {'missing' if a.check else 'wrote'} {n} file(s)")
        total += n
    for name, src in (man.get("url_text") or {}).items():
        if a.only and name != a.only:
            continue
        n = vendor_url_text(name, src, a.check)
        print(f"{name}: {'missing' if a.check else 'wrote'} {n} file(s)")
        total += n
    return 1 if (a.check and total) else 0


if __name__ == "__main__":
    sys.exit(main())
