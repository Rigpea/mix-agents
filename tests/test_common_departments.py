"""YAML-defined departments: pack loading, generic checks evidence (tools optional, mechanical findings authoritative), artefact
evidence (required files/sections, placeholders), routing descriptions, artefact scoring."""
import json
import subprocess
import textwrap
from pathlib import Path

import pytest
import yaml

from mix_agents.departments import DEPARTMENTS_DIR, department_descriptions, department_names, evidence_collector, load_department
from mix_agents.departments.common import build_from_yaml, load_spec, make_prompt_fns
from mix_agents.departments.common.evidence import check_artifacts, collect_artifact_evidence, collect_checks_evidence, files_since_baseline, run_tool
from mix_agents.tools import Sandbox

SPEC = {
    "name": "_tmpdept", "description": "temporary test department", "evidence": "checks", "direct_build": True, "direct_task_class": "x",
    "plan_rules": "This is a TEMP objective.", "worker_preface": "Read the checklist first.",
    "roles": {"codex_builder": {"prompt": "You build.", "rubrics": ["checklists/a.md"]}, "_tmpdept.auditor": {"prompt": "You audit. End with VERDICT.", "rubrics": []}},
    "tools": [{"name": "echo-ok", "argv": ["python", "-c", "print('fine')"]},
              {"name": "fails", "argv": ["python", "-c", "import sys; print('bad'); sys.exit(2)"]},
              {"name": "advisory-fail", "argv": ["python", "-c", "import sys; sys.exit(1)"], "advisory": True},
              {"name": "missing-tool", "argv": ["definitely-not-a-program-xyz", "--version"]},
              {"name": "gated", "argv": ["python", "-c", "print(1)"], "when_file": "nope.toml"}],
    "artifacts": {"required_files": ["docs/spec.md"], "required_headings": {"docs/spec.md": ["Problem", "Acceptance criteria"]}, "min_words": 20},
}


@pytest.fixture
def tmp_dept():
    d = DEPARTMENTS_DIR / "_tmpdept"
    (d / "rubrics" / "checklists").mkdir(parents=True, exist_ok=True)
    (d / "rubrics" / "checklists" / "a.md").write_text("## Checklist A\n- MUST do X\n")
    (d / "department.yaml").write_text(yaml.safe_dump(SPEC, sort_keys=False))
    (d / "__init__.py").write_text("from pathlib import Path\nfrom mix_agents.departments.common import register_yaml_pack\nregister_yaml_pack(Path(__file__).resolve().parent)\n")
    yield d
    import shutil
    shutil.rmtree(d, ignore_errors=True)


def _git_sandbox(tmp_path: Path) -> Sandbox:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitkeep").write_text("")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=tmp_path, check=True)
    return Sandbox(root=tmp_path)


class _Fleet:
    def __init__(self, text):
        class R:
            calls = []
            @staticmethod
            def complete(cap, msgs, **kw):
                R.calls.append((cap, kw.get("task_class")))
                return type("X", (), {"content": text})(), None
        self.router = R


def test_yaml_pack_builds_a_department_with_prompts_rules_and_description(tmp_dept):
    d = build_from_yaml(tmp_dept)
    assert d.name == "_tmpdept" and d.evidence == "checks:_tmpdept" and d.direct_build and d.default_worker_role == "codex_builder"
    assert d.prompt("codex_builder").startswith("You build.") and "MUST do X" in d.prompt("codex_builder")
    assert "This is a TEMP objective." in d.prompt_fns["decompose"]("o", None, 4)
    assert d.prompt_fns["worker"]({"title": "t", "prompt": "p"}, None, None, {}, None).startswith("Read the checklist first.")
    rp = d.prompt_fns["review"]({"title": "t", "required_role": "codex_builder", "prompt": "p", "acceptance_criteria": ["a"]}, "out", 1,
                                {"files_changed": ["x.py"], "tests_executed": 1, "tests_passed": 1, "tests_failed": 0, "audit_verdict": "PASS", "checks": [{"name": "echo-ok", "status": "pass"}]})
    assert "_tmpdept audit: verdict=PASS" in rp and "Checks:" in rp
    assert "_tmpdept" not in department_names() or load_department("_tmpdept").description == "temporary test department"
    assert evidence_collector("checks:_tmpdept") is collect_checks_evidence and evidence_collector("artifact:x") is collect_artifact_evidence


def test_run_tool_handles_pass_fail_advisory_missing_and_gated(tmp_path, tmp_dept):
    spec = load_spec(tmp_dept)
    results = {t["name"]: run_tool(tmp_path, t, changed=["a.py"]) for t in spec["tools"]}
    assert results["echo-ok"]["status"] == "pass" and results["echo-ok"]["material"] is False
    assert results["fails"]["status"] == "fail" and results["fails"]["material"] is True and "bad" in results["fails"]["output"]
    assert results["advisory-fail"]["status"] == "fail" and results["advisory-fail"]["material"] is False
    assert results["missing-tool"]["status"] == "skipped" and "not installed" in results["missing-tool"]["reason"]
    assert results["gated"]["status"] == "skipped" and "absent" in results["gated"]["reason"]


def test_checks_evidence_runs_tools_and_mechanical_failure_overrides_auditor(tmp_path, tmp_dept):
    sb = _git_sandbox(tmp_path)
    (tmp_path / "a.py").write_text("A = 1\n")
    fleet = _Fleet("all good\nVERDICT: PASS\nmaterial: 0, minor: 0")
    ev = collect_checks_evidence(sb, {"id": "t1", "parent_id": "o1", "title": "a", "evidence_kind": "checks:_tmpdept"}, fleet)
    assert ev["evidence_kind"] == "checks:_tmpdept" and {c["name"]: c["status"] for c in ev["checks"]}["fails"] == "fail"
    assert ev["audit_verdict"] == "FAIL" and ev["audit_material"] >= 1 and "fails: exit 2" in ev["test_output"]
    assert fleet.router.calls[-1] == ("dept.auditor", "_tmpdept_audit") and Path(ev["audit_path"]).exists()


def test_artifact_checks_find_missing_files_sections_and_placeholders(tmp_path, tmp_dept):
    spec = load_spec(tmp_dept)
    assert [f["rule"] for f in check_artifacts(tmp_path, spec, [])] == ["required_file"]
    (tmp_path / "docs").mkdir(); (tmp_path / "docs" / "spec.md").write_text("# Spec\n\n## Problem\nshort TODO\n")
    rules = {f["rule"] for f in check_artifacts(tmp_path, spec, [])}
    assert rules == {"required_heading", "min_words", "placeholder"}
    (tmp_path / "docs" / "spec.md").write_text("# Spec\n\n## Problem\n" + "word " * 30 + "\n\n## Acceptance criteria\n- Given x when y then z\n")
    assert check_artifacts(tmp_path, spec, []) == []


def test_artifact_evidence_through_the_collector(tmp_path, tmp_dept):
    sb = _git_sandbox(tmp_path)
    (tmp_path / "docs").mkdir(); (tmp_path / "docs" / "spec.md").write_text("# Spec\n\n## Problem\n" + "w " * 40 + "\n## Acceptance criteria\n- a\n")
    fleet = _Fleet("fine\nVERDICT: PASS\nmaterial: 0, minor: 1")
    ev = collect_artifact_evidence(sb, {"id": "t2", "parent_id": "o1", "title": "spec", "evidence_kind": "artifact:_tmpdept"}, fleet)
    assert ev["evidence_kind"] == "artifact:_tmpdept" and ev["artifact_findings"] == []
    # the spec's tools run for artefact departments too; its 'fails' tool is material, so the mechanical verdict overrides the auditor
    assert {c["name"]: c["status"] for c in ev["checks"]}["fails"] == "fail" and ev["audit_verdict"] == "FAIL"
    spec_no_tools = {**SPEC, "tools": []}
    (DEPARTMENTS_DIR / "_tmpdept" / "department.yaml").write_text(yaml.safe_dump(spec_no_tools, sort_keys=False))
    ev = collect_artifact_evidence(sb, {"id": "t3", "parent_id": "o1", "title": "spec", "evidence_kind": "artifact:_tmpdept"}, fleet)
    assert ev["checks"] == [] and ev["audit_verdict"] == "PASS" and ev["audit_minor"] == 1


def test_routing_descriptions_cover_every_department():
    d = department_descriptions()
    assert set(d) >= {"engineering", "design", "backend", "vcs"} and all(v for v in d.values())


def test_bench_artifact_scoring(tmp_path, tmp_dept):
    from mix_agents.bench.harness import BenchTask, score_artifact
    task = BenchTask(id="x", category="c", capability="codex_builder", task_class="x", prompt="p", scoring="artifact", department="_tmpdept")
    sb = Sandbox(root=tmp_path)
    s0, d0 = score_artifact(sb, task)
    assert s0 < 1.0 and "required_file" in d0
    (tmp_path / "docs").mkdir(); (tmp_path / "docs" / "spec.md").write_text("# S\n\n## Problem\n" + "w " * 40 + "\n## Acceptance criteria\n- a\n")
    assert score_artifact(sb, task) == (1.0, "artefacts ok")


def test_integration_evidence_with_only_an_id_and_kind(tmp_path, tmp_dept):
    """The Manager's whole-workspace call passes {"id", "evidence_kind"} only (measured 2026-10-07: a missing kind crashed the first
    run of the YAML departments)."""
    sb = _git_sandbox(tmp_path)
    (tmp_path / "a.py").write_text("A = 1\n")
    fleet = _Fleet("ok\nVERDICT: PASS\nmaterial: 0, minor: 0")
    ev = collect_checks_evidence(sb, {"id": "integration", "evidence_kind": "checks:_tmpdept"}, fleet, all_pages=True)
    assert ev["evidence_kind"] == "checks:_tmpdept" and ev["audit_verdict"] in ("PASS", "FAIL")
    ev2 = collect_artifact_evidence(sb, {"id": "integration", "evidence_kind": "artifact:_tmpdept"}, fleet, all_pages=True)
    assert ev2["evidence_kind"] == "artifact:_tmpdept"


def test_integration_audit_sees_files_committed_since_the_baseline(tmp_path, tmp_dept):
    sb = _git_sandbox(tmp_path)
    sb.commit_baseline("task setup")
    (tmp_path / "a.py").write_text("A = 1\n")
    subprocess.run(["git", "add", "a.py"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "feat: a"], cwd=tmp_path, check=True)
    assert sb.changed_files() == [] and files_since_baseline(sb) == ["a.py"]
    fleet = _Fleet("a.py:1 fine\nVERDICT: PASS\nmaterial: 0, minor: 0")
    ev = collect_checks_evidence(sb, {"id": "integration", "evidence_kind": "checks:_tmpdept"}, fleet, all_pages=True)
    assert "a.py" in Path(ev["audit_path"]).read_text()


def test_auditor_fail_without_material_findings_is_normalised_to_pass(tmp_path, tmp_dept):
    (tmp_dept / "department.yaml").write_text(yaml.safe_dump({k: v for k, v in SPEC.items() if k != "tools"}, sort_keys=False))   # no failing tool
    sb = _git_sandbox(tmp_path)
    (tmp_path / "docs").mkdir(); (tmp_path / "docs" / "spec.md").write_text("# Spec\n\n## Problem\n" + "w " * 40 + "\n## Acceptance criteria\n- a\n")
    fleet = _Fleet("No file:line findings can be produced.\nVERDICT: FAIL\nmaterial: 0, minor: 0")
    ev = collect_artifact_evidence(sb, {"id": "t9", "evidence_kind": "artifact:_tmpdept"}, fleet)
    assert ev["audit_verdict"] == "PASS" and ev["audit_material"] == 0 and "normalised" in Path(ev["audit_path"]).read_text()


def test_truncated_audit_input_is_announced_not_silent(tmp_path, tmp_dept):
    from mix_agents.departments.common import evidence as E
    sb = _git_sandbox(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "spec.md").write_text("# Spec\n\n## Problem\n" + ("line of words here\n" * 4000) + "\n## Acceptance criteria\n- a\n")
    captured = {}
    class R:
        @staticmethod
        def complete(cap, msgs, **kw):
            captured["user"] = msgs[-1].content
            return type("X", (), {"content": "ok\nVERDICT: PASS\nmaterial: 0, minor: 0"})(), None
    fleet = type("F", (), {"router": R})()
    collect_artifact_evidence(sb, {"id": "t10", "evidence_kind": "artifact:_tmpdept"}, fleet)
    assert "HARNESS: file truncated here" in captured["user"] and "do not report anything after line" in captured["user"]
    assert len(captured["user"]) < E.MAX_FILE_CHARS * 1.6


def test_worker_prompt_names_the_fleet_root_and_forbids_touching_it(tmp_dept):
    from mix_agents import settings
    d = build_from_yaml(tmp_dept)
    text = d.prompt_fns["worker"]({"title": "t", "prompt": "p"}, None, None, {}, None)
    assert str(settings.ROOT) in text and "Never install, vendor, copy or modify the fleet" in text
    assert "never create tasks to install, import, vendor or configure the fleet" in d.prompt_fns["decompose"]("o", None, 4)


def test_ceo_prerequisites_about_the_fleet_are_dropped():
    from mix_agents.agents.manager import ManagerAgent
    advice = ('Add these first. {"new_tasks": [{"key": "t_fleet_install", "title": "Install the mix_agents harness in the sandbox", "prompt": "pip install the fleet"},'
              ' {"key": "t0_harness_import", "title": "Make the harness import work", "prompt": "fix mix_agents import"},'
              ' {"key": "t_models", "title": "Add the User model", "prompt": "SQLAlchemy model + migration"}]}')
    assert [t["key"] for t in ManagerAgent._ceo_new_tasks(advice)] == ["t_models"]
    advice2 = ('{"new_tasks": [{"key": "env2", "title": "Fix bare python -m pytest SIGSEGV (exit 139) in harness workspaces", "prompt": "x"},'
               ' {"key": "t_pytest139_repro", "title": "Reproduce or disprove bare pytest exit 139 under fleet concurrency", "prompt": "y"},'
               ' {"key": "t_bench", "title": "Add bench/bench_core.py", "prompt": "timeit harness"}]}')
    assert [t["key"] for t in ManagerAgent._ceo_new_tasks(advice2)] == ["t_bench"]


def test_fleet_module_tools_import_the_fleet_even_with_a_shadowing_workspace_dir(tmp_path):
    (tmp_path / "mix_agents").mkdir(); (tmp_path / "mix_agents" / "__init__.py").write_text("raise RuntimeError('shadow')\n")
    r = run_tool(tmp_path, {"name": "docs", "argv": ["python", "-m", "mix_agents.departments.docs.checks", "."]}, changed=[])
    assert r["status"] in ("pass", "fail") and "No module named" not in (r.get("output") or "") and "shadow" not in (r.get("output") or "")


def test_worker_shell_denies_package_installs(tmp_path):
    from mix_agents.tools import ToolRunner
    from mix_agents.tools.sandbox import SandboxError
    sb = _git_sandbox(tmp_path)
    tr = ToolRunner(sb)
    for cmd in ("python -m pip install -e .", "pip install requests", "uv pip install x", "npm install -g axe"):
        with pytest.raises(SandboxError):
            tr._t_run_command(cmd)
    from mix_agents.tools.worker_tools import _is_package_install
    for ok in (".venv/bin/pip install -e .", "uv sync", "uv add httpx", "uv run pytest -q", "python -m venv .venv"):
        assert not _is_package_install(ok.split()), ok
    assert "PYTHONPATH" in sb.clean_env() and sb.clean_env()["PIP_REQUIRE_VIRTUALENV"] == "1"


def test_harness_prefers_the_workspace_venv(tmp_path):
    import sys
    from mix_agents.tools.sandbox import workspace_python
    assert workspace_python(tmp_path) == sys.executable
    (tmp_path / ".venv" / "bin").mkdir(parents=True); (tmp_path / ".venv" / "bin" / "python").write_text("")
    assert workspace_python(tmp_path).endswith("/.venv/bin/python")


def test_dropped_fleet_prerequisites_leave_no_dangling_dependency():
    from mix_agents.agents.manager import ManagerAgent
    advice = ('{"new_tasks": [{"key": "cs1-fleet", "title": "Install the mix_agents harness", "prompt": "x"},'
              ' {"key": "cs1-tlpp", "title": "Add the erasure test", "prompt": "y", "depends_on": ["cs1-fleet"]}]}')
    out = ManagerAgent._ceo_new_tasks(advice)
    assert [t["key"] for t in out] == ["cs1-tlpp"] and out[0]["depends_on"] == []


def test_plan_validation_prunes_unknown_dependencies_instead_of_raising():
    from mix_agents.agents.manager import _validate_tasks
    from mix_agents.departments import load_department
    tasks, coerced = _validate_tasks([{"key": "a", "title": "A", "task_class": "feature_coding", "required_role": "coding_worker", "prompt": "p",
                                       "depends_on": ["ghost"]}], set(), load_department("engineering"))
    assert tasks[0]["depends_on"] == [] and any("ghost" in c for c in coerced)


def test_direct_build_ignores_ceo_prerequisites():
    """The owner's rule: GPT builds, the board judges; environment prerequisites are the operator's, never plan tasks."""
    from mix_agents.agents.manager import ManagerAgent
    import inspect
    src = inspect.getsource(ManagerAgent._defer_for)
    assert "if self.dept.direct_build:" in src and "CEO prerequisite task(s) ignored" in src


def test_audit_input_puts_documents_before_data_files(tmp_path, tmp_dept):
    sb = _git_sandbox(tmp_path)
    (tmp_path / "docs").mkdir(); (tmp_path / "docs" / "spec.md").write_text("# Spec\n\n## Problem\n" + "w " * 40 + "\n## Acceptance criteria\n- a\n")
    (tmp_path / "docs" / "evidence.json").write_text("{" + ",".join(f'"k{i}": {i}' for i in range(20000)) + "}")
    captured = {}
    class R:
        @staticmethod
        def complete(cap, msgs, **kw):
            captured["user"] = msgs[-1].content
            return type("X", (), {"content": "ok\nVERDICT: PASS\nmaterial: 0, minor: 0"})(), None
    collect_artifact_evidence(sb, {"id": "t11", "evidence_kind": "artifact:_tmpdept"}, type("F", (), {"router": R})())
    assert captured["user"].index("--- docs/spec.md ---") < captured["user"].index("--- docs/evidence.json ---")


def test_required_headings_apply_only_the_most_specific_pattern(tmp_path):
    (tmp_path / "docs" / "architecture").mkdir(parents=True)
    (tmp_path / "docs" / "architecture" / "overview.md").write_text("# O\n\n## Context\nx\n\n## Containers\ny\n")
    (tmp_path / "docs" / "architecture" / "plan-x.md").write_text("# P\n\n## Goal\nx\n\n## Chunks\ny\n")
    spec = {"artifacts": {"required_headings": {"docs/architecture/*.md": ["Context", "Containers"], "docs/architecture/plan-*.md": ["Goal", "Chunks"]}}}
    assert check_artifacts(tmp_path, spec, []) == []
    (tmp_path / "docs" / "architecture" / "plan-y.md").write_text("# P\n\n## Goal\nx\n")
    findings = check_artifacts(tmp_path, spec, [])
    assert [(f["file"], f["message"]) for f in findings] == [("docs/architecture/plan-y.md", "missing section 'Chunks'")]
