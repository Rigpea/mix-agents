"""Backend worker tool: check_backend = the harness's own checks, available to the worker before it finishes
(static security scan of changed Python files, OpenAPI export of the FastAPI app, Spectral lint). Same contract as the
design department's check_layout / check_tokens: ToolRunner extra_tools -> {name: (OpenAI function spec, callable)}."""
from __future__ import annotations

from pathlib import Path


def backend_tools(sb) -> dict[str, tuple[dict, callable]]:
    root = Path(sb.root)

    def check_backend() -> str:
        from mix_agents.departments.backend.audit import self_check
        try:
            return self_check(root)
        except Exception as e:  # noqa: BLE001
            return f"ERROR: check_backend failed: {type(e).__name__}: {e}"

    spec = {"type": "function", "function": {
        "name": "check_backend",
        "description": ("Run the harness's backend checks on the workspace now: static security scan of changed .py files (string-built SQL, "
                        "shell=True, eval, hard-coded secrets, wildcard CORS with credentials, debug mode, swallowed exceptions, blocking sleep in "
                        "async code, pickle, TLS verify off) and, when a FastAPI app is found (app.main:app, main:app, ...), an OpenAPI export with a "
                        "Spectral lint. Returns the findings as file:line lines and RESULT: PASS|FAIL. Run it before you finish and fix every "
                        "material finding."),
        "parameters": {"type": "object", "properties": {}, "required": []}}}
    return {"check_backend": (spec, check_backend)}
