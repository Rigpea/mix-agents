"""Every YAML-defined department loads with its checklists in the role prompts, its plan rules in the decompose prompt, a routing
description, and (where it has one) its mechanical checks module."""
from pathlib import Path

import pytest

from mix_agents.departments import DEPARTMENTS_DIR, department_descriptions, department_names, load_department
from mix_agents.departments.common import load_spec

YAML_DEPTS = sorted(p.name for p in DEPARTMENTS_DIR.iterdir() if (p / "department.yaml").exists() and not p.name.startswith("_"))


@pytest.mark.parametrize("name", YAML_DEPTS)
def test_yaml_department_loads_with_checklists_rules_and_description(name):
    d = load_department(name)
    spec = load_spec(DEPARTMENTS_DIR / name)
    assert d.name == name and d.description and name in department_names() and department_descriptions()[name] == d.description
    assert d.direct_build is bool(spec.get("direct_build", True)) and d.evidence.startswith((f"{spec['evidence']}:", "tests"))
    for role, r in (spec.get("roles") or {}).items():
        text = d.prompt(role)
        assert text.startswith((r.get("prompt") or "").strip()[:40]), role
        for rub in r.get("rubrics") or []:
            p = DEPARTMENTS_DIR / name / "rubrics" / rub
            assert p.exists(), f"{name}: missing checklist {rub}"
            assert p.read_text(encoding="utf-8").strip()[:60] in text, f"{name}: {rub} not appended to {role}"
    plan = d.prompt_fns["decompose"]("objective", None, 6)
    assert (spec.get("plan_rules") or "")[:40] in plan
    if spec.get("evidence") == "checks":
        assert spec.get("tools"), f"{name}: checks department without tools"
    if spec.get("evidence") == "artifact":
        assert (spec.get("artifacts") or {}).get("required_files"), f"{name}: artifact department without required files"
    assert (DEPARTMENTS_DIR / name / "VENDORED.yaml").exists(), f"{name}: no VENDORED.yaml"
    assert (Path("docs") / f"{name}-department" / "PROPOSAL.md").exists(), f"{name}: no proposal doc"


def test_qa_checks_catch_sleeps_skips_and_assertion_free_tests(tmp_path):
    from mix_agents.departments.qa.checks import scan
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_bad.py").write_text(
        "import time, pytest\n\ndef test_slow():\n    time.sleep(2)\n    assert True\n\n@pytest.mark.skip\ndef test_skipped():\n    assert 1 == 1\n\n"
        "def test_nothing():\n    x = 1\n    y = x + 1\n\ndef test_good():\n    assert 1 + 1 == 2\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["QA-NOASSERT", "QA-SKIP", "QA-SLEEP", "QA-TRUE"]
    assert not [f for f in scan(tmp_path) if "test_good" in f["message"]]


def test_database_checks_catch_missing_downgrade_destructive_and_dynamic(tmp_path):
    from mix_agents.departments.database.checks import scan
    d = tmp_path / "migrations" / "versions"; d.mkdir(parents=True)
    (d / "001_bad.py").write_text("from alembic import op\ndef upgrade():\n    op.drop_column('users', 'email')\n    for t in ['a','b']:\n        op.create_table(t)\n    op.execute(f\"DELETE FROM x WHERE y={1}\")\n")
    (d / "002_ok.py").write_text("from alembic import op\ndef upgrade():\n    # approved-destructive: owner 2026-10-07, backup verified\n    op.drop_column('users', 'email')\ndef downgrade():\n    op.add_column('users', 'email')\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["DB-DESTRUCTIVE", "DB-DYNAMIC", "DB-NO-DOWNGRADE", "DB-STRING-SQL"]
    assert not [f for f in scan(tmp_path) if f["file"].endswith("002_ok.py")]


def test_devops_checks_catch_image_and_workflow_rules(tmp_path):
    from mix_agents.departments.devops.checks import scan
    (tmp_path / "Dockerfile").write_text("FROM python:latest\nENV API_TOKEN=abcdefghijklmnop\nCMD [\"python\"]\n")
    wf = tmp_path / ".github" / "workflows"; wf.mkdir(parents=True)
    (wf / "ci.yml").write_text("on: pull_request_target\npermissions: write-all\njobs:\n  t:\n    steps:\n      - uses: actions/checkout@v4\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}\n      - run: echo ${{ github.event.pull_request.title }}\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["CI-INJECTION", "CI-PRT-CHECKOUT", "CI-UNPINNED", "CI-WRITE-ALL", "DOCKER-ROOT", "DOCKER-SECRET", "DOCKER-UNPINNED"]
