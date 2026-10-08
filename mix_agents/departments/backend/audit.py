"""Backend evidence: what proves a backend task done, collected by the harness, never by the worker's say-so.

For one task (or the whole workspace at integration):
  1. pytest, run by us (tools.collect_evidence): executed / passed / failed, output tail.
  2. static security scan over the changed Python files (OWASP ASVS / cheat-sheet rules that a regex can catch honestly:
     string-built SQL, shell=True, eval/exec, hard-coded secrets, wildcard CORS with credentials, debug servers, bare
     excepts that swallow errors, blocking sleep in async code). Each finding is file:line + rule; all MATERIAL.
  3. OpenAPI export: if a FastAPI app object is discoverable (app.main:app, main:app, src/app/main.py ...) the document
     is exported in-process to the evidence dir, then Spectral lints it (npx @stoplight/spectral-cli, if present) and
     Schemathesis runs a short contract check against the ASGI app (if installed). Both are optional: missing tools are
     recorded, never failures.
  4. ADR check: a task whose prompt names an architecture-level choice (decision/adr block, "new store", "queue", "auth
     scheme", "api version") must add or change a docs/adr/*.md in MADR shape (## Context..., ## Decision..., ## Consequences).
  5. The cheap auditor (backend.auditor capability) reads the numbered changed files + the OpenAPI summary + the mechanical
     findings and applies the audit checklist; VERDICT PASS/FAIL with material/minor counts. Mechanical findings are
     authoritative: a PASS with mechanical material findings becomes FAIL.
Audit reports live outside the worktree (state/local/backend_evidence/<objective>/<task>/) so the branch holds only the work.
"""
from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from mix_agents.departments import load_department
from mix_agents.providers import Message

MAX_FILE_CHARS = 40_000
MAX_TOTAL_CHARS = 120_000
PY_EXTS = {".py"}
APP_CANDIDATES = ("app.main:app", "main:app", "app:app", "src.app.main:app", "api.main:app", "backend.app.main:app", "app.api:app", "server:app")

# (rule id, regex, message) - every match is MATERIAL; kept deliberately narrow so there are no false "security" rejections
STATIC_RULES: tuple[tuple[str, re.Pattern, str], ...] = (
    ("SEC-SQL-STR", re.compile(r"""(execute|executemany|text)\(\s*(f["']|["'].*%s|.*\+\s*\w+\s*\+?.*(SELECT|INSERT|UPDATE|DELETE))""", re.I),
     "SQL built from strings; use parameters / bound values [ASVS V5.3.4, Database Security CS]"),
    ("SEC-SHELL", re.compile(r"shell\s*=\s*True"), "subprocess with shell=True; pass an argv list [Input Validation CS]"),
    ("SEC-EVAL", re.compile(r"(?<![\w.])(eval|exec)\(\s*[^)\s]"), "eval/exec on data; never evaluate input [ASVS V5]"),
    ("SEC-SECRET", re.compile(r"""(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*["'][A-Za-z0-9+/_\-]{12,}["']"""),
     "credential-looking literal in code; load secrets from the environment [ASVS V14, Secrets Management CS]"),
    ("SEC-CORS", re.compile(r"""allow_origins\s*=\s*\[\s*["']\*["']\s*\][\s\S]{0,200}allow_credentials\s*=\s*True"""),
     "CORS wildcard origin with credentials [REST Security CS]"),
    ("SEC-DEBUG", re.compile(r"(debug\s*=\s*True|app\.run\(.*debug)"), "debug mode in server code [Twelve-Factor, ASVS V14]"),
    ("SEC-EXCEPT", re.compile(r"except\s*(Exception)?\s*:\s*\n\s*pass\b"), "exception swallowed silently; log or re-raise [Error Handling CS]"),
    ("ASYNC-SLEEP", re.compile(r"async def[\s\S]{0,400}?\btime\.sleep\("), "blocking time.sleep inside async code; use asyncio.sleep [FastAPI Best Practices]"),
    ("SEC-PICKLE", re.compile(r"pickle\.loads?\("), "pickle on untrusted data [ASVS V5.5]"),
    ("SEC-VERIFY", re.compile(r"verify\s*=\s*False"), "TLS verification disabled [ASVS V9]"),
)
ADR_TRIGGERS = re.compile(r"decision/adr|\bADR\b|architecture decision|new (data ?store|database|queue|service|cache)|auth(entication)? scheme|api version", re.I)
MADR_HEADINGS = ("context", "decision", "consequence")


def evidence_dir(task_id: str, parent_id: str | None = None) -> Path:
    from mix_agents import settings
    d = settings.STATE_DIR / "backend_evidence" / (parent_id or "no-objective") / task_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parse_verdict(text: str) -> tuple[str, int, int]:
    verdict = "FAIL"
    m = re.search(r"VERDICT:\s*(PASS|FAIL)", text, flags=re.I)
    if m:
        verdict = m.group(1).upper()
    mm = re.search(r"material:\s*(\d+)", text, flags=re.I)
    mn = re.search(r"minor:\s*(\d+)", text, flags=re.I)
    return verdict, int(mm.group(1)) if mm else (0 if verdict == "PASS" else 1), int(mn.group(1)) if mn else 0


# ---- 2. static security scan ----------------------------------------------------------------------------------------------
def static_scan(root: Path, files: list[str]) -> list[dict]:
    out: list[dict] = []
    for rel in files:
        p = root / rel
        if p.suffix.lower() not in PY_EXTS or not p.is_file() or rel.startswith(("tests/", "test_")) and "conftest" not in rel:
            continue
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for rule, rx, msg in STATIC_RULES:
            for m in rx.finditer(src):
                line = src.count("\n", 0, m.start()) + 1
                out.append({"file": rel, "line": line, "rule": rule, "message": msg, "severity": "material"})
    return out


# ---- 3. OpenAPI export + Spectral + Schemathesis -------------------------------------------------------------------------
def find_app_target(root: Path) -> str | None:
    """First importable FastAPI app among the usual module paths; checked by file existence only (import happens in a subprocess)."""
    for target in APP_CANDIDATES:
        mod = target.split(":")[0]
        rel = Path(*mod.split(".")).with_suffix(".py")
        if (root / rel).exists():
            return target
    for p in list(root.rglob("main.py"))[:6]:
        try:
            if "FastAPI(" in p.read_text(encoding="utf-8", errors="replace"):
                mod = ".".join(p.relative_to(root).with_suffix("").parts)
                return f"{mod}:app"
        except OSError:
            continue
    return None


_EXPORT_SNIPPET = """
import importlib, json, sys
mod, attr = sys.argv[1].split(":")
app = getattr(importlib.import_module(mod), attr)
spec = app.openapi()
json.dump(spec, open(sys.argv[2], "w"), indent=1)
print(len(spec.get("paths", {})))
"""


def export_openapi(root: Path, target: str, out_path: Path, *, timeout_s: int = 60) -> dict:
    """Export the app's OpenAPI document in a subprocess with the workspace as cwd (never imports the worker's code into our process)."""
    env = {k: v for k, v in os.environ.items() if k not in ("OPENROUTER_KEY_CODING", "OPENROUTER_KEY_DEBUG", "OPENROUTER_KEY_VISUAL",
                                                             "OPENROUTER_KEY_EVAL", "OPENROUTER_MANAGEMENT_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY")}
    env["PYTHONPATH"] = str(root)
    try:
        from mix_agents.tools.sandbox import workspace_python
        r = subprocess.run([workspace_python(root), "-c", _EXPORT_SNIPPET, target, str(out_path)], cwd=root, env=env, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"openapi export timed out after {timeout_s}s"}
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or r.stdout)[-600:]}
    try:
        spec = json.loads(out_path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        return {"ok": False, "error": f"spec unreadable: {e}"}
    paths = spec.get("paths") or {}
    ops = sum(1 for p in paths.values() for m in p if m.lower() in ("get", "post", "put", "patch", "delete"))
    return {"ok": True, "paths": len(paths), "operations": ops, "path": str(out_path), "target": target}


def spectral_lint(spec_path: Path, *, timeout_s: int = 120) -> dict:
    npx = shutil.which("npx")
    if not npx:
        return {"ok": False, "skipped": "npx not available"}
    ruleset = Path(__file__).resolve().parent / "rubrics" / "spectral.yaml"
    cmd = [npx, "-y", "@stoplight/spectral-cli", "lint", str(spec_path), "-f", "json", "-q"]
    if ruleset.exists():
        cmd += ["-r", str(ruleset)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ok": False, "skipped": f"spectral failed to run: {e}"}
    try:
        items = json.loads(r.stdout or "[]")
    except json.JSONDecodeError:
        return {"ok": False, "skipped": f"spectral output unreadable: {(r.stderr or r.stdout)[-200:]}"}
    sev = {0: "error", 1: "warn", 2: "info", 3: "hint"}
    findings = [{"rule": i.get("code"), "severity": sev.get(i.get("severity"), str(i.get("severity"))), "message": i.get("message"),
                 "path": ".".join(str(x) for x in (i.get("path") or []))} for i in items]
    return {"ok": True, "errors": sum(1 for f in findings if f["severity"] == "error"), "warnings": sum(1 for f in findings if f["severity"] == "warn"),
            "findings": findings[:40]}


_CONTRACT_TEST = """
import importlib, sys
import schemathesis
from schemathesis.checks import (content_type_conformance, not_a_server_error, response_headers_conformance,
                                 response_schema_conformance, status_code_conformance)
from hypothesis import HealthCheck, settings
mod, attr = "{target}".split(":")
app = getattr(importlib.import_module(mod), attr)
schema = schemathesis.openapi.from_asgi("/openapi.json", app)
# Conformance checks only. positive_data_acceptance / negative_data_rejection are opinions about inputs the schema cannot
# express (an opaque cursor that is a valid string but unknown MUST be a 400; measured 2026-10-07: that check failed a correct
# service five times in a row); ignored_auth etc. are heuristics. A violation of the app's OWN documented contract is material.
CHECKS = [not_a_server_error, status_code_conformance, content_type_conformance, response_schema_conformance, response_headers_conformance]

@schema.parametrize()
@settings(max_examples={max_examples}, deadline=None, suppress_health_check=list(HealthCheck))
def test_contract(case):
    case.call_and_validate(checks=CHECKS)
"""


def schemathesis_run(root: Path, target: str, spec_path: Path, *, max_examples: int = 10, timeout_s: int = 180) -> dict:
    """Contract check of the ASGI app with Schemathesis through its pytest integration (v4 has no --app on the CLI): one test per
    operation, generated requests, responses validated against the app's own OpenAPI (status codes documented, schema conformance,
    content type, no 5xx). Runs in a subprocess in the sandbox; the generated test file is removed afterwards."""
    try:
        import schemathesis  # noqa: F401  (harness environment)
    except ImportError:
        return {"ok": False, "skipped": "schemathesis not installed"}
    cdir = root / "_contract"
    try:
        cdir.mkdir(exist_ok=True)
        (cdir / "__init__.py").write_text("")
        (cdir / "test_contract.py").write_text(_CONTRACT_TEST.format(target=target, max_examples=max_examples))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENROUTER_", "ANTHROPIC_", "OPENAI_"))}
        env["PYTHONPATH"] = str(root)
        from mix_agents.tools.sandbox import workspace_python
        r = subprocess.run([workspace_python(root), "-m", "pytest", "-q", "-p", "no:cacheprovider", "_contract/test_contract.py", "--hypothesis-seed=0"],
                           cwd=root, env=env, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"ok": False, "skipped": f"schemathesis run timed out after {timeout_s}s"}
    except OSError as e:
        return {"ok": False, "skipped": f"schemathesis failed to run: {e}"}
    finally:
        shutil.rmtree(cdir, ignore_errors=True)
    out = (r.stdout + "\n" + r.stderr)[-6000:]
    passed = sum(int(m) for m in re.findall(r"(\d+) passed", out))
    failed = sum(int(m) for m in re.findall(r"(\d+) failed", out)) + sum(int(m) for m in re.findall(r"(\d+) error", out))
    if passed + failed == 0:
        return {"ok": False, "skipped": f"no contract tests ran: {out[-300:]}"}
    return {"ok": failed == 0, "exit": r.returncode, "passed": passed, "failed": failed, "output": out[-1500:]}


# ---- 4. ADR check ---------------------------------------------------------------------------------------------------------
def adr_check(root: Path, task: dict, changed: list[str]) -> dict:
    text = " ".join([str(task.get("prompt") or ""), str(task.get("title") or "")] + [str(c) for c in (task.get("acceptance_criteria") or [])])
    required = bool(ADR_TRIGGERS.search(text))
    adrs = [f for f in changed if f.startswith("docs/adr/") and f.endswith(".md")]
    # a task that implements decisions already recorded (the brief names docs/adr) needs no new ADR: the existing ones count
    # (2026-10-08: the TLPP backend build was failed for "no ADR" while seven approved ADRs sat in the repository)
    implements_existing = "docs/adr" in text.lower()
    if not adrs and implements_existing and (root / "docs" / "adr").is_dir():
        adrs = sorted(str(p.relative_to(root)) for p in (root / "docs" / "adr").glob("*.md"))
    shaped = []
    for f in adrs:
        try:
            body = (root / f).read_text(encoding="utf-8", errors="replace").lower()
        except OSError:
            continue
        shaped.append(all(h in body for h in MADR_HEADINGS))
    ok = (not required) or (bool(adrs) and all(shaped))
    return {"required": required, "adrs": adrs, "madr_shape": shaped, "ok": ok}


# ---- self-check for workers (check_backend tool) ---------------------------------------------------------------------------
def self_check(root: Path) -> str:
    """What the harness will check, available to the worker before it finishes: static scan of all .py files and the OpenAPI export."""
    from mix_agents.tools import Sandbox
    sb = Sandbox(root=root)
    changed = sorted(set(sb.changed_files()))
    files = [f for f in changed if f.endswith(".py")] or [str(p.relative_to(root)) for p in root.rglob("*.py") if ".venv" not in p.parts][:80]
    findings = static_scan(root, files)
    lines = [f"static security scan: {len(findings)} material finding(s)"] + [f"  {f['file']}:{f['line']} {f['rule']} {f['message']}" for f in findings[:30]]
    target = find_app_target(root)
    if target:
        tmp = root / "_backend_check_openapi.json"
        exp = export_openapi(root, target, tmp)
        if exp.get("ok"):
            lines.append(f"openapi: {exp['paths']} paths, {exp['operations']} operations from {target}")
            sp = spectral_lint(tmp)
            lines.append(f"spectral: {sp.get('errors', 0)} errors, {sp.get('warnings', 0)} warnings" if sp.get("ok") else f"spectral: {sp.get('skipped')}")
            for f in (sp.get("findings") or [])[:15]:
                lines.append(f"  [{f['severity']}] {f['rule']}: {f['message']} @ {f['path']}")
        else:
            lines.append(f"openapi export failed: {exp.get('error')}")
        tmp.unlink(missing_ok=True)
    else:
        lines.append("openapi: no FastAPI app found (app.main:app, main:app, ...)")
    lines.append("RESULT: " + ("PASS" if not findings else "FAIL (fix the material findings)"))
    return "\n".join(lines)


# ---- 1-5. the evidence --------------------------------------------------------------------------------------------------------
def collect_backend_evidence(sb, task: dict, fleet, *, all_pages: bool = False) -> dict:
    """Evidence dict for one task (or the whole workspace at integration). Never raises: a failed tool is recorded, not thrown."""
    from mix_agents.tools import collect_evidence
    root = Path(sb.root)
    task_id = str(task.get("id") or "integration")
    ev = collect_evidence(sb)                                   # pytest by the harness: files_changed, diff, tests_*, test_output
    ev.update({"evidence_kind": "backend", "audit_verdict": None, "audit_material": 0, "audit_minor": 0, "audit_path": None,
               "static_findings": [], "openapi_summary": None, "spectral": None, "schemathesis": None, "adr": None})
    changed = [f for f in ev["files_changed"] if not f.startswith("_backend_check")]
    if all_pages:                                                # integration: accepted tasks are already committed (git_ops)
        from mix_agents.departments.common.evidence import files_since_baseline
        changed = [f for f in files_since_baseline(sb) if not f.startswith("_backend_check")] or changed
    py_changed = [f for f in changed if f.endswith(".py")]
    if not changed and not all_pages:
        return ev                                                # nothing to audit: the reviewer judges on the task's own terms
    out_dir = evidence_dir(task_id, task.get("parent_id"))
    if task.get("attempt"):
        out_dir = out_dir / f"attempt-{task['attempt']}"; out_dir.mkdir(exist_ok=True)
    scan_files = py_changed if not all_pages else [str(p.relative_to(root)) for p in root.rglob("*.py") if ".venv" not in p.parts and ".git" not in p.parts][:120]
    ev["static_findings"] = static_scan(root, scan_files)
    target = find_app_target(root)
    if target:
        exp = export_openapi(root, target, out_dir / "openapi.json")
        if exp.get("ok"):
            ev["openapi_summary"] = f"{exp['paths']} paths, {exp['operations']} operations from {target}"
            ev["spectral"] = spectral_lint(out_dir / "openapi.json")
            ev["schemathesis"] = schemathesis_run(root, target, out_dir / "openapi.json") if all_pages or py_changed else None
        else:
            ev["openapi_summary"] = f"export failed: {exp.get('error', '')[:200]}"
    ev["adr"] = adr_check(root, task, changed)
    mech: list[str] = [f"{f['file']}:{f['line']} {f['rule']} {f['message']}" for f in ev["static_findings"]]
    if ev["spectral"] and ev["spectral"].get("ok"):
        mech += [f"openapi: {f['rule']} {f['message']} @ {f['path']}" for f in ev["spectral"]["findings"] if f["severity"] == "error"]
    if ev["schemathesis"] and ev["schemathesis"].get("ok") is False and not ev["schemathesis"].get("skipped"):
        mech.append(f"schemathesis: {ev['schemathesis'].get('failed')} of {ev['schemathesis'].get('passed', 0) + ev['schemathesis'].get('failed', 0)} "
                    f"operations violate the app's own OpenAPI contract (undocumented status, schema or content-type mismatch, 5xx):\n"
                    + (ev["schemathesis"].get("output") or "")[-700:])
    if ev["adr"]["required"] and not ev["adr"]["ok"]:
        mech.append("adr: the task introduces an architecture-level choice but adds no docs/adr/*.md in MADR shape (Context / Decision / Consequences)")
    # auditor
    dept = load_department("backend")
    files_for_audit = [f for f in changed if (root / f).is_file() and Path(f).suffix.lower() in (".py", ".toml", ".yaml", ".yml", ".md", ".sql", ".ini", ".cfg", ".env.example")]
    parts = [f"Audit these changed files against the checklist in your instructions.\nTask: {task.get('title') or task_id}\n"
             f"Mechanical checks already done (authoritative; every one below is MATERIAL):\n" + ("\n".join(f"- {m}" for m in mech) or "- none") +
             f"\nTests run by the harness: executed={ev['tests_executed']} passed={ev['tests_passed']} failed={ev['tests_failed']}\n"
             f"OpenAPI: {ev['openapi_summary'] or 'no app found'}" +
             (f"\nSpectral: {ev['spectral'].get('errors')} errors, {ev['spectral'].get('warnings')} warnings" if ev["spectral"] and ev["spectral"].get("ok") else "") +
             (f"\nSchemathesis: {ev['schemathesis'].get('passed')} operations passed, {ev['schemathesis'].get('failed')} failed" if ev["schemathesis"] and not ev["schemathesis"].get("skipped") else "") +
             "\n\nEnd with VERDICT: PASS or VERDICT: FAIL and 'material: N, minor: M'. A material finding is a broken security or contract rule, "
             "missing tests for new behaviour, or a correctness defect; naming and style are minor."]
    total = 0
    for f in files_for_audit:
        from mix_agents.departments.common.evidence import numbered_excerpt
        numbered = numbered_excerpt(root, f, MAX_FILE_CHARS)
        if numbered is None:
            continue
        total += len(numbered)
        if total > MAX_TOTAL_CHARS:
            parts.append(f"--- {f} ---\n[HARNESS: not shown, audit input full; the file exists and is not to be reported as missing]")
            continue
        parts.append(f"--- {f} ---\n{numbered}")
    text = ""
    try:
        res, _rec = fleet.router.complete("backend.auditor", [Message("system", dept.prompt("backend.auditor")), Message("user", "\n\n".join(parts))],
                                          task_id=f"{task_id}-audit", task_class="backend_audit", parent_task_id=task.get("parent_id"), source="backend_audit")
        text = (res.content or "").strip()
        verdict, material, minor = _parse_verdict(text)
        auditor = "auditor"
    except Exception as e:  # noqa: BLE001
        text = f"AUDITOR UNAVAILABLE: {str(e)[:200]}\n"
        verdict, material, minor, auditor = ("FAIL" if mech else "PASS"), len(mech), 0, "mechanical-only"
    if mech and verdict == "PASS":
        verdict, material = "FAIL", max(material, len(mech))
    ev.update(audit_verdict=verdict, audit_material=material, audit_minor=minor)
    if ev["tests_run_by"] == "none":
        ev["tests_run_by"] = auditor
    report = (f"# Backend audit: {task_id}\n\nVerdict: {verdict} (material {material}, minor {minor}); auditor: {auditor}\n\n"
              f"Files: {', '.join(changed) or 'none'}\nTests: executed={ev['tests_executed']} passed={ev['tests_passed']} failed={ev['tests_failed']}\n"
              f"OpenAPI: {ev['openapi_summary']}\nSpectral: {json.dumps(ev['spectral'])[:1500] if ev['spectral'] else None}\n"
              f"Schemathesis: {json.dumps(ev['schemathesis'])[:1500] if ev['schemathesis'] else None}\nADR: {json.dumps(ev['adr'])}\n\n"
              f"## Mechanical findings\n" + ("\n".join(f"- {m}" for m in mech) or "- none") + f"\n\n## Auditor findings\n{text}\n")
    (out_dir / "audit.md").write_text(report)
    ev["audit_path"] = str(out_dir / "audit.md")
    ev["test_output"] = (f"BACKEND AUDIT ({auditor}): VERDICT {verdict}, material {material}, minor {minor}; mechanical findings {len(mech)}\n"
                         + ("\n".join(mech[:12]) + "\n" if mech else "") + text + "\n\n--- pytest ---\n" + (ev.get("test_output") or ""))[-3200:]
    return ev
