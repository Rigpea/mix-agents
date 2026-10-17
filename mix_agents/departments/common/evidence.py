"""Generic harness evidence for YAML-defined departments.

checks:<dept>   pytest by the harness + each configured tool (argv, run in the sandbox with a clean environment; a missing
                program is recorded as skipped, never counted against the worker; a non-zero exit is MATERIAL unless the tool is
                advisory) + the department's auditor with its checklist. Mechanical findings are authoritative.
artifact:<dept> required files (globs), required headings per file, minimum words, forbidden placeholders, broken local links,
                then the auditor. Reports under state/local/<dept>_evidence/<objective>/<task>/attempt-N/audit.md.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from mix_agents.departments import load_department
from mix_agents.departments.common import load_spec
from mix_agents.providers import Message

MAX_FILE_CHARS = 40_000      # measured 2026-10-07: at 12k the product auditor read a cut-off PRD as 'section missing' and failed 8 attempts
MAX_TOTAL_CHARS = 120_000
_PLACEHOLDERS = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum|placeholder|\.\.\.)\b", re.I)


def _dept_dir(name: str) -> Path:
    return Path(__file__).resolve().parents[1] / name


def evidence_dir(dept: str, task_id: str, parent_id: str | None = None, attempt: int | None = None) -> Path:
    from mix_agents import settings
    d = settings.STATE_DIR / f"{dept}_evidence" / (parent_id or "no-objective") / task_id
    if attempt:
        d = d / f"attempt-{attempt}"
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


# ---- checks ---------------------------------------------------------------------------------------------------------------------
def run_tool(root: Path, tool: dict, *, changed: list[str]) -> dict:
    """One configured tool. {name, argv, when_file?, when_changed_glob?, advisory?, timeout_s?, cwd?}"""
    name = tool.get("name") or (tool.get("argv") or ["?"])[0]
    argv = list(tool.get("argv") or [])
    if not argv:
        return {"name": name, "status": "skipped", "reason": "no argv"}
    if tool.get("when_file") and not (root / tool["when_file"]).exists():
        return {"name": name, "status": "skipped", "reason": f"{tool['when_file']} absent"}
    if tool.get("when_changed_glob") and not any(fnmatch.fnmatch(f, tool["when_changed_glob"]) for f in changed):
        return {"name": name, "status": "skipped", "reason": f"no changed file matches {tool['when_changed_glob']}"}
    prog = argv[0]
    fleet_module = False
    if prog == "python":
        import sys
        from mix_agents.tools.sandbox import workspace_python
        argv[0] = sys.executable
        # Fleet checkers must import mix_agents from the venv install, never from the workspace under test:
        # `-P` + PYTHONSAFEPATH=1 keep cwd off sys.path and the workspace is not put on PYTHONPATH.
        fleet_module = any("mix_agents" in a for a in argv[1:])     # `-m mix_agents...` or `-c "from mix_agents..."` (security's static scan)
        if fleet_module:
            argv.insert(1, "-P")
            argv = [str(root) if a == "." else a for a in argv]
    elif not shutil.which(prog):
        return {"name": name, "status": "skipped", "reason": f"{prog} not installed"}
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENROUTER_", "ANTHROPIC_", "OPENAI_", "CODEX_"))}
    env.update({"NO_COLOR": "1", "GIT_TERMINAL_PROMPT": "0"})
    if fleet_module:
        from mix_agents import settings as _settings
        env["PYTHONPATH"] = str(_settings.ROOT)     # the fleet, never the workspace (2026-10-07: a worker's workspace mix_agents/ dir and a
        env["PYTHONSAFEPATH"] = "1"                  # hidden-flagged venv .pth both broke the import when this relied on the venv alone)
    else:
        env["PYTHONPATH"] = str(root)
        if prog == "python":
            argv[0] = workspace_python(root)                 # the project's venv when it has one
    try:
        r = subprocess.run(argv, cwd=str(root / tool.get("cwd", ".")), env=env, capture_output=True, text=True, timeout=int(tool.get("timeout_s", 180)))
    except subprocess.TimeoutExpired:
        return {"name": name, "status": "error", "material": not tool.get("advisory"), "output": f"timed out after {tool.get('timeout_s', 180)}s"}
    except OSError as e:
        return {"name": name, "status": "skipped", "reason": str(e)}
    out = (r.stdout + "\n" + r.stderr).strip()[-2500:]
    ok = r.returncode == 0
    if tool.get("ok_exit_codes"):
        ok = r.returncode in tool["ok_exit_codes"]
    return {"name": name, "status": "pass" if ok else "fail", "exit": r.returncode, "material": (not ok) and not tool.get("advisory"),
            "advisory": bool(tool.get("advisory")), "output": out}


def numbered_excerpt(root: Path, rel: str, max_chars: int) -> str | None:
    """A file as 'n| line' text for an auditor, cut at max_chars with an explicit HARNESS marker. Silent truncation made the
    product auditor fail eight attempts for 'missing sections' that existed below the cut (2026-10-07)."""
    try:
        full = (root / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    txt = full[:max_chars]
    numbered = "\n".join(f"{i + 1}| {l}" for i, l in enumerate(txt.splitlines()))
    if len(full) > len(txt):
        shown, all_lines = txt.count("\n") + 1, full.count("\n") + 1
        numbered += (f"\n[HARNESS: file truncated here, {shown} of {all_lines} lines shown. The rest of the file exists and was not shown;"
                     f" do not report anything after line {shown} as missing, incomplete or cut off.]")
    return numbered


def files_since_baseline(sb) -> list[str]:
    """Files changed since the sandbox's base revision, committed or not. At integration time the accepted tasks are already
    committed (git_ops), so `git status` is empty and the auditor would get nothing to read (measured 2026-10-07: the database
    integration audit returned FAIL "unauditable submission" with zero findings)."""
    import subprocess
    root = Path(sb.root)
    out: set[str] = set(sb.changed_files())
    base = getattr(sb, "base_rev", None)
    if base:
        r = subprocess.run(["git", "diff", "--name-only", f"{base}..HEAD"], cwd=root, capture_output=True, text=True)
        if r.returncode == 0:
            out |= {ln.strip() for ln in r.stdout.splitlines() if ln.strip()}
    return sorted(f for f in out if (root / f).is_file())


def collect_checks_evidence(sb, task: dict, fleet, *, all_pages: bool = False, dept: str | None = None) -> dict:
    from mix_agents.tools import collect_evidence
    name = dept or str(task.get("evidence_kind", "")).split(":", 1)[-1]
    spec = load_spec(_dept_dir(name))
    root = Path(sb.root)
    task_id = str(task.get("id") or "integration")
    ev = collect_evidence(sb)
    ev.update({"evidence_kind": f"checks:{name}", "audit_verdict": None, "audit_material": 0, "audit_minor": 0, "audit_path": None, "checks": []})
    changed = list(ev["files_changed"])
    if not changed and not all_pages:
        return ev
    if all_pages:
        changed = files_since_baseline(sb) or changed
    out_dir = evidence_dir(name, task_id, task.get("parent_id"), task.get("attempt"))
    results = [run_tool(root, t, changed=changed) for t in (spec.get("tools") or [])]
    ev["checks"] = [{k: v for k, v in r.items() if k != "output"} | {"output_tail": (r.get("output") or "")[-600:]} for r in results]
    mech = [f"{r['name']}: exit {r.get('exit')} {r.get('output', '')[-300:]}" for r in results if r.get("material")]
    return _audit_and_finish(ev, name, spec, root, task, task_id, out_dir, changed, mech, extra_context=None, fleet=fleet)


# ---- artifacts --------------------------------------------------------------------------------------------------------------------
def check_artifacts(root: Path, spec: dict, changed: list[str]) -> list[dict]:
    art = spec.get("artifacts") or {}
    findings: list[dict] = []
    files_present: list[Path] = []
    for pat in art.get("required_files") or []:
        matches = [p for p in root.rglob("*") if p.is_file() and fnmatch.fnmatch(str(p.relative_to(root)), pat)]
        if not matches:
            findings.append({"rule": "required_file", "file": pat, "message": "required artefact missing", "severity": "material"})
        files_present += matches
    heading_rules = art.get("required_headings") or {}
    for pat, headings in heading_rules.items():
        for p in [p for p in root.rglob("*") if p.is_file() and fnmatch.fnmatch(str(p.relative_to(root)), pat)]:
            rel = str(p.relative_to(root))
            # a file matched by several patterns answers only to the most specific one (longest pattern): architecture's
            # `docs/architecture/*.md` (C4 views) must not demand Context/Containers of `docs/architecture/plan-*.md` (breakdowns)
            if any(len(other) > len(pat) and fnmatch.fnmatch(rel, other) for other in heading_rules):
                continue
            body = p.read_text(encoding="utf-8", errors="replace")
            hs = {h.strip().lower() for h in re.findall(r"^#{1,6}\s+(.+)$", body, flags=re.M)}
            for h in headings:
                if not any(h.lower() in x for x in hs):
                    findings.append({"rule": "required_heading", "file": str(p.relative_to(root)), "message": f"missing section '{h}'", "severity": "material"})
    min_words = int(art.get("min_words") or 0)
    forbid = [re.compile(x, re.I) for x in (art.get("forbid") or [])] or [_PLACEHOLDERS]
    for p in files_present:
        rel = str(p.relative_to(root))
        body = p.read_text(encoding="utf-8", errors="replace")
        if min_words and len(body.split()) < min_words:
            findings.append({"rule": "min_words", "file": rel, "message": f"{len(body.split())} words < {min_words}", "severity": "material"})
        for rx in forbid:
            for m in rx.finditer(body):
                line = body.count("\n", 0, m.start()) + 1
                findings.append({"rule": "placeholder", "file": rel, "line": line, "message": f"placeholder text {m.group(0)!r}", "severity": "material"})
                break
        for link in re.findall(r"\]\(([^)#:]+)\)", body):
            if not link.startswith(("http", "mailto")) and not (p.parent / link).exists() and not (root / link).exists():
                findings.append({"rule": "broken_link", "file": rel, "message": f"link target missing: {link}", "severity": "minor"})
    return findings


def collect_artifact_evidence(sb, task: dict, fleet, *, all_pages: bool = False, dept: str | None = None) -> dict:
    from mix_agents.tools import collect_evidence
    name = dept or str(task.get("evidence_kind", "")).split(":", 1)[-1]
    spec = load_spec(_dept_dir(name))
    root = Path(sb.root)
    task_id = str(task.get("id") or "integration")
    ev = collect_evidence(sb)
    ev.update({"evidence_kind": f"artifact:{name}", "audit_verdict": None, "audit_material": 0, "audit_minor": 0, "audit_path": None, "artifact_findings": []})
    changed = list(ev["files_changed"])
    if not changed and not all_pages:
        return ev
    if all_pages:
        changed = files_since_baseline(sb) or changed
    out_dir = evidence_dir(name, task_id, task.get("parent_id"), task.get("attempt"))
    findings = check_artifacts(root, spec, changed)
    ev["artifact_findings"] = findings
    mech = [f"{f['file']}{':' + str(f['line']) if f.get('line') else ''} {f['rule']}: {f['message']}" for f in findings if f["severity"] == "material"]
    # An artefact department may also list tools (e.g. delivery's task-table checker); they run exactly as in a checks department.
    results = [run_tool(root, t, changed=changed) for t in (spec.get("tools") or [])]
    ev["checks"] = [{k: v for k, v in r.items() if k != "output"} | {"output_tail": (r.get("output") or "")[-600:]} for r in results]
    mech += [f"{r['name']}: exit {r.get('exit')} {r.get('output', '')[-300:]}" for r in results if r.get("material")]
    return _audit_and_finish(ev, name, spec, root, task, task_id, out_dir, changed, mech, extra_context=None, fleet=fleet)


# ---- shared tail: auditor + report ------------------------------------------------------------------------------------------------
def _audit_and_finish(ev: dict, name: str, spec: dict, root: Path, task: dict, task_id: str, out_dir: Path, changed: list[str], mech: list[str],
                      *, extra_context, fleet) -> dict:
    dept = load_department(name)
    cap = spec.get("auditor_capability") or "dept.auditor"
    auditor_role = next((r for r in (spec.get("roles") or {}) if r.endswith(".auditor")), None)
    system = dept.prompt(auditor_role) if auditor_role else dept.prompt("technical_manager")
    exts = tuple(spec.get("audit_extensions") or (".py", ".md", ".yaml", ".yml", ".toml", ".json", ".sql", ".ts", ".js", ".html", ".css", ".txt", ".cfg", ".ini", "Dockerfile"))
    files_for_audit = [f for f in changed if (root / f).is_file() and (f.endswith(exts) or Path(f).name in exts)]
    # the documents and code the auditor must see come first; large data files (json/lock/csv) last so they cannot push the
    # artefacts out of the input budget (2026-10-09: a delivery audit never saw plan-layer1.md behind 200 KB of evidence JSON)
    _data = (".json", ".jsonl", ".lock", ".csv", ".txt")
    files_for_audit.sort(key=lambda f: (f.endswith(_data), (root / f).stat().st_size if (root / f).exists() else 0))
    files_for_audit = [f for f in files_for_audit if (root / f).stat().st_size <= 300_000]
    brief = (str(task.get("brief") or "").strip() or "\n".join(f"- {c}" for c in (task.get("acceptance_criteria") or [])))[:1500]
    parts = [f"Audit these changed files against the checklist in your instructions.\nTask: {task.get('title') or task_id}\n"
             + (f"What was asked (names, routes, files and statuses in it are literal; a mismatch is MATERIAL):\n{brief}\n" if brief else "")
             + f"Mechanical checks already done (authoritative; every one below is MATERIAL):\n" + ("\n".join(f"- {m}" for m in mech) or "- none") +
             f"\nTests run by the harness: executed={ev['tests_executed']} passed={ev['tests_passed']} failed={ev['tests_failed']}\n"
             + (f"Tool results: {json.dumps(ev.get('checks'))[:2500]}\n" if ev.get("checks") else "")
             + (f"Artefact checks: {json.dumps(ev.get('artifact_findings'))[:2000]}\n" if ev.get("artifact_findings") else "")
             + "\nEnd with VERDICT: PASS or VERDICT: FAIL and 'material: N, minor: M'."]
    total = 0
    for f in files_for_audit:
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
        res, _rec = fleet.router.complete(cap, [Message("system", system), Message("user", "\n\n".join(parts))], task_id=f"{task_id}-audit",
                                          task_class=f"{name}_audit", parent_task_id=task.get("parent_id"), source=f"{name}_audit")
        text = (res.content or "").strip()
        verdict, material, minor = _parse_verdict(text)
        auditor = "auditor"
    except Exception as e:  # noqa: BLE001
        text = f"AUDITOR UNAVAILABLE: {str(e)[:200]}\n"
        verdict, material, minor, auditor = ("FAIL" if mech else "PASS"), len(mech), 0, "mechanical-only"
    if mech:
        verdict, material = "FAIL", max(material, len(mech))
    if verdict == "FAIL" and material == 0 and not mech and auditor == "auditor":
        # the audit checklists say only MATERIAL findings fail a verdict; a FAIL without one is a refusal, not a defect
        text = "NOTE: auditor returned FAIL with no material finding; verdict normalised to PASS (material 0).\n" + text
        verdict = "PASS"
    ev.update(audit_verdict=verdict, audit_material=material, audit_minor=minor)
    if ev["tests_run_by"] == "none":
        ev["tests_run_by"] = auditor
    report = (f"# {name} audit: {task_id}\n\nVerdict: {verdict} (material {material}, minor {minor}); auditor: {auditor}\n\n"
              f"Files: {', '.join(changed) or 'none'}\nTests: executed={ev['tests_executed']} passed={ev['tests_passed']} failed={ev['tests_failed']}\n"
              f"Checks: {json.dumps(ev.get('checks'))[:3000] if ev.get('checks') else None}\nArtefacts: {json.dumps(ev.get('artifact_findings'))[:3000] if ev.get('artifact_findings') else None}\n\n"
              f"## Mechanical findings\n" + ("\n".join(f"- {m}" for m in mech) or "- none") + f"\n\n## Auditor findings\n{text}\n")
    (out_dir / "audit.md").write_text(report)
    ev["audit_path"] = str(out_dir / "audit.md")
    ev["test_output"] = (f"{name.upper()} AUDIT ({auditor}): VERDICT {verdict}, material {material}, minor {minor}; mechanical findings {len(mech)}\n"
                         + ("\n".join(mech[:12]) + "\n" if mech else "") + text + "\n\n--- pytest ---\n" + (ev.get("test_output") or ""))[-3200:]
    return ev
