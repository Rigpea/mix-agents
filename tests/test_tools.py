import json
import subprocess
from pathlib import Path

import pytest

from mix_agents.providers import CompletionResult, Message
from mix_agents.routing import Router
from mix_agents.tools import Sandbox, SandboxError, ToolRunner
from tests.conftest import FakeClient, ok_result


@pytest.fixture
def sb():
    s = Sandbox.temp()
    yield s
    s.remove()


def test_sandbox_confines_paths(sb):
    assert sb.resolve("a/b.py") == sb.root / "a" / "b.py"
    for bad in ["/etc/passwd", "../x", "a/../../x", ".env", "sub/.env", "keys/id_rsa", "x.pem", "~/x"]:
        with pytest.raises(SandboxError):
            sb.resolve(bad)


def test_tools_write_read_list_and_track_changes(sb):
    tr = ToolRunner(sb)
    assert tr.call("write_file", json.dumps({"path": "pkg/mod.py", "content": "X = 1\n"})).startswith("wrote")
    assert tr.call("read_file", json.dumps({"path": "pkg/mod.py"})) == "1| X = 1"
    assert "pkg/mod.py" in tr.call("list_files", json.dumps({"path": "."}))
    assert tr.call("read_file", json.dumps({"path": "../../etc/passwd"})).startswith("ERROR")
    assert tr.stats.tool_calls == 4 and tr.stats.errors == 1
    assert sb.changed_files() == ["pkg/mod.py"] and "X = 1" in sb.diff()


def test_run_command_allowlist_and_pytest_parsing(sb):
    tr = ToolRunner(sb)
    tr.call("write_file", json.dumps({"path": "test_x.py", "content": "def test_a(): assert 1\ndef test_b(): assert 0\n"}))
    out = tr.call("run_command", json.dumps({"command": "python -m pytest -q -p no:cacheprovider"}))
    assert out.startswith("exit=1")
    assert (tr.stats.tests_executed, tr.stats.tests_passed, tr.stats.tests_failed) == (2, 1, 1)
    assert tr.call("run_command", json.dumps({"command": "rm -rf ."})).startswith("ERROR")
    assert tr.call("run_command", json.dumps({"command": "cat /etc/passwd"})).startswith("ERROR")
    assert tr.call("run_command", json.dumps({"command": "python -c 'print(1)' && ls"})).startswith("ERROR")


def test_run_command_has_clean_env(sb, monkeypatch):
    monkeypatch.setenv("OPENROUTER_KEY_CODING", "sk-or-v1-" + "z" * 40)
    tr = ToolRunner(sb)
    out = tr.call("run_command", json.dumps({"command": "python -c 'import os; print(sorted(k for k in os.environ if \"KEY\" in k))'"}))
    assert "[]" in out


def test_worktree_sandbox_from_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    (repo / "README.md").write_text("hi\n")
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    sb = Sandbox.worktree(repo, "obj-1", tmp_path / "wt")
    assert (sb.root / "README.md").read_text() == "hi\n" and sb.branch == "mix/obj-1"
    ToolRunner(sb).call("write_file", json.dumps({"path": "new.py", "content": "pass\n"}))
    assert sb.changed_files() == ["new.py"]
    assert not (repo / "new.py").exists()  # main checkout untouched
    sb.remove()
    assert sb.root.exists()                    # GIT-015: a dirty worktree is never removed without force (the Git Manager reports it)
    sb.remove(force=True)
    assert not sb.root.exists()


def tool_call(cid, name, args):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def test_router_tool_loop_executes_tools_and_aggregates(cmap, guard, sink, sb):
    tr = ToolRunner(sb)
    first = ok_result(content=None, cost=0.001)
    first.tool_calls = [tool_call("c1", "write_file", {"path": "a.py", "content": "A=1\n"}), tool_call("c2", "read_file", {"path": "a.py"})]
    second = ok_result(content="done", cost=0.002)
    clients = {"cheap/model": FakeClient([first, second]), "pricey/model": FakeClient([])}
    router = Router(cmap, guard, sink, client_factory=lambda c: clients[c.model], has_key=lambda k: True)
    res, rec = router.complete_with_tools("coding_worker", [Message("user", "make a.py")], tools=tr.specs(), tool_executor=tr.call,
                                          task_id="t1", task_class="x")
    assert res.content == "done" and rec.tool_calls == 2 and rec.retries == 1
    assert rec.cost_usd == pytest.approx(0.003)
    # second request carried the assistant tool_calls and the tool results
    msgs = clients["cheap/model"].requests[1].messages
    assert msgs[1].role == "assistant" and msgs[1].tool_calls and msgs[2].role == "tool" and msgs[2].tool_call_id == "c1"
    assert (sb.root / "a.py").read_text() == "A=1\n"
    assert guard.status()["spent_usd"] == pytest.approx(0.003)


def test_router_tool_loop_stops_at_max_rounds(cmap, guard, sink, sb):
    tr = ToolRunner(sb)
    looping = ok_result(content=None)
    looping.tool_calls = [tool_call("c", "list_files", {"path": "."})]
    clients = {"cheap/model": FakeClient([looping] * 5), "pricey/model": FakeClient([])}
    router = Router(cmap, guard, sink, client_factory=lambda c: clients[c.model], has_key=lambda k: True)
    _, rec = router.complete_with_tools("coding_worker", [Message("user", "x")], tools=tr.specs(), tool_executor=tr.call,
                                        task_id="t1", task_class="x", max_rounds=3)
    assert rec.final_status == "failed" and "exceeded" in rec.error and rec.tool_calls == 3


def test_collect_evidence_runs_tests_itself(sb):
    from mix_agents.tools import collect_evidence
    tr = ToolRunner(sb)
    tr.call("write_file", json.dumps({"path": "mod.py", "content": "def f(): return 1\n"}))
    tr.call("write_file", json.dumps({"path": "test_mod.py", "content": "from mod import f\ndef test_f(): assert f() == 1\ndef test_g(): assert f() == 2\n"}))
    ev = collect_evidence(sb, tr.stats)             # the agent never ran pytest; the harness does
    assert ev["tests_run_by"] == "harness" and (ev["tests_executed"], ev["tests_passed"], ev["tests_failed"]) == (2, 1, 1)
    assert ev["files_changed"] == ["mod.py", "test_mod.py"] and "def f" in ev["diff"]
    empty = Sandbox.temp()
    try:
        assert collect_evidence(empty)["tests_run_by"] == "none"
    finally:
        empty.remove()



def test_search_find_edit_and_ranges(sb):
    from mix_agents.tools import repo_map
    tr = ToolRunner(sb)
    tr.call("write_file", json.dumps({"path": "pkg/a.py", "content": "def alpha():\n    return 1\n\ndef beta():\n    return alpha() + 1\n"}))
    tr.call("write_file", json.dumps({"path": "tests/test_a.py", "content": "from pkg.a import beta\ndef test_b(): assert beta() == 2\n"}))
    hits = tr.call("search_files", json.dumps({"pattern": r"def (alpha|beta)", "path": "."}))
    assert "pkg/a.py:1: def alpha():" in hits and "pkg/a.py:4: def beta():" in hits
    assert tr.call("find_files", json.dumps({"glob": "**/test_*.py"})) == "tests/test_a.py"
    assert tr.call("edit_file", json.dumps({"path": "pkg/a.py", "old_text": "return 1\n", "new_text": "return 10\n"})).startswith("edited")
    assert "10" in (sb.root / "pkg/a.py").read_text()
    assert tr.call("edit_file", json.dumps({"path": "pkg/a.py", "old_text": "return", "new_text": "x"})).startswith("ERROR")  # not unique
    ranged = tr.call("read_file", json.dumps({"path": "pkg/a.py", "start_line": 4, "end_line": 5}))
    assert ranged.startswith("4| def beta():") and "5|" in ranged
    assert tr.call("run_command", json.dumps({"command": "git status --porcelain"})).startswith("exit=0")
    assert tr.call("run_command", json.dumps({"command": "git push origin main"})).startswith("ERROR")
    m = repo_map(sb)
    assert "pkg/" in m and "pkg/a.py" in m and "tests/test_a.py" in m


def test_commit_baseline_hides_setup_files_from_diff(tmp_path):
    from mix_agents.tools.sandbox import Sandbox
    sb = Sandbox.temp(prefix="mix-test-")
    try:
        (sb.root / "search.py").write_text("def f(): return 1\n")
        assert "search.py" in sb.diff()
        rev = sb.commit_baseline("setup")
        assert rev == sb.base_rev and sb.diff() == "" and sb.changed_files() == []
        (sb.root / "search.py").write_text("def f(): return 2\n")
        assert "return 2" in sb.diff() and sb.changed_files() == ["search.py"]
    finally:
        sb.remove()


def test_test_writing_revert_restores_pre_task_state_not_baseline(tmp_path):
    """Regression: a file created by an earlier task (uncommitted) must survive a later test-writing task's revert."""
    from mix_agents.orchestrator.agents import _checkpoint_before_task, _guard_test_writing
    from mix_agents.tools.sandbox import Sandbox
    sb = Sandbox.temp(prefix="mix-test-")
    try:
        (sb.root / "csvstats.py").write_text("def column_stats(): return 1\n")      # task 1's work, uncommitted
        task2 = {"id": "t2", "task_class": "test_writing"}
        _checkpoint_before_task(sb, task2)                                          # pre-task checkpoint
        (sb.root / "test_csvstats.py").write_text("from csvstats import column_stats\n")
        (sb.root / "csvstats.py").write_text("def column_stats(): return 2\n")      # task 2 edits code under test
        ev = _guard_test_writing(sb, task2, {"files_changed": ["csvstats.py", "test_csvstats.py"], "test_output": ""})
        assert ev["reverted_non_test_files"] == ["csvstats.py"] and ev["files_changed"] == ["test_csvstats.py"]
        assert (sb.root / "csvstats.py").read_text() == "def column_stats(): return 1\n"   # restored, not deleted
        assert (sb.root / "test_csvstats.py").exists()
    finally:
        sb.remove()


def test_run_command_timeout_is_clamped_and_never_crashes(sb):
    from mix_agents.tools import ToolRunner
    tr = ToolRunner(sb)
    (sb.root / "ok.py").write_text("print('hi')\n")
    out = tr.call("run_command", json.dumps({"command": "python ok.py", "timeout_s": 99999999999}))
    assert "hi" in out and not out.startswith("ERROR")
    out = tr.call("run_command", json.dumps({"command": "python ok.py", "timeout_s": "soon"}))
    assert "hi" in out
    out = tr.call("run_command", json.dumps({"command": "python ok.py", "timeout_s": -5}))
    assert "hi" in out


def test_pytest_counts_fall_back_to_progress_glyphs_when_quiet_hides_the_summary(sb):
    """A project whose addopts already has -q plus our -q prints only dots (measured 2026-10-07, first real repo)."""
    from mix_agents.tools.worker_tools import ToolRunner
    tr = ToolRunner(sb, allowed={"run_command"})
    tr._parse_pytest("..........                                                               [100%]")
    assert (tr.stats.tests_executed, tr.stats.tests_passed, tr.stats.tests_failed) == (10, 10, 0)
    tr._parse_pytest("tests/test_a.py ..F.                                                     [ 50%]\ntests/test_b.py E.                [100%]")
    assert (tr.stats.tests_executed, tr.stats.tests_passed, tr.stats.tests_failed) == (16, 14, 2)
    tr._parse_pytest("3 passed, 1 failed in 0.1s")                 # a summary line still wins; glyph lines are ignored then
    assert (tr.stats.tests_executed, tr.stats.tests_passed, tr.stats.tests_failed) == (20, 17, 3)


def test_asset_fetch_allowlist_and_record(tmp_path, monkeypatch):
    from mix_agents.tools import assets as A
    import urllib.request
    class R:
        def __init__(self, data): self.data = data
        def read(self, n=-1): return self.data
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: R(b"var htmx=1;"))
    (tmp_path / ".git").mkdir()
    r = A.fetch_asset("https://unpkg.com/htmx.org@2.0.8/dist/htmx.min.js", tmp_path, "static/vendor/htmx.min.js")
    assert (tmp_path / "static/vendor/htmx.min.js").read_bytes() == b"var htmx=1;" and len(r["sha256"]) == 64
    assert "htmx.org@2.0.8" in (tmp_path / "docs/assets/ASSETS.md").read_text()
    import pytest
    with pytest.raises(ValueError):
        A.fetch_asset("https://evil.example.com/x.js", tmp_path, "static/x.js")
    with pytest.raises(ValueError):
        A.fetch_asset("https://unpkg.com/x.js", tmp_path, "../outside.js")
    assert A.needs_from_output("done. NEEDS-ASSET: https://unpkg.com/a@1/a.js -> static/vendor/a.js.") == [("https://unpkg.com/a@1/a.js", "static/vendor/a.js")]


def test_ensure_workspace_env_creates_a_project_venv_once(tmp_path, monkeypatch):
    from mix_agents.tools.sandbox import ensure_workspace_env
    monkeypatch.delenv("MIX_NO_PROVISION", raising=False)
    assert ensure_workspace_env(tmp_path) is None                       # not a Python project
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = []\n[build-system]\nrequires = ["setuptools>=68"]\nbuild-backend = "setuptools.build_meta"\n[tool.setuptools]\npackages = []\n')
    py = ensure_workspace_env(tmp_path, timeout_s=600)
    assert py and py.endswith("/.venv/bin/python") and (tmp_path / ".venv" / ".mix-provisioned").exists()
    marker = (tmp_path / ".venv" / ".mix-provisioned").read_text()
    assert ensure_workspace_env(tmp_path) == py and (tmp_path / ".venv" / ".mix-provisioned").read_text() == marker   # cached


def test_reviewer_diff_puts_documents_first_and_stubs_large_data(tmp_path):
    import subprocess
    from mix_agents.tools import Sandbox
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.json").write_text("{" + ",".join(f'"k{i}": "{"x" * 40}"' for i in range(1200)) + "}\n")
    (tmp_path / "plan.md").write_text("# Plan\n\nthe document\n")
    d = Sandbox(root=tmp_path).diff(max_chars=200_000)
    assert d.index("b/plan.md") < d.index("b/a.json") and "data file" in d and "the document" in d
