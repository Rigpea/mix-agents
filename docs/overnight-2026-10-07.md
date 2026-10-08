# Overnight build log, 2026-10-07 -> 2026-10-08 (owner away; report in the morning)

Owner's instructions: build the remaining departments from `remaining_deparment.md` (the 18-department knowledge catalog;
D01 design, D02 backend, D03 git already exist), keep building and testing through the night, have them ready by the
morning; then start on a product for *The Lean Product Playbook*. Budget: the API hard cap may be raised to $30 if needed
(raised at 20:40; gateway key caps raised to coding $15, debug $8, visual $8, eval $6). Codex may use up to 80% of its
weekly window (8% used at 20:30).

Rules I hold to: the catalog is knowledge, not an operating model; the existing system owns how departments are run
(packs, board, harness evidence, direct build, git_ops). Each department gets: a pack (roles, prompts, plan rules),
distilled checklists from its references, vendored sources where the licence allows (notes otherwise), harness evidence
that a machine can check, routing from the chat, at least one benchmark task, unit tests, a proposal doc with the
resource table and licences, and a live run of one task through the pipeline. Nothing is marked done without the suite
green and a commit.

## Order (the blueprint's waves, adapted)

| Wave | Departments | Evidence kind |
|---|---|---|
| 1 safety net | D04 QA & Testing, D05 Security | checks (pytest + coverage/mutation-lite; semgrep/bandit/pip-audit/gitleaks) |
| 2 decisions | D08 Product Management, D09 System Architecture | artifact (PRD-lite / ADRs + C4 text views, validated structure) |
| 3 production | D07 Database, D12 API & Integration, D06 DevOps | checks (alembic/sqlfluff; openapi+spectral+schemathesis; hadolint/actionlint/docker build --check) |
| 4 maintainability | D13 Docs & DX, D10 Observability & SRE, D11 Performance | checks/artifact (markdown + link + runnable-command checks; OTel instrumentation + SLO doc; pytest-benchmark / k6-less budgets) |
| 5 organisation | D15 Project & Delivery, D14 Research & Knowledge, D17 AI / Agent Ops | artifact (task graph + DoR/DoD; source catalog with provenance; eval rubric + trace schema) |
| 6 governance | D16 Analytics & Experimentation, D18 Compliance, Privacy & Accessibility | checks/artifact (event taxonomy + SRM check; axe-core via headless Chrome, licence inventory, applicability checklist) |

Shared machinery built first (so each department is configuration plus knowledge, not new code paths): a YAML-defined
department pack loader, a generic "checks" evidence collector (pytest + configured tools, each optional and recorded when
absent, mechanical findings authoritative, cheap auditor with the department's checklist), a generic "artifact" evidence
collector (required files, required headings, lint-lite, auditor), chat routing from the registry, an `artifact` benchmark
scoring, per-department auditor capabilities.

## Progress log (appended as the night goes)

- 20:40 plan written; git_ops header-length defect fixed from the ledger run; caps raised.
- 20:47 backend3 suite finished: 4/4 backend direct-build tasks PASS (api_key_auth 1079 s, cursor_pagination 394 s, health_adr 681 s, idempotent_post 1510 s; API cost $0.01–0.06 each, Codex subscription ~$0.12–0.41 each at list price).
- 20:51 first live run of the YAML departments crashed at the integration evidence call (department name missing); fixed, regression test added, depts1 (qa, security, product, architecture) relaunched.
- 21:00 wave 4 committed (docs, sre, performance): packs, checks modules, bench tasks; registry now lists only directories with a pack (research forks drop knowledge in before the pack exists).
- 21:12 wave 5 committed (research, aiops, analytics, delivery) with checks (aiops dataset/run/secret/budget rules; analytics srm_check; delivery task-table rules) and bench tasks; full suite green. depts3 (database, api, devops) launched in parallel with depts1, depts4 chained after it. Compliance fork still researching.
- 21:35 wave 6 committed (compliance: nineteen static rules + axe-core injected into headless Chrome because the axe CLI's ChromeDriver wants Chrome 155 and the Mac has 154; pip-licenses advisory). All eighteen departments now have a pack, checklists, vendored sources, a benchmark task and a proposal with sections 0-5. Guide sections 8c/8d + PDF, USAGE 2g, architecture entry committed. Live suites queued: depts1 (running) -> depts5 -> depts6; depts3 (running) -> depts4.
- Owner decisions surfaced by the compliance scanner on the fleet repository itself: no LICENSE file, no declared licence in pyproject.toml, no docs/compliance/applicability.md. Left alone (choosing a licence is the owner's call).
