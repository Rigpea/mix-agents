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


def test_compliance_checks_catch_a11y_privacy_licensing_and_documents(tmp_path):
    from mix_agents.departments.compliance.checks import scan
    (tmp_path / "site").mkdir(); (tmp_path / "app").mkdir(); (tmp_path / "vendor" / "lib").mkdir(parents=True)
    (tmp_path / "site" / "signup.html").write_text(
        '<html><head><meta name="viewport" content="width=device-width, user-scalable=no"><style>a{outline:none}</style></head>\n'
        '<body><img src="logo.png"><form><input type="text" name="email"><label for="pw">Password</label><input id="pw" type="password">\n'
        '<label>Phone <input type="tel"></label><input type="submit" value="Go"><div onclick="go()">Submit</div><a href="/x"></a>\n'
        '<button><svg></svg></button><span tabindex="3">x</span></form><video autoplay src="a.mp4"></video></body></html>\n')
    (tmp_path / "app" / "models.py").write_text("from sqlalchemy import Column, String\nclass User(Base):\n    email = Column(String)\n    password = Column(String)\n")
    (tmp_path / "app" / "main.py").write_text(
        "import logging\nlogger = logging.getLogger(__name__)\n@app.post('/signup')\ndef signup(user):\n    logger.info(f'new signup {user.email}')\n"
        "    logger.info('new signup id=%s', user.id)\n@app.get('/users/{email}')\ndef by_email(email: str): ...\n")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1"\nlicense = "MIT-ish"\n')
    (tmp_path / "vendor" / "lib" / "thing.js").write_text("code\n")
    findings, axe = scan(tmp_path, run_axe=False)
    rules = sorted({f["rule"] for f in findings})
    assert rules == ["A11Y-AUTOPLAY", "A11Y-CLICK-DIV", "A11Y-EMPTY-BUTTON", "A11Y-EMPTY-LINK", "A11Y-HTML-LANG", "A11Y-IMG-ALT", "A11Y-INPUT-LABEL",
                     "A11Y-NO-ZOOM", "A11Y-OUTLINE-NONE", "A11Y-TABINDEX", "A11Y-TITLE", "COMP-NO-APPLICABILITY", "LIC-NO-LICENSE-FILE",
                     "LIC-UNKNOWN-SPDX", "LIC-VENDORED-NO-LICENSE", "PRIV-LOG-PII", "PRIV-PII-IN-URL", "PRIV-PII-NO-INVENTORY", "PRIV-PLAINTEXT-SECRET-FIELD"]
    labels = [f for f in findings if f["rule"] == "A11Y-INPUT-LABEL"]
    assert len(labels) == 1 and "without id" in labels[0]["message"]          # the for= and wrapping-label inputs pass
    assert len([f for f in findings if f["rule"] == "PRIV-LOG-PII"]) == 1       # the id-only log line passes
    assert axe == {"skipped": "not requested"}
    # Fixing everything clears the scan.
    (tmp_path / "site" / "signup.html").write_text('<html lang="en"><head><title>Sign up</title></head><body><h1>Sign up</h1><img src="l.png" alt="">'
                                                   '<form><label for="e">Email</label><input id="e" type="email" autocomplete="email"><button type="submit">Go</button></form></body></html>\n')
    (tmp_path / "app" / "models.py").write_text("class User(Base):\n    email = Column(String)\n    password_hash = Column(String)\n")
    (tmp_path / "app" / "main.py").write_text("@app.get('/users/{user_id}')\ndef by_id(user_id: int):\n    logger.info('lookup %s', user_id)\n")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1"\nlicense = "MIT OR Apache-2.0"\n')
    (tmp_path / "LICENSE").write_text("MIT\n"); (tmp_path / "vendor" / "lib" / "LICENSE").write_text("MIT\n")
    (tmp_path / "docs" / "compliance").mkdir(parents=True)
    (tmp_path / "docs" / "compliance" / "data-inventory.md").write_text("# Data inventory\n| element | purpose | retention |\n|---|---|---|\n| email | login | account life |\n")
    (tmp_path / "docs" / "compliance" / "applicability.md").write_text("# Applicability\n" + "".join(f"## {h}\nnone yet decided\n" for h in
        ["Scope", "Personal data", "Jurisdictions", "Special categories", "Accessibility", "Licensing", "Decisions", "Open questions"]))
    assert scan(tmp_path, run_axe=False)[0] == []


def test_compliance_axe_runs_in_headless_chrome_when_available(tmp_path):
    from mix_agents.departments.compliance.checks import _axe_js, _chrome, axe_scan
    if not (_chrome() and _axe_js()):
        pytest.skip("no Chrome or axe.min.js on this machine")
    page = tmp_path / "p.html"
    page.write_text('<html lang="en"><head><title>t</title></head><body><img src="x.png"><video autoplay src="a.mp4"></video></body></html>')
    res = axe_scan(tmp_path, [page])
    assert res["scanned"] == 1 and res["pages"][0].get("error") is None, res
    assert "image-alt" in {v["id"] for v in res["pages"][0]["violations"]}


def test_compliance_axe_pages_skip_templates_and_prefer_rendered_copies(tmp_path):
    from mix_agents.departments.compliance.checks import pages_for_axe
    (tmp_path / "app" / "templates").mkdir(parents=True)
    (tmp_path / "app" / "templates" / "overview.html").write_text("{% extends 'base.html' %}{% block body %}<p>x</p>{% endblock %}")
    (tmp_path / "static.html").write_text("<!doctype html><html lang='en'><head><title>s</title></head><body><main>ok</main></body></html>")
    assert [p.name for p in pages_for_axe(tmp_path)] == ["static.html"]
    (tmp_path / "design" / "ui-checks").mkdir(parents=True)
    (tmp_path / "design" / "ui-checks" / "products.html").write_text("<!doctype html><html lang='en'><head><title>p</title></head><body><main>p</main></body></html>")
    assert [p.name for p in pages_for_axe(tmp_path)] == ["products.html"]


def test_compliance_render_manifest_runs_the_project_entry_point(tmp_path):
    from mix_agents.departments.compliance.checks import render_manifest_pages
    (tmp_path / "compliance").mkdir(); (tmp_path / "renderer.py").write_text(
        "from pathlib import Path\ndef render_pages(out):\n    p = Path(out) / 'home.html'; p.write_text('<!doctype html><html lang=\"en\"><head><title>h</title></head><body><main>x</main></body></html>'); return [p]\n")
    (tmp_path / "compliance" / "pages.toml").write_text('[render]\nentry_point = "renderer:render_pages"\n[[pages]]\nname = "home"\n')
    out = render_manifest_pages(tmp_path, tmp_path / ".mix-rendered-pages")
    assert [p.name for p in out] == ["home.html"]
    assert render_manifest_pages(tmp_path / "nowhere", tmp_path / "o2") == []


def _breakdown(chunks: str, contracts: str = "", milestones: str = "") -> str:
    head = "# Project plan: x\n\n## Goal\nOne outcome.\n\n## Shape\nMonolith.\n\n## Chunks\n\n| id | chunk | layer | depends on | contracts | size | acceptance |\n|---|---|---|---|---|---|---|\n"
    body = head + chunks
    if contracts:
        body += "\n## Contracts\n\n| id | kind | provider | consumers | shape |\n|---|---|---|---|---|\n" + contracts
    if milestones:
        body += "\n## Milestones\n\n| id | milestone | chunks | proves |\n|---|---|---|---|\n" + milestones
    return body + "\n## Open questions\n- none\n"


def test_architecture_plan_checks_find_layers_sizes_acceptance_cycles_contracts_and_graph(tmp_path):
    from mix_agents.departments.architecture.checks import scan
    d = tmp_path / "docs" / "architecture"; d.mkdir(parents=True)
    (d / "plan-x.md").write_text(_breakdown(
        "| F1 | page | frontend | B1 | K1 | M | the page lists items after a reload |\n"
        "| B1 | endpoint | backend | F1 | K1 | XL | works |\n"
        "| D1 | table | database | B9 | K7 | S | TBD |\n"
        "| Q1 | tests | qa | - | - | S | contract tests pass for every status |\n",
        "| K1 | endpoint | B1 | F1, Q1 | GET /items returns 200 [{id, name}] |\n"
        "| K2 | magic | Z9 | F1 | x |\n",
        "| M1 | first | F1, Z1 | the page renders |\n"))
    found = scan(tmp_path)
    rules = sorted({f["rule"] for f in found})
    assert rules == ["ARCH-PLAN-ACCEPTANCE", "ARCH-PLAN-CONTRACT-DEP", "ARCH-PLAN-CONTRACT-KIND", "ARCH-PLAN-CONTRACT-SHAPE",
                     "ARCH-PLAN-CONTRACT-UNKNOWN", "ARCH-PLAN-CYCLE", "ARCH-PLAN-DEP-UNKNOWN", "ARCH-PLAN-GRAPH-MISSING", "ARCH-PLAN-LAYER",
                     "ARCH-PLAN-MILESTONE-UNKNOWN", "ARCH-PLAN-NO-SLICE", "ARCH-PLAN-ORPHAN", "ARCH-PLAN-PLACEHOLDER", "ARCH-PLAN-SIZE"]
    assert all(not f["material"] for f in found if f["rule"] in ("ARCH-PLAN-NO-SLICE", "ARCH-PLAN-ORPHAN"))
    assert [f for f in found if f["rule"] == "ARCH-PLAN-CONTRACT-DEP"][0]["message"].startswith("contract K1: consumer Q1")


def test_architecture_plan_render_writes_a_self_contained_graph_and_detects_staleness(tmp_path):
    from mix_agents.departments.architecture.checks import parse_plan, render, scan
    d = tmp_path / "docs" / "architecture"; d.mkdir(parents=True)
    plan = d / "plan-x.md"
    plan.write_text(_breakdown(
        "| D1 | table | data | - | K2 | S | alembic upgrade head creates the table |\n"
        "| B1 | endpoint | backend | D1 | K1, K2 | M | the contract test gets 201 with the body of K1 |\n"
        "| F1 | page | frontend | B1 | K1 | M | the page shows the saved badge without a reload |\n"
        "| Q1 | e2e | qa | F1 | - | L | the end-to-end test passes against a seeded database |\n",
        "| K1 | endpoint | B1 | F1 | POST /saved returns 201 {id, name} |\n"
        "| K2 | schema | D1 | B1 | saved(id uuid pk, name text) |\n",
        "| M1 | slice | D1, B1, F1 | a user saves and sees it persisted |\n| M2 | verified | Q1 | the e2e test passes |\n"))
    assert sorted({f["rule"] for f in scan(tmp_path)}) == ["ARCH-PLAN-GRAPH-MISSING"]
    (written,) = render(tmp_path)
    assert written == d / "plan-x.graph.html"
    html = written.read_text()
    assert "<script src=" not in html and "<link" not in html and "https://" not in html      # opens offline: nothing fetched
    assert '"critical_path": ["D1", "B1", "F1", "Q1"]' in html.replace('","', '", "').replace('":[', '": [') or '"critical_path":["D1","B1","F1","Q1"]' in html
    assert '"owner"' in html and "level" in html
    assert scan(tmp_path) == []
    model, _ = parse_plan(plan, tmp_path)
    assert [c["id"] for c in model["chunks"]] == ["D1", "B1", "F1", "Q1"] and model["chunks"][1]["milestones"] == ["M1"]
    plan.write_text(plan.read_text().replace("| M | the page shows", "| L | the page shows"))
    assert [f["rule"] for f in scan(tmp_path)] == ["ARCH-PLAN-GRAPH-STALE"]
    render(tmp_path)
    assert scan(tmp_path) == []


def test_architecture_plan_checks_are_silent_without_a_plan(tmp_path):
    from mix_agents.departments.architecture.checks import main, scan
    (tmp_path / "docs" / "adr").mkdir(parents=True)
    assert scan(tmp_path) == [] and main(["checks", str(tmp_path)]) == 0


def test_architecture_plan_checks_follow_the_studio_board_statuses(tmp_path):
    from mix_agents.departments.architecture.checks import parse_plan, scan
    d = tmp_path / "docs" / "architecture"; d.mkdir(parents=True)
    plan = d / "plan-x.md"
    head = ("# Project plan: x\n\n## Goal\nOne outcome.\n\n## Shape\nMonolith.\n\n## Chunks\n\n"
            "| id | chunk | layer | depends on | contracts | size | acceptance | owner | status |\n|---|---|---|---|---|---|---|---|---|\n")
    plan.write_text(head +
        "| D1 | table | data | - | - | S | alembic upgrade head creates the table | ann | Done |\n"
        "| B1 | endpoint | backend | D1 | - | M | the contract test gets 201 | ann | in progress |\n"
        "| B2 | job | backend | B1 | - | M | the job sends one email per run | ann | wip |\n"
        "| F1 | page | frontend | B2 | - | M | the page shows the saved badge | bo | done |\n"
        "| F2 | settings | frontend | F1 | - | S | the settings page lists searches | bo | ready, blocked |\n"
        "| Q1 | e2e | qa | F2 | - | L | the end-to-end test passes | bo | flying |\n"
        "\n## Contracts\n\n| id | kind | provider | consumers | shape |\n|---|---|---|---|---|\n| K1 | endpoint | B1 | F1 | GET /x returns 200 [{id}] |\n"
        "\n## Milestones\n\n| id | milestone | chunks | proves |\n|---|---|---|---|\n| M1 | all | D1, B1, B2, F1, F2, Q1 | everything |\n\n## Open questions\n- none\n")
    found = scan(tmp_path)
    rules = sorted({f["rule"] for f in found})
    assert rules == ["ARCH-PLAN-DONE-BEFORE-DEPS", "ARCH-PLAN-GRAPH-MISSING", "ARCH-PLAN-STATUS", "ARCH-PLAN-WIP"]
    assert [f["message"] for f in found if f["rule"] == "ARCH-PLAN-DONE-BEFORE-DEPS"] == ["chunk F1 is done but depends on B2, not done"]
    assert all(not f["material"] for f in found if f["rule"] in ("ARCH-PLAN-DONE-BEFORE-DEPS", "ARCH-PLAN-WIP"))
    model, _ = parse_plan(plan, tmp_path)
    assert [(c["status"], c["blocked"]) for c in model["chunks"]] == [("done", False), ("in_progress", False), ("in_progress", False), ("done", False), ("ready", True), ("inbox", False)]
    assert model["statuses"] == ["inbox", "validate", "ready", "in_progress", "review", "done", "parked"]


def test_architecture_plan_set_writes_status_and_owner_into_the_table_and_rerenders(tmp_path):
    from mix_agents.departments.architecture.checks import main, parse_plan, rewrite_chunk_cells, scan, set_status
    d = tmp_path / "docs" / "architecture"; d.mkdir(parents=True)
    plan = d / "plan-x.md"
    src = _breakdown(
        "| D1 | table | data | - | - | S | alembic upgrade head creates the table |\n"
        "| B1 | endpoint | backend | D1 | - | M | the contract test gets 201 |\n", "", "| M1 | all | D1, B1 | everything |\n")
    plan.write_text(src)
    # columns are added on first use, the rest of the file is untouched
    model = set_status(tmp_path, "x", "B1", "in progress", owner="ann")
    text = plan.read_text()
    assert "| id | chunk | layer | depends on | contracts | size | acceptance | owner | status |" in text
    assert "| B1 | endpoint | backend | D1 | - | M | the contract test gets 201 | ann | in progress |" in text
    assert "| D1 | table | data | - | - | S | alembic upgrade head creates the table | - | inbox |" in text or "| D1 | table | data | - | - | S | alembic upgrade head creates the table |  | inbox |" in text
    assert text.endswith("## Open questions\n- none\n") and "## Milestones" in text
    assert [(c["id"], c["status"], c["owner"]) for c in model["chunks"]] == [("D1", "inbox", ""), ("B1", "in_progress", "ann")]
    assert (d / "plan-x.graph.html").exists() and scan(tmp_path) == []
    # a second update changes only the cell; blocked is a flag on the status cell; aliases are normalised
    set_status(tmp_path, "plan-x", "B1", "wip", blocked=True)
    assert "| ann | in progress, blocked |" in plan.read_text()
    set_status(tmp_path, "plan-x", "D1", "Done")
    assert parse_plan(plan, tmp_path)[0]["chunks"][0]["status"] == "done"
    assert main(["checks", "set", str(tmp_path), "plan-x", "B1", "review", "--unblocked", "--owner=bo"]) == 0
    assert "| bo | review |" in plan.read_text() and scan(tmp_path) == []
    with pytest.raises(KeyError):
        set_status(tmp_path, "plan-x", "Z9", "done")
    with pytest.raises(ValueError):
        rewrite_chunk_cells(plan.read_text(), "B1", status="flying")
    assert main(["checks", "set", str(tmp_path), "plan-x", "B1", "flying"]) == 1


def test_architecture_plan_serve_accepts_status_updates_from_the_graph(tmp_path):
    import http.client
    import json
    import threading
    from mix_agents.departments.architecture.checks import serve
    d = tmp_path / "docs" / "architecture"; d.mkdir(parents=True)
    (d / "plan-x.md").write_text(_breakdown(
        "| D1 | table | data | - | - | S | alembic upgrade head creates the table |\n"
        "| B1 | endpoint | backend | D1 | - | M | the contract test gets 201 |\n"))
    holder: dict = {}
    ready = threading.Event()
    t = threading.Thread(target=serve, args=(tmp_path, 0), kwargs={"started": lambda s: (holder.update(server=s), ready.set())}, daemon=True)
    t.start(); assert ready.wait(5)
    port = holder["server"].server_address[1]
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/plans"); r = conn.getresponse(); assert r.status == 200 and json.loads(r.read())[0]["slug"] == "plan-x"
        conn.request("GET", "/plan-x.graph.html"); r = conn.getresponse(); body = r.read().decode()
        assert r.status == 200 and "plan-hash" in body and (d / "plan-x.graph.html").exists()
        conn.request("POST", "/api/plans/plan-x/chunks/B1", body=json.dumps({"status": "in progress", "owner": "ann", "blocked": False}), headers={"Content-Type": "application/json"})
        r = conn.getresponse(); model = json.loads(r.read())
        assert r.status == 200 and [c["status"] for c in model["chunks"]] == ["inbox", "in_progress"] and model["chunks"][1]["owner"] == "ann"
        assert "| ann | in progress |" in (d / "plan-x.md").read_text()
        conn.request("POST", "/api/plans/plan-x/chunks/Z9", body=json.dumps({"status": "done"}), headers={"Content-Type": "application/json"})
        r = conn.getresponse(); assert r.status == 400 and "Z9" in json.loads(r.read())["error"]
        conn.request("GET", "/api/plans/../etc"); r = conn.getresponse(); assert r.status == 404; r.read()
    finally:
        holder["server"].shutdown()
