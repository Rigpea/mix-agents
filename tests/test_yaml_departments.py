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


def test_docs_checks_catch_placeholders_links_and_missing_scripts(tmp_path):
    from mix_agents.departments.docs.checks import scan
    (tmp_path / "README.md").write_text("# X\n\nTODO write me. See [guide](docs/guide.md).\n\n```bash\npython scripts/run.py --fast\n```\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["DOCS-BROKEN-LINK", "DOCS-MISSING-SCRIPT", "DOCS-NO-QUICKSTART", "DOCS-PLACEHOLDER"]
    (tmp_path / "docs").mkdir(); (tmp_path / "docs" / "guide.md").write_text("# G\n"); (tmp_path / "scripts").mkdir(); (tmp_path / "scripts" / "run.py").write_text("")
    (tmp_path / "README.md").write_text("# X\n\n## Quick start\n\nSee [guide](docs/guide.md).\n\n```bash\npython scripts/run.py --fast\n```\n")
    assert scan(tmp_path) == []


def test_sre_checks_catch_sensitive_logs_alerts_without_runbooks_and_slo_without_sli(tmp_path):
    from mix_agents.departments.sre.checks import scan
    (tmp_path / "main.py").write_text("import logging, httpx\nfrom fastapi import FastAPI\napp = FastAPI()\nlog = logging.getLogger()\nlog.info('token %s', token)\nhttpx.get('http://x')\n")
    (tmp_path / "alerts.yml").write_text("groups:\n- name: g\n  rules:\n  - alert: HighErr\n    expr: x > 1\nslos:\n- name: avail\n  objective: 100\n  window: 30d\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["SRE-ALERT-NO-ACTION", "SRE-ALERT-NO-FOR", "SRE-ALERT-NO-RUNBOOK", "SRE-ALERT-NO-SEVERITY", "SRE-LOG-SENSITIVE",
                     "SRE-NO-HEALTH", "SRE-NO-READY", "SRE-NO-TIMEOUT", "SRE-SLO-100", "SRE-SLO-NO-SLI"]


def test_performance_checks_require_report_budget_test_and_local_targets(tmp_path):
    from mix_agents.departments.performance.checks import scan
    (tmp_path / "perf").mkdir(); (tmp_path / "perf" / "load.js").write_text("export default function () { http.get('https://api.acme.com/items') }\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["PERF-K6-NO-THRESHOLDS", "PERF-NO-BUDGET-TEST", "PERF-NO-REPORT", "PERF-REMOTE-TARGET"]
    (tmp_path / "docs" / "perf").mkdir(parents=True); (tmp_path / "docs" / "perf" / "x.md").write_text("# x\nafter: mean 3 ms\n")
    (tmp_path / "tests").mkdir(); (tmp_path / "tests" / "test_perf.py").write_text("def test_budget():\n    assert elapsed < 0.5\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["PERF-AVERAGE-ONLY", "PERF-K6-NO-THRESHOLDS", "PERF-NO-BASELINE", "PERF-NO-ENV", "PERF-REMOTE-TARGET", "PERF-SINGLE-RUN"]


def test_sre_checks_catch_logged_secrets_timeouts_alerts_and_health(tmp_path):
    from mix_agents.departments.sre.checks import scan
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text(
        "import logging, httpx\nfrom fastapi import FastAPI\nlog = logging.getLogger()\napp = FastAPI()\n\n@app.get('/items')\ndef items(token: str):\n"
        "    log.info(f'token={token}')\n    httpx.get('http://x')\n    return []\n")
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "alerts.yml").write_text("groups:\n- name: g\n  rules:\n  - alert: High5xx\n    expr: up == 0\n    labels: {team: a}\n    annotations: {summary: s}\n")
    (tmp_path / "slo.yaml").write_text("slos:\n- name: avail\n  objective: 100\n  window: 30d\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["SRE-ALERT-NO-FOR", "SRE-ALERT-NO-RUNBOOK", "SRE-ALERT-NO-SEVERITY", "SRE-LOG-SENSITIVE", "SRE-NO-HEALTH", "SRE-NO-READY",
                     "SRE-NO-TIMEOUT", "SRE-SLO-100", "SRE-SLO-NO-SLI"]
    (tmp_path / "app" / "main.py").write_text(
        "import logging, httpx\nfrom fastapi import FastAPI\nlog = logging.getLogger()\napp = FastAPI()\n\n@app.get('/health')\ndef h():\n    return {}\n\n"
        "@app.get('/ready')\ndef r():\n    return {}\n\n@app.get('/items')\ndef items():\n    log.info('ok')\n    httpx.get('http://x', timeout=5)\n    return []\n")
    (tmp_path / "ops" / "alerts.yml").write_text("groups:\n- name: g\n  rules:\n  - alert: High5xx\n    expr: up == 0\n    for: 5m\n    labels: {severity: page}\n"
                                               "    annotations: {summary: s, runbook_url: docs/runbooks/high5xx.md}\n")
    (tmp_path / "slo.yaml").write_text("slos:\n- name: avail\n  sli: {query: 'sum(rate(good[5m]))/sum(rate(valid[5m]))'}\n  objective: 99.9\n  window: 30d\n")
    assert scan(tmp_path) == []


def test_performance_checks_require_report_percentiles_budget_and_local_targets(tmp_path):
    from mix_agents.departments.performance.checks import scan
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["PERF-NO-BUDGET-TEST", "PERF-NO-REPORT"]
    (tmp_path / "docs" / "perf").mkdir(parents=True)
    (tmp_path / "docs" / "perf" / "x.md").write_text("# x\nThe average went from 10 ms to 5 ms.\n")
    (tmp_path / "perf").mkdir()
    (tmp_path / "perf" / "load.js").write_text("export default function () { http.get('https://api.example.com/items'); }\n")
    rules = sorted({f["rule"] for f in scan(tmp_path) if f["material"]})
    assert rules == ["PERF-AVERAGE-ONLY", "PERF-K6-NO-THRESHOLDS", "PERF-NO-BASELINE", "PERF-NO-BUDGET-TEST", "PERF-NO-ENV", "PERF-REMOTE-TARGET"]
    (tmp_path / "docs" / "perf" / "x.md").write_text("# x\nBaseline (commit 0123abcd, Python 3.12, 5 runs): p50 10 ms, p95 14 ms.\nAfter: p50 4 ms, p95 6 ms.\n")
    (tmp_path / "perf" / "load.js").write_text("export const options = { thresholds: { http_req_duration: ['p(95)<200'] } };\nexport default function () { http.get(`${__ENV.BASE_URL}/items`); }\n")
    assert [f for f in scan(tmp_path) if f["material"]] == []


def test_delivery_checks_find_owners_departments_evidence_cycles_and_unverified_done(tmp_path):
    from mix_agents.departments.delivery.checks import scan
    d = tmp_path / "docs" / "delivery"; d.mkdir(parents=True)
    (d / "plan-x.md").write_text(
        "# Plan\n\n## Tasks\n\n| id | title | owner | department | depends on | size | evidence | state |\n|---|---|---|---|---|---|---|---|\n"
        "| T1 | a | codex_builder | backend | T2 | S | checks:backend | done |\n"
        "| T2 | b | TBD | nowhere | T1 | S |  | ready |\n"
        "| T3 | c | ann | qa | T9 | M | checks:qa | flying |\n"
        "| T4 | d | ann | docs | - | S | checks:docs | in_progress |\n| T5 | e | ann | docs | - | S | checks:docs | in_progress |\n| T6 | f | ann | docs | - | S | checks:docs | in_progress |\n")
    (d / "status-1.md").write_text("# Status\nTODO fill in\n")
    found = scan(tmp_path)
    rules = sorted({f["rule"] for f in found})
    assert rules == ["DEL-CYCLE", "DEL-DEP-UNKNOWN", "DEL-DEPT-UNKNOWN", "DEL-DONE-UNVERIFIED", "DEL-EVIDENCE-KIND", "DEL-OWNER", "DEL-PLACEHOLDER", "DEL-STATE", "DEL-WIP"]
    assert not [f for f in found if f["rule"] == "DEL-WIP"][0]["material"]
    (d / "status-1.md").unlink()
    (d / "plan-x.md").write_text(
        "# Plan\n\n## Tasks\n\n| id | title | owner | department | depends on | size | evidence | state |\n|---|---|---|---|---|---|---|---|\n"
        "| T1 | a | codex_builder | backend | - | S | checks:backend, run 2026-10-07 tests 12/12 passed | done |\n"
        "| T2 | b | ann | qa | T1 | S | checks:qa | ready |\n")
    assert scan(tmp_path) == []


def test_aiops_checks_validate_datasets_runs_secrets_and_budget(tmp_path):
    from mix_agents.departments.aiops.checks import scan
    (tmp_path / "evals" / "runs").mkdir(parents=True)
    (tmp_path / "evals" / "ds.yaml").write_text("version: 1\nitems:\n- id: a\n  input: x\n  expected: y\n- id: a\n  input: z\n")
    (tmp_path / "evals" / "runs" / "r1.json").write_text('{"model": "m", "date": "2026-10-07"}')
    (tmp_path / "svc.py").write_text("KEY = 'sk-or-v1-0123456789abcdef0123456789abcdef'\nr = client.chat.completions.create(model='m')\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["AIOPS-DUPLICATE-IDS", "AIOPS-ITEM-NO-ASSERTION", "AIOPS-NO-BUDGET", "AIOPS-RUN-FIELDS", "AIOPS-SECRET"]


def test_analytics_checks_block_decisions_on_srm_and_uncatalogued_events(tmp_path):
    from mix_agents.departments.analytics.checks import scan, srm_check
    assert srm_check((10400, 9600))["verdict"] == "SRM" and srm_check((10050, 9950))["verdict"] == "ok"
    d = tmp_path / "docs" / "analytics"; d.mkdir(parents=True)
    (d / "readout-x.md").write_text("# Read-out\n\nExposures: 10400 vs 9600 (configured 50/50 split). SRM p = 1.5e-8.\n\nDecision: SHIP\n")
    (d / "charter-x.md").write_text("# Charter\n\n## Hypothesis\n## Primary metric\n")
    (d / "event-catalog.md").write_text("| `checkout:button_click` | ... |\n")
    (tmp_path / "app.py").write_text("track('checkout:button_click')\ntrack('CheckoutPurchased')\n")
    rules = sorted({f["rule"] for f in scan(tmp_path)})
    assert rules == ["AN-CHARTER-SECTIONS", "AN-EVENT-NAME", "AN-EVENT-UNCATALOGUED", "AN-SRM-DECISION"]
    (d / "readout-x.md").write_text("# Read-out\n\nExposures: 10400 vs 9600 (configured 50/50 split). SRM p = 1.5e-8.\n\nDecision: INCONCLUSIVE\n")
    assert "AN-SRM-DECISION" not in {f["rule"] for f in scan(tmp_path)}
