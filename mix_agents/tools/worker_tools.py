"""Minimal, path-confined tools for API workers (OpenAI tool-calling format).

Everything runs inside a Sandbox. Commands are allow-listed; output is
truncated; nothing inherits our environment. ToolRunner also keeps the
counters telemetry needs (tool calls, files changed, tests run/passed/failed).
"""
from __future__ import annotations

import json
import re
import shlex
import subprocess
from dataclasses import dataclass, field
from typing import Any

from .sandbox import MAX_READ_BYTES, Sandbox, SandboxError

ALLOWED_COMMANDS = ("pytest", "python", "python3", "uv", "ls", "cat", "grep", "ruff", "mypy", "node", "npm", "npx", "git", "make", "wc", "head", "tail", "diff", "find")
GIT_READONLY = ("status", "diff", "log", "show", "ls-files", "blame", "grep", "rev-parse")
MAX_SEARCH_HITS = 60
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build"}
MAX_OUTPUT = 12_000
_PYTEST_SUMMARY = re.compile(r"(?:(\d+) passed)?(?:,\s*)?(?:(\d+) failed)?(?:,\s*)?(?:(\d+) error)?")
_PROGRESS_LINE = re.compile(r"^(?:[\w./\\-]+\.py\s+)?([.FEsxX]+)\s+\[\s*\d+%\]$")   # "tests/test_x.py ..F [ 60%]" or ".......... [100%]"

WORKER_TOOL_SPECS: list[dict[str, Any]] = [
    {"type": "function", "function": {"name": "list_files", "description": "List files under a directory in the workspace (relative path, '.' for root).",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "max_entries": {"type": "integer"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read a text file from the workspace, optionally a line range (1-based, inclusive). Output is numbered 'N| line'.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "search_files", "description": "Search file contents with a regular expression (case-insensitive). Returns up to 60 'path:line: text' hits. Use before editing unfamiliar code.",
     "parameters": {"type": "object", "properties": {"pattern": {"type": "string"}, "path": {"type": "string", "description": "directory to search, '.' for the whole workspace"}, "glob": {"type": "string", "description": "optional filename glob, e.g. *.py"}}, "required": ["pattern"]}}},
    {"type": "function", "function": {"name": "find_files", "description": "Find files by name glob (e.g. 'test_*.py', '**/*.ts').",
     "parameters": {"type": "object", "properties": {"glob": {"type": "string"}}, "required": ["glob"]}}},
    {"type": "function", "function": {"name": "edit_file", "description": "Replace an exact, unique text snippet in a file with new text (precise edits without rewriting the whole file). Fails if the snippet is missing or not unique.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a text file in the workspace with the full content.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "run_command", "description": "Run a command in the workspace root (no shell operators). Allowed programs: " + ", ".join(ALLOWED_COMMANDS) + " (git read-only only). Use it to run tests, e.g. 'python -m pytest -q -p no:cacheprovider'.",
     "parameters": {"type": "object", "properties": {"command": {"type": "string"}, "timeout_s": {"type": "integer"}}, "required": ["command"]}}},
]


@dataclass
class ToolStats:
    tool_calls: int = 0
    files_changed: set[str] = field(default_factory=set)
    tests_executed: int = 0
    tests_passed: int = 0
    tests_failed: int = 0
    last_test_output: str = ""
    errors: int = 0
    failed_tests: list[str] = field(default_factory=list)     # pytest node ids of the failures seen in the last run


MAX_COMMAND_TIMEOUT_S = 1800



def _is_package_install(argv: list[str]) -> bool:
    """True for installs into the shared fleet environment. Installs into the workspace's own `.venv` (uv sync/add/run/venv in
    the project, `.venv/bin/pip`, `python -m venv .venv`) are the project's business and allowed."""
    prog = argv[0].rsplit("/", 1)[-1]
    low = [a.lower() for a in argv]
    project_local = argv[0].startswith(".venv/")          # relative: the workspace's own environment
    if project_local:
        return False
    if prog in ("pip", "pip3") and "install" in low:
        return True
    if prog in ("python", "python3") and "-m" in low and any(m in low for m in ("pip", "pip3", "ensurepip")) and ("install" in low or "ensurepip" in low):
        return True
    if prog == "uv" and low[1:2] == ["pip"] and "install" in low and not any(a.startswith((".venv", "--python=.venv")) or a == ".venv/bin/python" for a in low):
        return True
    if prog in ("poetry", "pipx", "conda", "brew") and any(a in low for a in ("install", "add", "sync")):
        return True
    if prog in ("npm", "pnpm", "yarn", "bun") and ("-g" in low or "--global" in low):
        return True
    return False

class ToolRunner:
    def __init__(self, sandbox: Sandbox, allowed: set[str] | None = None, default_timeout: int = 120,
                 extra_tools: dict[str, tuple[dict, Any]] | None = None):
        self.sb = sandbox
        self.extra = dict(extra_tools or {})      # name -> (spec, callable(**args) -> str); department-specific checks
        self.allowed = (allowed or {t["function"]["name"] for t in WORKER_TOOL_SPECS}) | set(self.extra)
        self.stats = ToolStats()
        self.default_timeout = default_timeout

    def specs(self) -> list[dict[str, Any]]:
        return [t for t in WORKER_TOOL_SPECS if t["function"]["name"] in self.allowed] + [spec for spec, _ in self.extra.values()]

    # ---- dispatch ------------------------------------------------------------------
    def call(self, name: str, arguments: str | dict) -> str:
        self.stats.tool_calls += 1
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else (arguments or {})
            if name not in self.allowed:
                raise SandboxError(f"tool {name!r} not allowed for this task")
            if name in self.extra:
                return self.extra[name][1](**args)
            fn = getattr(self, f"_t_{name}")
            return fn(**args)
        except (SandboxError, TypeError, ValueError, OSError, OverflowError, subprocess.TimeoutExpired) as e:
            self.stats.errors += 1
            return f"ERROR: {type(e).__name__}: {e}"

    # ---- tools -------------------------------------------------------------------------
    def _t_list_files(self, path: str = ".", max_entries: int = 200) -> str:
        base = self.sb.resolve(path)
        if not base.is_dir():
            raise SandboxError(f"not a directory: {path}")
        out = []
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(self.sb.root)
            if any(part in (".git", "__pycache__", ".venv", "node_modules") for part in rel.parts):
                continue
            if any(part in {".env", ".secrets", "secrets"} for part in rel.parts):
                continue
            out.append(str(rel) + ("/" if p.is_dir() else ""))
            if len(out) >= max_entries:
                out.append(f"... [truncated at {max_entries}]"); break
        return "\n".join(out) or "(empty)"

    def _t_read_file(self, path: str, start_line: int | None = None, end_line: int | None = None) -> str:
        p = self.sb.resolve(path)
        if not p.is_file():
            raise SandboxError(f"no such file: {path}")
        data = p.read_bytes()
        text = data.decode(errors="replace")
        lines = text.splitlines()
        if start_line or end_line:
            a = max(1, int(start_line or 1)); b = min(len(lines), int(end_line or len(lines)))
            sel = lines[a - 1:b]
            return "\n".join(f"{a + i}| {l}" for i, l in enumerate(sel)) + (f"\n... [{len(lines)} lines total]" if b < len(lines) else "")
        if len(data) > MAX_READ_BYTES:
            return text[:MAX_READ_BYTES] + f"\n... [truncated, {len(data)} bytes; use start_line/end_line]"
        return "\n".join(f"{i + 1}| {l}" for i, l in enumerate(lines))

    def _t_search_files(self, pattern: str, path: str = ".", glob: str | None = None) -> str:
        base = self.sb.resolve(path)
        try:
            rx = re.compile(pattern, re.I)
        except re.error as e:
            raise SandboxError(f"bad regex: {e}")
        hits, scanned = [], 0
        import fnmatch
        for f in sorted(base.rglob("*")):
            if not f.is_file() or any(part in SKIP_DIRS for part in f.relative_to(self.sb.root).parts):
                continue
            if glob and not fnmatch.fnmatch(f.name, glob):
                continue
            if f.stat().st_size > 2_000_000:
                continue
            try:
                txt = f.read_text(errors="replace")
            except OSError:
                continue
            scanned += 1
            for i, line in enumerate(txt.splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{f.relative_to(self.sb.root)}:{i}: {line.strip()[:160]}")
                    if len(hits) >= MAX_SEARCH_HITS:
                        return "\n".join(hits) + f"\n... [stopped at {MAX_SEARCH_HITS} hits]"
        return "\n".join(hits) if hits else f"(no matches in {scanned} files)"

    def _t_find_files(self, glob: str) -> str:
        out = [str(p.relative_to(self.sb.root)) for p in sorted(self.sb.root.glob(glob) if "**" not in glob else self.sb.root.rglob(glob.split("**/")[-1]))
               if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(self.sb.root).parts)]
        return "\n".join(out[:200]) + (f"\n... [{len(out)} total]" if len(out) > 200 else "") if out else "(no files)"

    def _t_edit_file(self, path: str, old_text: str, new_text: str) -> str:
        p = self.sb.resolve(path)
        if not p.is_file():
            raise SandboxError(f"no such file: {path}")
        txt = p.read_text()
        n = txt.count(old_text)
        if n == 0:
            raise SandboxError("old_text not found; read the file and copy the exact snippet")
        if n > 1:
            raise SandboxError(f"old_text occurs {n} times; include more context to make it unique")
        p.write_text(txt.replace(old_text, new_text, 1))
        self.stats.files_changed.add(str(p.relative_to(self.sb.root)))
        return f"edited {path} ({len(old_text)} -> {len(new_text)} chars)"

    def _t_write_file(self, path: str, content: str) -> str:
        p = self.sb.resolve(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        self.stats.files_changed.add(str(p.relative_to(self.sb.root)))
        return f"wrote {len(content)} chars to {path}"

    def _t_run_command(self, command: str, timeout_s: int | None = None) -> str:
        argv = shlex.split(command)
        if not argv:
            raise SandboxError("empty command")
        prog = argv[0].rsplit("/", 1)[-1]
        venv_exe = argv[0].startswith(".venv/bin/") and (self.sb.root / argv[0]).is_file()   # the workspace's own venv executables
        if (prog not in ALLOWED_COMMANDS and not venv_exe) or ("/" in argv[0] and not venv_exe):
            raise SandboxError(f"command not allowed: {argv[0]!r} (allowed: {', '.join(ALLOWED_COMMANDS)})")
        if any(tok in ("|", "&&", ";", ">", "<", "`", "$(") for tok in argv):
            raise SandboxError("shell operators are not allowed")
        if prog == "git" and (len(argv) < 2 or argv[1] not in GIT_READONLY):
            raise SandboxError(f"git is read-only here (allowed: {', '.join(GIT_READONLY)})")
        if _is_package_install(argv):                     # judged on the command as written, before interpreter substitution
            # 2026-10-07: a worker ran `pip install -e .` in its workspace; the editable finder landed in the fleet's own venv and
            # hijacked `import mix_agents` for every process on the machine
            raise SandboxError("installing packages is not allowed here (the environment is shared with the fleet): declare the "
                               "dependency in the project's pyproject/requirements and say so in your result; the fleet's "
                               "department checks are already importable")
        from mix_agents.tools.sandbox import workspace_python
        wpy = workspace_python(self.sb.root)
        if prog in ("python", "python3") and "/" not in argv[0]:
            argv[0] = wpy                                   # the project's venv when it has one, else the fleet's interpreter
        elif prog == "pytest" and "/" not in argv[0]:
            argv = [wpy, "-m", "pytest", *argv[1:]]
        for tok in argv[1:]:
            if tok.startswith("/") or tok.startswith("~") or ".." in tok.split("/"):
                raise SandboxError(f"argument must stay inside the workspace: {tok!r}")
        # the model chooses timeout_s; clamp it (measured 2026-10-03: a worker passed a value that overflowed the OS poll and
        # crashed the whole benchmark process instead of failing the one call)
        try:
            timeout_s = int(timeout_s) if timeout_s is not None else None
        except (TypeError, ValueError):
            timeout_s = None
        timeout_s = max(1, min(int(timeout_s or self.default_timeout), MAX_COMMAND_TIMEOUT_S))
        r = subprocess.run(argv, cwd=self.sb.root, env=self.sb.clean_env(), capture_output=True, text=True,
                           timeout=timeout_s)
        out = (r.stdout + ("\n" + r.stderr if r.stderr else "")).strip()
        if prog in ("pytest",) or (prog in ("python", "python3", "uv") and "pytest" in command) or (argv[0] == wpy and "pytest" in command):
            self._parse_pytest(out)
        if len(out) > MAX_OUTPUT:
            out = out[:MAX_OUTPUT] + f"\n... [output truncated, {len(out)} chars]"
        return f"exit={r.returncode}\n{out}"

    def _parse_pytest(self, out: str) -> None:
        self.stats.last_test_output = out[-2000:]
        self.stats.failed_tests = failed_test_ids(out)
        passed = sum(int(m) for m in re.findall(r"(\d+) passed", out))
        failed = sum(int(m) for m in re.findall(r"(\d+) failed", out)) + sum(int(m) for m in re.findall(r"(\d+) error", out))
        if passed + failed == 0:
            # No summary line: pytest at verbosity -2 (a project's addopts "-q" plus our "-q") prints only the progress glyphs
            # (measured 2026-10-07 on the first real repo: "..........  [100%]" was read as 0 tests and a finished task was rejected
            # eight times). Count the glyphs on progress lines instead: . passed, F/E failed, s/x/X skipped or xfail (not counted).
            for line in out.splitlines():
                m = _PROGRESS_LINE.match(line.strip())
                if m:
                    glyphs = m.group(1)
                    passed += glyphs.count(".")
                    failed += glyphs.count("F") + glyphs.count("E")
        self.stats.tests_executed += passed + failed
        self.stats.tests_passed += passed
        self.stats.tests_failed += failed


_FAILED_SUMMARY = re.compile(r"^(?:FAILED|ERROR) (\S+::\S+)", re.M)          # pytest's short summary (default -rfE)
_FAILED_VERBOSE = re.compile(r"^(\S+::\S+) (?:FAILED|ERROR)\b", re.M)        # -v progress lines


def failed_test_ids(out: str) -> list[str]:
    """Node ids of the failing tests in a pytest run's output, in first-seen order, no duplicates."""
    seen: list[str] = []
    for m in list(_FAILED_SUMMARY.finditer(out)) + list(_FAILED_VERBOSE.finditer(out)):
        nid = m.group(1)
        if nid not in seen:
            seen.append(nid)
    return seen


def classify_failures(sb: Sandbox, failed: list[str], base_rev: str | None, timeout_s: int = 900) -> dict | None:
    """Which of a whole-suite run's failures belong to this task? Re-run them alone (a pass now = flaky), then run the
    rest at the base revision (a failure there = pre-existing). What remains is a regression. Returns None when there is
    nothing to classify. 2026-10-10: a docs-only build was failed by a schema-comparison test whose outcome depended on
    set iteration order; the manager replanned it into three worker tasks that burned eight attempts on nothing."""
    failed = [f for f in (failed or []) if "::" in f][:25]
    if not failed:
        return None
    tr = ToolRunner(sb, allowed={"run_command"}, default_timeout=timeout_s)

    def run(ids: list[str]) -> list[str]:
        tr.stats.failed_tests = []
        out = tr.call("run_command", json.dumps({"command": "python -m pytest -q -p no:cacheprovider " + " ".join(shlex.quote(i) for i in ids)}))
        if out.startswith("ERROR") or "TimeoutExpired" in out:
            return list(ids)                      # could not tell: keep every id as failing
        return [i for i in ids if i in tr.stats.failed_tests]

    still = run(failed)
    flaky = [f for f in failed if f not in still]
    pre_existing: list[str] = []
    regressions = list(still)
    if still and base_rev:
        clean = subprocess.run(["git", "status", "--porcelain"], cwd=sb.root, capture_output=True, text=True).stdout.strip() == ""
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=sb.root, capture_output=True, text=True).stdout.strip()
        if clean and head and head != base_rev:
            try:
                co = subprocess.run(["git", "checkout", "-q", "--detach", base_rev], cwd=sb.root, capture_output=True, text=True)
                if co.returncode == 0:
                    present = [i for i in still if (sb.root / i.split("::")[0]).exists()]
                    at_base = run(present) if present else []
                    pre_existing = [i for i in present if i in at_base]
                    regressions = [i for i in still if i not in pre_existing]
            finally:
                subprocess.run(["git", "checkout", "-q", head], cwd=sb.root, capture_output=True, text=True)
                if sb.branch and not str(sb.branch).startswith("("):
                    subprocess.run(["git", "checkout", "-q", sb.branch], cwd=sb.root, capture_output=True, text=True)
    return {"flaky": flaky, "pre_existing": pre_existing, "regressions": regressions}


def collect_evidence(sb: Sandbox, stats: ToolStats | None = None, test_cmd: str = "python -m pytest -q -v -p no:cacheprovider",
                     timeout_s: int = 900) -> dict:
    """Objective evidence for the reviewer, independent of what the agent claims: changed files, diff, and a
    pytest run executed by us in the sandbox (only if test files exist). Counters from the agent's own tool
    use are merged in when given."""
    files = sorted(set(sb.changed_files()) | (stats.files_changed if stats else set()))
    ev = {"files_changed": files, "diff": sb.diff(), "tests_executed": 0, "tests_passed": 0, "tests_failed": 0,
          "test_output": "", "tests_run_by": "none"}
    has_tests = any(part.startswith("test_") or part.endswith("_test.py") for f in sb.root.rglob("*.py") for part in [f.name])
    if has_tests:
        from mix_agents.tools.sandbox import ensure_workspace_env
        ensure_workspace_env(sb.root)                         # the project's own venv, created once by the harness (no network in builders)
        tr = ToolRunner(sb, allowed={"run_command"}, default_timeout=timeout_s)
        out = tr.call("run_command", json.dumps({"command": test_cmd}))
        ev.update(tests_executed=tr.stats.tests_executed, tests_passed=tr.stats.tests_passed, tests_failed=tr.stats.tests_failed,
                  test_output=(tr.stats.last_test_output or out)[-2000:], tests_run_by="harness", failed_tests=list(tr.stats.failed_tests))
        if "TimeoutExpired" in out or "timed out" in out.lower():
            # 2026-10-09: a 143-second suite was killed by a 120-second cap and reported as a hang; say what happened instead
            ev.update(tests_failed=max(ev["tests_failed"], 1), tests_run_by="harness-timeout",
                      test_output=f"HARNESS: the test command did not finish within {timeout_s} s (a timeout of the whole run, not a "
                                  f"failing test; raise the harness timeout or split the suite).\n" + out[-1500:])
        elif out.startswith("ERROR"):
            ev.update(tests_failed=max(ev["tests_failed"], 1), test_output=out[-2000:])
    elif stats and stats.tests_executed:
        ev.update(tests_executed=stats.tests_executed, tests_passed=stats.tests_passed, tests_failed=stats.tests_failed,
                  test_output=stats.last_test_output, tests_run_by="agent")
    return ev


def repo_map(sb: Sandbox, max_entries: int = 120, max_depth: int = 3) -> str:
    """Compact tree of the workspace (dirs and files with sizes) for task prompts."""
    lines, count = [], 0
    for p in sorted(sb.root.rglob("*")):
        rel = p.relative_to(sb.root)
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel.parts):
            continue
        if len(rel.parts) > max_depth:
            continue
        if p.is_dir():
            lines.append(f"{rel}/")
        else:
            try:
                lines.append(f"{rel} ({p.stat().st_size} B)")
            except OSError:
                continue
        count += 1
        if count >= max_entries:
            lines.append(f"... [more files not shown]"); break
    return "\n".join(lines) or "(empty workspace)"
