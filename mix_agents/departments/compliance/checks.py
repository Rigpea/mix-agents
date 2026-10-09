"""Compliance mechanical checks (department.yaml tool): accessibility rules on markup (WCAG 2.2 A/AA, the subset a static scan
can see), privacy rules on code (personal data in logs and URLs, plaintext password fields, missing data inventory), licensing
rules (LICENSE present, declared licence is an SPDX id, vendored code licensed), the applicability document, plus an advisory
axe-core run on static HTML pages through headless Chrome when both are available (serious/critical printed as MATERIAL).
Exit 1 = MATERIAL. Usage: python -m mix_agents.departments.compliance.checks [root]"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MARKUP = {".html", ".htm", ".jinja", ".jinja2", ".j2", ".jsx", ".tsx", ".vue", ".svelte"}
CODE = {".py", ".js", ".ts", ".mjs", ".cjs"}
SKIP_PARTS = {".venv", "node_modules", "rubrics", "vendor", "third_party", "vendored", "_dispute", "_contract", ".git", "dist", "build", "site-packages"}
PII = r"(?:email|e_mail|phone|phone_number|mobile|ssn|social_security|national_id|passport|date_of_birth|dob|birthdate|credit_card|card_number|cvv|iban|address|street|postcode|zip_code|ip_address|ip_addr|password|passwd|secret|token|api_key)"
PII_FIELD = re.compile(r"\b(email|phone|phone_number|ssn|social_security|national_id|passport|date_of_birth|dob|birthdate|credit_card|card_number|iban|street|postcode|zip_code|ip_address|password)\s*[:=]\s*(?:Column|mapped_column|Field|str\b|Optional\[str\]|EmailStr|String|models\.\w+Field|z\.string|String\(|Text\()", re.I)
LOG_CALL = re.compile(r"\b(?:logger|logging|log|console|LOG)\.(?:debug|info|warning|warn|error|critical|exception|log)\s*\(|\bprint\s*\(")
PII_REF = re.compile(rf"(?:\.\s*{PII}\b|\{{[^}}]*\b{PII}\b[^}}]*\}}|\[\s*[\"']{PII}[\"']\s*\]|\b{PII}\s*=\s*[\w.]+\s*[,)])", re.I)
ROUTE = re.compile(r"""(?:@\w+\.(?:get|post|put|patch|delete|route|api_route)|router\.(?:get|post|put|patch|delete)|app\.(?:get|post|put|patch|delete))\(\s*["']([^"']+)["']""")
PII_PATH = re.compile(rf"[{{<:]\s*{PII}\b", re.I)
PLAINTEXT_PW = re.compile(r"\b(password|passwd)\s*[:=]\s*(?:Column\(\s*(?:String|Text)|mapped_column\(\s*(?:String|Text)|str\b|Optional\[str\]|models\.(?:Char|Text)Field|String\(|Text\()", re.I)
IMG = re.compile(r"<img\b[^>]*>", re.I | re.S)
HTML_TAG = re.compile(r"<html\b[^>]*>", re.I)
INPUT = re.compile(r"<(input|select|textarea)\b[^>]*>", re.I | re.S)
EMPTY_LINK = re.compile(r"<a\b[^>]*>\s*(?:<img\b[^>]*alt\s*=\s*[\"']\s*[\"'][^>]*>\s*)?</a>", re.I | re.S)
EMPTY_BUTTON = re.compile(r"<button\b[^>]*>\s*(?:<(?:svg|img|i|span)\b[^>]*>\s*(?:</(?:svg|i|span)>)?\s*)?</button>", re.I | re.S)
TABINDEX = re.compile(r"tabindex\s*=\s*[\"']?\s*([1-9]\d*)", re.I)
CLICK_DIV = re.compile(r"<(div|span|p|li|td|img)\b[^>]*\b(?:onclick|@click|v-on:click|on:click)\s*=", re.I)
CLICK_DIV_JSX = re.compile(r"<(div|span|p|li|td)\b[^>]*\bonClick\s*=", re.S)
AUTOPLAY = re.compile(r"<(video|audio)\b[^>]*\bautoplay\b[^>]*>", re.I | re.S)
NO_ZOOM = re.compile(r"<meta\b[^>]*name\s*=\s*[\"']viewport[\"'][^>]*content\s*=\s*[\"'][^\"']*(?:user-scalable\s*=\s*(?:no|0)|maximum-scale\s*=\s*1(?:\.0)?\b)", re.I)
OUTLINE_NONE = re.compile(r"outline\s*:\s*(?:none|0)\b", re.I)
FOCUS_STYLE = re.compile(r":focus(?:-visible)?\b", re.I)
PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum)\b", re.I)
APPLICABILITY_HEADINGS = ["Scope", "Personal data", "Jurisdictions", "Special categories", "Accessibility", "Licensing", "Decisions", "Open questions"]
INVENTORY_WORDS = ["purpose", "retention"]
_MEDIA_SRC = re.compile(r"<(?:video|audio|source|iframe|track)\b[^>]*>", re.I | re.S)
SPDX_JSON = Path(__file__).resolve().parent / "rubrics" / "vendor" / "spdx-license-list" / "licenses.json"
NPM_LICENSE_OK = {"UNLICENSED"}


def _line(src: str, pos: int) -> int:
    return src.count("\n", 0, pos) + 1


def _nested_repos(root: Path) -> list[Path]:
    """Directories below root that are repositories of their own (worktrees, checkouts): scanned by their own harness, not ours."""
    return [g.parent for g in root.rglob(".git") if g.parent != root and not (set(g.parent.parts) & SKIP_PARTS)]


def _files(root: Path, exts: set[str]) -> list[Path]:
    nested = _nested_repos(root)
    out = []
    for p in root.rglob("*"):
        if p.suffix.lower() in exts and p.is_file() and not (set(p.parts) & SKIP_PARTS) and not p.name.startswith("_") \
                and not any(n in p.parents for n in nested):
            out.append(p)
    return sorted(out)


def _attr(tag: str, name: str) -> str | None:
    m = re.search(rf"\b{name}\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", tag, re.I)
    if not m:
        return None
    return next(g for g in m.groups() if g is not None)


def _has_attr(tag: str, name: str) -> bool:
    return re.search(rf"\b{name}\s*(?:=|\s|/?>)", tag, re.I) is not None


def scan_markup(root: Path) -> list[dict]:
    out: list[dict] = []
    for p in _files(root, MARKUP):
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        f = lambda m, rule, msg: out.append({"file": rel, "line": _line(src, m.start()), "rule": rule, "message": msg})  # noqa: E731
        for m in IMG.finditer(src):
            if not _has_attr(m.group(0), "alt") and "aria-hidden" not in m.group(0) and "{...}" not in m.group(0):
                f(m, "A11Y-IMG-ALT", "<img> without alt (alt=\"\" when decorative) [SC 1.1.1]")
        for m in HTML_TAG.finditer(src):
            if not _has_attr(m.group(0), "lang"):
                f(m, "A11Y-HTML-LANG", "<html> without lang [SC 3.1.1]")
            if not re.search(r"<title\b", src, re.I):
                f(m, "A11Y-TITLE", "document has no <title> [SC 2.4.2]")
        labelled_ids = set(re.findall(r"<label\b[^>]*\bfor\s*=\s*[\"']([^\"']+)[\"']", src, re.I)) | set(
            re.findall(r"\b(?:htmlFor|for)\s*=\s*[\"']([^\"']+)[\"']", src))
        for m in INPUT.finditer(src):
            tag = m.group(0)
            typ = (_attr(tag, "type") or "text").lower()
            if m.group(1).lower() == "input" and typ in {"hidden", "submit", "button", "reset", "image"}:
                continue
            if any(_has_attr(tag, a) for a in ("aria-label", "aria-labelledby", "title")):
                continue
            iid = _attr(tag, "id")
            if iid and iid in labelled_ids:
                continue
            before = src[max(0, m.start() - 400):m.start()]
            opened = before.rfind("<label")
            if opened != -1 and "</label>" not in before[opened:]:
                continue
            f(m, "A11Y-INPUT-LABEL", f"<{m.group(1)}> {('id=' + iid) if iid else 'without id'} has no label, aria-label or aria-labelledby [SC 3.3.2, 4.1.2]")
        for m in EMPTY_LINK.finditer(src):
            if not _has_attr(m.group(0), "aria-label") and "aria-labelledby" not in m.group(0):
                f(m, "A11Y-EMPTY-LINK", "link with no accessible name [SC 2.4.4]")
        for m in EMPTY_BUTTON.finditer(src):
            if not _has_attr(m.group(0), "aria-label") and "aria-labelledby" not in m.group(0):
                f(m, "A11Y-EMPTY-BUTTON", "button with no accessible name [SC 4.1.2]")
        for m in TABINDEX.finditer(src):
            f(m, "A11Y-TABINDEX", f"positive tabindex={m.group(1)} reorders focus [SC 2.4.3]")
        for m in list(CLICK_DIV.finditer(src)) + (list(CLICK_DIV_JSX.finditer(src)) if p.suffix in {".jsx", ".tsx"} else []):
            tag = src[m.start():src.find(">", m.start()) + 1]
            if not (_has_attr(tag, "role") and (_has_attr(tag, "tabindex") or _has_attr(tag, "tabIndex"))):
                f(m, "A11Y-CLICK-DIV", f"click handler on <{m.group(1)}> without role and tabindex (use <button>) [SC 2.1.1]")
        for m in AUTOPLAY.finditer(src):
            if not _has_attr(m.group(0), "muted"):
                f(m, "A11Y-AUTOPLAY", f"<{m.group(1)}> autoplays with sound [SC 1.4.2]")
        for m in NO_ZOOM.finditer(src):
            f(m, "A11Y-NO-ZOOM", "viewport meta disables zoom [SC 1.4.4]")
        out += _outline_findings(rel, src)
    for p in _files(root, {".css", ".scss"}):
        out += _outline_findings(str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace"))
    return out


def _outline_findings(rel: str, src: str) -> list[dict]:
    if not OUTLINE_NONE.search(src) or FOCUS_STYLE.search(src):
        return []
    m = OUTLINE_NONE.search(src)
    return [{"file": rel, "line": _line(src, m.start()), "rule": "A11Y-OUTLINE-NONE", "message": "outline removed with no :focus-visible style anywhere in the file [SC 2.4.7]"}]


def scan_code(root: Path) -> tuple[list[dict], bool]:
    """Privacy rules; returns (findings, personal_data_fields_present)."""
    out: list[dict] = []
    pii_present = False
    for p in _files(root, CODE):
        if "tests" in p.parts or "test" in p.parts or p.name.startswith("test_"):
            continue
        rel, src = str(p.relative_to(root)), p.read_text(encoding="utf-8", errors="replace")
        if PII_FIELD.search(src):
            pii_present = True
        for m in PLAINTEXT_PW.finditer(src):
            out.append({"file": rel, "line": _line(src, m.start()), "rule": "PRIV-PLAINTEXT-SECRET-FIELD", "message": "password stored as a plain string field (store a salted slow hash in password_hash)"})
        for m in LOG_CALL.finditer(src):
            end = src.find("\n", m.start())
            stmt = src[m.start():end if end != -1 else len(src)]
            depth = stmt.count("(") - stmt.count(")")
            nxt = end
            while depth > 0 and nxt != -1 and len(stmt) < 600:
                e2 = src.find("\n", nxt + 1)
                stmt += src[nxt:e2 if e2 != -1 else len(src)]
                depth = stmt.count("(") - stmt.count(")")
                nxt = e2
            r = PII_REF.search(stmt)
            if r:
                out.append({"file": rel, "line": _line(src, m.start()), "rule": "PRIV-LOG-PII", "message": f"log/print statement references personal data or a secret ({r.group(0).strip()[:40]!r})"})
        for m in ROUTE.finditer(src):
            if PII_PATH.search(m.group(1)):
                out.append({"file": rel, "line": _line(src, m.start()), "rule": "PRIV-PII-IN-URL", "message": f"route path carries personal data: {m.group(1)}"})
    return out, pii_present


def _spdx_ids() -> set[str]:
    try:
        return {lic["licenseId"] for lic in json.loads(SPDX_JSON.read_text(encoding="utf-8"))["licenses"]}
    except Exception:
        return set()


def _valid_expression(expr: str, ids: set[str]) -> bool:
    if not ids:
        return True
    if expr in NPM_LICENSE_OK or expr.upper().startswith("SEE LICENSE IN "):
        return True
    toks = [t.strip() for t in re.split(r"\s+(?:AND|OR|WITH)\s+|[()]", expr.strip()) if t and t.strip()]
    return bool(toks) and all(t.rstrip("+") in ids or t.startswith(("LicenseRef-", "DocumentRef-")) for t in toks)


def scan_licensing(root: Path) -> list[dict]:
    out: list[dict] = []
    ids = _spdx_ids()
    pyproject, package = root / "pyproject.toml", root / "package.json"
    is_project = pyproject.exists() or package.exists()
    if is_project and not any((root / n).exists() for n in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "LICENCE", "LICENCE.md")):
        out.append({"file": "LICENSE", "line": 1, "rule": "LIC-NO-LICENSE-FILE", "message": "packaged project without a LICENSE file at the root"})
    if pyproject.exists():
        src = pyproject.read_text(encoding="utf-8", errors="replace")
        proj = re.search(r"^\[project\]\n(.*?)(?=^\[|\Z)", src, re.M | re.S)
        if proj:
            body = proj.group(1)
            m = re.search(r"^license\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|\{[^}]*\btext\s*=\s*\"([^\"]+)\"[^}]*\}|\{[^}]*\bfile\s*=\s*\"([^\"]+)\"[^}]*\})", body, re.M)
            cls = re.findall(r"License :: [^\"']+", body)
            if not m and not cls:
                out.append({"file": "pyproject.toml", "line": _line(src, proj.start()), "rule": "LIC-UNDECLARED", "message": "[project] has no license field (use an SPDX id: license = \"MIT\")"})
            elif m and (m.group(1) or m.group(2)) and not _valid_expression(m.group(1) or m.group(2), ids):
                out.append({"file": "pyproject.toml", "line": _line(src, proj.start() + m.start()), "rule": "LIC-UNKNOWN-SPDX", "message": f"license {m.group(1) or m.group(2)!r} is not an SPDX identifier or expression"})
    if package.exists():
        try:
            pkg = json.loads(package.read_text(encoding="utf-8"))
        except Exception:
            pkg = {}
        lic = pkg.get("license")
        if isinstance(lic, dict):
            lic = lic.get("type")
        if pkg and not pkg.get("private") and not lic:
            out.append({"file": "package.json", "line": 1, "rule": "LIC-UNDECLARED", "message": "package.json has no \"license\" (SPDX id, UNLICENSED, or SEE LICENSE IN <file>)"})
        elif lic and not _valid_expression(str(lic), ids):
            out.append({"file": "package.json", "line": 1, "rule": "LIC-UNKNOWN-SPDX", "message": f"license {lic!r} is not an SPDX identifier or expression"})
    for d in root.rglob("*"):
        if not d.is_dir() or d.name not in {"vendor", "third_party", "vendored"} or set(d.parts[:-1]) & (SKIP_PARTS - {"vendor", "third_party", "vendored"}) or "rubrics" in d.parts:
            continue
        subs = [s for s in d.iterdir() if s.is_dir()] or [d]
        for s in subs:
            if any(f.is_file() and not f.name.startswith(".") for f in s.rglob("*")) and not any(f.name.upper().startswith(("LICENSE", "LICENCE", "COPYING")) for f in list(s.iterdir()) + list(d.iterdir())):
                out.append({"file": str(s.relative_to(root)), "line": 1, "rule": "LIC-VENDORED-NO-LICENSE", "message": "vendored directory without a LICENSE beside it"})
    return out


def scan_documents(root: Path, pii_present: bool, has_pages: bool) -> list[dict]:
    out: list[dict] = []
    inv, app = root / "docs" / "compliance" / "data-inventory.md", root / "docs" / "compliance" / "applicability.md"
    if pii_present:
        if not inv.exists():
            out.append({"file": "docs/compliance/data-inventory.md", "line": 1, "rule": "PRIV-PII-NO-INVENTORY", "message": "personal-data fields in code but no data inventory (element, purpose, retention, access, third parties)"})
        else:
            body = inv.read_text(encoding="utf-8", errors="replace")
            for w in INVENTORY_WORDS:
                if w not in body.lower():
                    out.append({"file": "docs/compliance/data-inventory.md", "line": 1, "rule": "PRIV-INVENTORY-INCOMPLETE", "message": f"inventory never mentions {w!r}"})
    if pii_present or has_pages:
        if not app.exists():
            out.append({"file": "docs/compliance/applicability.md", "line": 1, "rule": "COMP-NO-APPLICABILITY", "message": "personal data or user-facing pages present but no applicability document (which regimes apply, owner decisions, open questions)"})
        else:
            body = app.read_text(encoding="utf-8", errors="replace")
            heads = {h.strip().lower() for h in re.findall(r"^#+\s*(.+?)\s*$", body, re.M)}
            for h in APPLICABILITY_HEADINGS:
                if h.lower() not in heads:
                    out.append({"file": "docs/compliance/applicability.md", "line": 1, "rule": "COMP-APPLICABILITY-INCOMPLETE", "message": f"missing heading {h!r}"})
    for doc in (inv, app):
        if doc.exists():
            body = doc.read_text(encoding="utf-8", errors="replace")
            for m in PLACEHOLDER.finditer(body):
                out.append({"file": str(doc.relative_to(root)), "line": _line(body, m.start()), "rule": "COMP-PLACEHOLDER", "message": f"placeholder {m.group(0)!r}"})
    return out


def _chrome() -> str | None:
    for c in (os.environ.get("MIX_CHROME"), shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"):
        if c and Path(c).exists():
            return c
    return None


def _axe_js() -> Path | None:
    cands = [Path(os.environ.get("MIX_AXE_JS", ""))] if os.environ.get("MIX_AXE_JS") else []
    cands += [Path.cwd() / "node_modules" / "axe-core" / "axe.min.js"]
    npx = Path.home() / ".npm" / "_npx"
    if npx.exists():
        cands += sorted(npx.glob("*/node_modules/axe-core/axe.min.js"), key=lambda p: p.stat().st_mtime, reverse=True)
    return next((c for c in cands if c.is_file()), None)


def _page_label(page: Path, root: Path) -> str:
    try:
        return str(page.relative_to(root))
    except ValueError:
        return f"rendered:{page.name}"       # pages rendered from a manifest live in a temporary directory outside the project


def axe_scan(root: Path, pages: list[Path], limit: int = 6, timeout_s: int = 60) -> dict:
    """Run axe-core inside headless Chrome (no driver needed): the page is copied, axe.min.js and a runner are appended, Chrome's
    --dump-dom prints the DOM after the virtual-time budget, and the results are read back from a data attribute. Media and iframe
    sources are stripped from the copy (measured 2026-10-07: a <video autoplay> kept virtual time paused and axe never reported);
    autoplay with sound is the static rule A11Y-AUTOPLAY's job."""
    chrome, axe = _chrome(), _axe_js()
    if not chrome:
        return {"skipped": "no Chrome/Chromium found (set MIX_CHROME)"}
    if not axe:
        return {"skipped": "axe.min.js not found (npx @axe-core/cli once, or set MIX_AXE_JS)"}
    results = []
    with tempfile.TemporaryDirectory(prefix="mix-axe-") as td:
        for page in pages[:limit]:
            html = page.read_text(encoding="utf-8", errors="replace")
            runner = (f'<script src="file://{axe}"></script><script>axe.run(document, {{resultTypes: ["violations"]}}).then(r => {{'
                      'document.documentElement.setAttribute("data-axe", JSON.stringify(r.violations.map(v => ({id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.length, targets: v.nodes.slice(0,3).map(n => n.target.join(" "))}))));'
                      '}).catch(e => document.documentElement.setAttribute("data-axe-error", String(e)));</script>')
            tmp = Path(td) / page.name
            html = _MEDIA_SRC.sub(lambda m: re.sub(r"\s(?:src|autoplay|poster)(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?", "", m.group(0)), html)
            if "</body>" in html.lower():
                i = html.lower().rfind("</body>")
                html = html[:i] + runner + html[i:]
            else:
                html += runner
            tmp.write_text(html, encoding="utf-8")
            try:
                r = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--allow-file-access-from-files", "--virtual-time-budget=8000",
                                    "--run-all-compositor-stages-before-draw", "--dump-dom", f"file://{tmp}"],
                                   capture_output=True, text=True, timeout=timeout_s, cwd=td)
            except (subprocess.TimeoutExpired, OSError) as e:
                results.append({"page": _page_label(page, root), "error": f"chrome: {e.__class__.__name__}"})
                continue
            m = re.search(r'data-axe="([^"]*)"', r.stdout)
            if not m:
                err = re.search(r'data-axe-error="([^"]*)"', r.stdout)
                results.append({"page": _page_label(page, root), "error": (err.group(1) if err else "axe produced no result")[:200]})
                continue
            import html as _html
            results.append({"page": _page_label(page, root), "violations": json.loads(_html.unescape(m.group(1)))})
    return {"pages": results, "scanned": min(len(pages), limit), "total": len(pages)}


RENDERED_DIRS = ("design/ui-checks", "docs/compliance/pages")
_TEMPLATE_MARK = re.compile(r"\{%|\{\{|<\?php|\$\{")


def render_manifest_pages(root: Path, out_dir: Path, *, timeout_s: int = 180) -> list[Path]:
    """A project that renders its pages itself declares `compliance/pages.toml` with `entry_point = "module:function"`; the
    function `render_pages(out_dir)` writes fully rendered HTML (with the document shell) into out_dir. Run in the project's own
    environment (its venv), never imported into the fleet. Returns the rendered files, or [] when there is no manifest."""
    manifest = root / "compliance" / "pages.toml"
    if not manifest.exists():
        return []
    try:
        import tomllib
        doc = tomllib.loads(manifest.read_text(encoding="utf-8"))
        ep = doc.get("entry_point") or (doc.get("render") or {}).get("entry_point") or ""   # top level or [render]
    except Exception:  # noqa: BLE001
        return []
    if not re.match(r"^[\w.]+:[\w]+$", ep):
        return []
    mod, fn = ep.split(":")
    from mix_agents.tools.sandbox import workspace_python
    out_dir.mkdir(parents=True, exist_ok=True)
    code = f"import importlib, sys; sys.path.insert(0, {str(root)!r}); m = importlib.import_module({mod!r}); getattr(m, {fn!r})({str(out_dir)!r})"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENROUTER_", "ANTHROPIC_", "OPENAI_", "CODEX_"))}
    env["PYTHONPATH"] = str(root)
    try:
        subprocess.run([workspace_python(root), "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return []
    return sorted(out_dir.glob("*.html"))


def pages_for_axe(root: Path) -> list[Path]:
    """Pages axe can judge: rendered HTML. Server-rendered projects keep rendered copies under design/ui-checks/ or
    docs/compliance/pages/ (used first); otherwise static .html files outside docs/, never template sources (2026-10-08: Jinja
    templates scanned as pages produced false lang/title/main findings that failed a correct build)."""
    for d in RENDERED_DIRS:
        rendered = sorted(p for p in (root / d).glob("*.html")) if (root / d).is_dir() else []
        if rendered:
            return rendered
    out = []
    for p in _files(root, {".html", ".htm"}):
        if "docs" in p.parts[:1]:
            continue
        try:
            head = p.read_text(encoding="utf-8", errors="replace")[:20000]
        except OSError:
            continue
        if _TEMPLATE_MARK.search(head):
            continue
        out.append(p)
    return out


def scan(root: Path, run_axe: bool = False) -> tuple[list[dict], dict]:
    findings = scan_markup(root)
    code, pii = scan_code(root)
    findings += code
    findings += scan_licensing(root)
    rendered_dir = Path(tempfile.mkdtemp(prefix="mix-rendered-pages-"))    # outside the project: no untracked files left behind
    pages = render_manifest_pages(root, rendered_dir) or pages_for_axe(root)
    findings += scan_documents(root, pii, bool(pages) or bool(_files(root, MARKUP - {".html", ".htm"})))
    limit = int(os.environ.get("MIX_AXE_PAGE_LIMIT", "12") or 12)
    axe = axe_scan(root, pages, limit=limit) if run_axe and pages else ({"skipped": "no static HTML pages (templates are skipped; render pages into design/ui-checks/ or docs/compliance/pages/)"} if run_axe else {"skipped": "not requested"})
    for pg in axe.get("pages", []):
        for v in pg.get("violations", []):
            if v.get("impact") in {"serious", "critical"}:
                findings.append({"file": pg["page"], "line": 1, "rule": f"AXE-{v['id']}", "message": f"{v['impact']}: {v['help']} ({v['nodes']} node(s): {'; '.join(v['targets'])})"})
    return findings, axe


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    root = (Path(args[0]) if args else Path(".")).resolve()
    findings, axe = scan(root, run_axe="--no-axe" not in argv)
    for f in findings:
        print(f"{f['file']}:{f['line']} {f['rule']} {f['message']}")
    if axe.get("skipped"):
        print(f"axe: skipped ({axe['skipped']})")
    else:
        for pg in axe.get("pages", []):
            if pg.get("error"):
                print(f"axe {pg['page']}: error {pg['error']}")
            else:
                vs = pg.get("violations", [])
                print(f"axe {pg['page']}: {len(vs)} violation(s)" + ("; " + ", ".join(f"{v['id']}[{v['impact']}]x{v['nodes']}" for v in vs) if vs else ""))
        if axe.get("total", 0) > axe.get("scanned", 0):
            print(f"axe: {axe['total'] - axe['scanned']} page(s) not scanned (limit {axe['scanned']})")
    print(f"compliance checks: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
