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

ALLOWED_COMMANDS = ("pytest", "python", "python3", "uv", "ls", "cat", "grep", "ruff", "mypy", "node", "npm", "npx")
MAX_OUTPUT = 12_000
_PYTEST_SUMMARY = re.compile(r"(?:(\d+) passed)?(?:,\s*)?(?:(\d+) failed)?(?:,\s*)?(?:(\d+) error)?")

WORKER_TOOL_SPECS: list[dict[str, Any]] = [
    {"type": "function", "function": {"name": "list_files", "description": "List files under a directory in the workspace (relative path, '.' for root).",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "max_entries": {"type": "integer"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read a text file from the workspace.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a text file in the workspace with the full content.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "run_command", "description": "Run a shell command in the workspace root. Allowed programs: " + ", ".join(ALLOWED_COMMANDS) + ". Use this to run tests, e.g. 'python -m pytest -q'.",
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


class ToolRunner:
    def __init__(self, sandbox: Sandbox, allowed: set[str] | None = None, default_timeout: int = 120):
        self.sb = sandbox
        self.allowed = allowed or {t["function"]["name"] for t in WORKER_TOOL_SPECS}
        self.stats = ToolStats()
        self.default_timeout = default_timeout

    def specs(self) -> list[dict[str, Any]]:
        return [t for t in WORKER_TOOL_SPECS if t["function"]["name"] in self.allowed]

    # ---- dispatch ------------------------------------------------------------------
    def call(self, name: str, arguments: str | dict) -> str:
        self.stats.tool_calls += 1
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else (arguments or {})
            if name not in self.allowed:
                raise SandboxError(f"tool {name!r} not allowed for this task")
            fn = getattr(self, f"_t_{name}")
            return fn(**args)
        except (SandboxError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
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

    def _t_read_file(self, path: str) -> str:
        p = self.sb.resolve(path)
        if not p.is_file():
            raise SandboxError(f"no such file: {path}")
        data = p.read_bytes()
        if len(data) > MAX_READ_BYTES:
            return data[:MAX_READ_BYTES].decode(errors="replace") + f"\n... [truncated, {len(data)} bytes]"
        return data.decode(errors="replace")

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
        if prog not in ALLOWED_COMMANDS or "/" in argv[0]:
            raise SandboxError(f"command not allowed: {argv[0]!r} (allowed: {', '.join(ALLOWED_COMMANDS)})")
        if any(tok in ("|", "&&", ";", ">", "<", "`", "$(") for tok in argv):
            raise SandboxError("shell operators are not allowed")
        for tok in argv[1:]:
            if tok.startswith("/") or tok.startswith("~") or ".." in tok.split("/"):
                raise SandboxError(f"argument must stay inside the workspace: {tok!r}")
        r = subprocess.run(argv, cwd=self.sb.root, env=self.sb.clean_env(), capture_output=True, text=True,
                           timeout=timeout_s or self.default_timeout)
        out = (r.stdout + ("\n" + r.stderr if r.stderr else "")).strip()
        if prog in ("pytest",) or (prog in ("python", "python3", "uv") and "pytest" in command):
            self._parse_pytest(out)
        if len(out) > MAX_OUTPUT:
            out = out[:MAX_OUTPUT] + f"\n... [output truncated, {len(out)} chars]"
        return f"exit={r.returncode}\n{out}"

    def _parse_pytest(self, out: str) -> None:
        self.stats.last_test_output = out[-2000:]
        passed = sum(int(m) for m in re.findall(r"(\d+) passed", out))
        failed = sum(int(m) for m in re.findall(r"(\d+) failed", out)) + sum(int(m) for m in re.findall(r"(\d+) error", out))
        self.stats.tests_executed += passed + failed
        self.stats.tests_passed += passed
        self.stats.tests_failed += failed


def collect_evidence(sb: Sandbox, stats: ToolStats | None = None, test_cmd: str = "python -m pytest -q -p no:cacheprovider",
                     timeout_s: int = 120) -> dict:
    """Objective evidence for the reviewer, independent of what the agent claims: changed files, diff, and a
    pytest run executed by us in the sandbox (only if test files exist). Counters from the agent's own tool
    use are merged in when given."""
    files = sorted(set(sb.changed_files()) | (stats.files_changed if stats else set()))
    ev = {"files_changed": files, "diff": sb.diff(), "tests_executed": 0, "tests_passed": 0, "tests_failed": 0,
          "test_output": "", "tests_run_by": "none"}
    has_tests = any(part.startswith("test_") or part.endswith("_test.py") for f in sb.root.rglob("*.py") for part in [f.name])
    if has_tests:
        tr = ToolRunner(sb, allowed={"run_command"}, default_timeout=timeout_s)
        out = tr.call("run_command", json.dumps({"command": test_cmd}))
        ev.update(tests_executed=tr.stats.tests_executed, tests_passed=tr.stats.tests_passed, tests_failed=tr.stats.tests_failed,
                  test_output=(tr.stats.last_test_output or out)[-2000:], tests_run_by="harness")
        if out.startswith("ERROR") or "timed out" in out.lower():
            ev.update(tests_failed=max(ev["tests_failed"], 1), test_output=out[-2000:])
    elif stats and stats.tests_executed:
        ev.update(tests_executed=stats.tests_executed, tests_passed=stats.tests_passed, tests_failed=stats.tests_failed,
                  test_output=stats.last_test_output, tests_run_by="agent")
    return ev
