"""`fleet.py objective @path` reads the objective from a file (the text never sits in argv)."""

import importlib.util
import sys
from pathlib import Path


def _load_fleet_cli():
    path = Path(__file__).resolve().parents[1] / "scripts" / "fleet.py"
    spec = importlib.util.spec_from_file_location("fleet_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_objective_at_file_is_read_and_stripped(tmp_path, monkeypatch):
    fleet = _load_fleet_cli()
    objective = tmp_path / "obj.txt"
    objective.write_text("Build the thing.\n")
    seen = {}

    async def fake_submit(req):
        seen.update(req)
        return {"status": "succeeded", "tasks": {}}

    monkeypatch.setattr(fleet, "_submit", fake_submit)
    parser_args = type("A", (), {})()
    for k, v in dict(objective="@" + str(objective), repo="/tmp/r", temp=False, profile=None, resume=None, department="docs").items():
        setattr(parser_args, k, v)
    assert fleet.cmd_objective(parser_args) == 0
    assert seen["objective"] == "Build the thing."
    assert seen["department"] == "docs"


def test_objective_plain_text_unchanged(monkeypatch):
    fleet = _load_fleet_cli()
    seen = {}

    async def fake_submit(req):
        seen.update(req)
        return {"status": "succeeded", "tasks": {}}

    monkeypatch.setattr(fleet, "_submit", fake_submit)
    a = type("A", (), {})()
    for k, v in dict(objective="Plain text", repo=None, temp=True, profile=None, resume=None, department=None).items():
        setattr(a, k, v)
    assert fleet.cmd_objective(a) == 0
    assert seen["objective"] == "Plain text" and seen["sandbox_temp"] is True
