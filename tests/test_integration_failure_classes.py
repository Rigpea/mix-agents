"""Whole-suite integration failures are classified before anyone replans: flaky, pre-existing on the base, or a regression."""

import subprocess
from pathlib import Path

from mix_agents.tools.sandbox import Sandbox
from mix_agents.tools.worker_tools import classify_failures, failed_test_ids


def test_failed_test_ids_from_summary_and_verbose_lines():
    out = ("tests/test_a.py::test_one FAILED                [ 50%]\n"
           "tests/test_a.py::test_two PASSED\n"
           "=========================== short test summary info ============================\n"
           "FAILED tests/test_a.py::test_one - AssertionError\n"
           "ERROR tests/test_b.py::test_setup[sqlite] - fixture error\n"
           "1 failed, 1 passed, 1 error in 0.1s\n")
    assert failed_test_ids(out) == ["tests/test_a.py::test_one", "tests/test_b.py::test_setup[sqlite]"]


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def test_classify_flaky_pre_existing_and_regression(tmp_path, monkeypatch):
    monkeypatch.setenv("MIX_NO_PROVISION", "1")
    root = tmp_path / "ws"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "tests").mkdir()
    marker = tmp_path / "flaky-marker"
    (root / "tests" / "test_base.py").write_text(
        "from pathlib import Path\n"
        "def test_pre_existing():\n    assert False  # broken before this task\n"
        f"def test_flaky():\n    m = Path({str(marker)!r})\n    if not m.exists():\n        m.write_text('x')\n        assert False\n"
        "def test_fine():\n    assert True\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    base = _git(root, "rev-parse", "HEAD").strip()
    (root / "tests" / "test_new.py").write_text("def test_regression():\n    assert False  # introduced by this task\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "task")
    head = _git(root, "rev-parse", "HEAD").strip()
    sb = Sandbox(root=root, repo=None, branch="main", created=True, base_rev=base)
    marker.write_text("x")          # the whole-suite run already tripped the flaky test once; alone it passes now
    failed = ["tests/test_base.py::test_pre_existing", "tests/test_base.py::test_flaky", "tests/test_new.py::test_regression"]
    cls = classify_failures(sb, failed, base)
    assert cls == {"flaky": ["tests/test_base.py::test_flaky"],
                   "pre_existing": ["tests/test_base.py::test_pre_existing"],
                   "regressions": ["tests/test_new.py::test_regression"]}
    assert _git(root, "rev-parse", "HEAD").strip() == head and _git(root, "status", "--porcelain").strip() == ""


def test_classify_returns_none_without_node_ids(tmp_path):
    sb = Sandbox(root=tmp_path, repo=None, branch="main", created=True, base_rev=None)
    assert classify_failures(sb, [], None) is None
    assert classify_failures(sb, ["HARNESS: timeout"], None) is None
