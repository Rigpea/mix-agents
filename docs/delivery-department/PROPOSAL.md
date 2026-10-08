# Project & Delivery Management department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five resources from the owner's catalog (`remaining_deparment.md`, D15). Licences were read from the pages or repositories on
2026-10-07. Two sources are vendored at pinned commits and one as a dated URL fetch (`mix_agents/departments/delivery/VENDORED.yaml`,
`rubrics/vendor/{github-docs-projects,dora,scrum-guide}/` with LICENSE + SOURCE.txt); two are pointers to the product
department's copies. Our distillations live in `rubrics/checklists/` and cite their sources.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| GitHub Projects docs (`planning-and-tracking-with-projects`: about, best practices, quickstart, creating, adding/editing/archiving items, fields incl. iteration, issue type, parent/sub-issue progress, built-in automations, Actions automation) | Official docs for GitHub's project boards: items are issues/PRs/drafts, metadata lives in fields (single select, iteration, date, number, text), views (table/board/roadmap), two default workflows (closed issue or merged PR -> Done), column limits, status updates (On track / At risk with a written update) | CC BY 4.0 (github/docs `LICENSE`; code MIT), commit `7b807926` | Vendored (16 pages). The field set every task carries (owner, state, iteration, size, parent), "break large issues into smaller issues", explicit blocked-by relations, column limits as WIP limits, status updates with written evidence, archive rather than delete; in `plan.md`, `tracking.md` |
| Shape Up (Basecamp) | Free web book on shaping work before betting: appetite before solution, rabbit holes, no-gos, fixed time / variable scope, scope hammering, circuit breaker | Copyright 37signals, no reuse licence | Pointer to the product department's notes. Appetite as a required plan section, cut-first list, no scope creep through handoffs; in `plan.md`, `handoffs.md` |
| The Scrum Guide 2020 (Ken Schwaber and Jeff Sutherland, scrumguides.org) | The definition of Scrum: empiricism (transparency, inspection, adaptation), accountabilities (Developers, Product Owner, Scrum Master), events timeboxed to a month or less, artefacts with commitments (Product Backlog -> Product Goal, Sprint Backlog -> Sprint Goal, Increment -> Definition of Done) | CC BY-SA 4.0 (stated on the page); share-alike applies to adaptations, so the checklists restate rather than quote at length | Text vendored from the URL (HTML stripped, 25 KB). One goal per plan, the Definition of Done as the condition for an Increment to exist, capacity stated at planning, short fixed iterations, no changes that endanger the goal mid-iteration; the ceremonies are not adopted (catalog: "not mandatory ceremony") |
| DORA (dora.dev: DORA metrics guide, metrics history, research index, capability catalog index, value stream mapping guide) | Google's DevOps research programme site: the five software delivery metrics (change lead time, deployment frequency, failed deployment recovery time, change fail rate, deployment rework rate), their 2014-2024 history, the pitfalls (metrics as goals, disparate comparisons, competing), value stream mapping and flow | Repository Apache-2.0 (`dora-team/dora.dev`, commit `b14ae080`); site footer: content CC BY 4.0, Google LLC | Vendored (6 pages). Metric definitions quoted verbatim with attribution; learning signals not targets; throughput and stability reported together; flow measures (blocked time, review wait, handoffs) as leading indicators; in `metrics.md`, `release_readiness.md`, `handoffs.md` |
| GitHub Issues docs (`about-issues`, planning and tracking, templates and forms) | Official docs on issues as linkable work items with templates, sub-issues, linked PRs | CC BY 4.0 | Pointer to the product department's vendored copy. Tasks map to issues, handoffs can be issue comments, done is linked to the PR; in `tracking.md`, `handoffs.md` |

Facts that shape the department: GitHub's built-in automation calls an item Done when its issue closes or its PR merges, which
is weaker than our rule (done means verified by the harness and a recorded verdict); the Scrum Guide ties "done" to a shared
Definition of Done and says an Increment cannot exist without one, which is exactly the harness evidence model we already run;
DORA's five metrics are defined on the vendored pages but the elite/high/medium/low thresholds are not (they live only in the
yearly PDF reports), so the checklists forbid quoting thresholds without a report year; DORA lists metrics-as-targets,
comparisons between unlike systems and competition as the known failure modes, which matches the catalog's "learning signals,
not developer punishment"; Shape Up contributes the appetite-first ordering and the rule that scope is hammered, never crept.

What our fleet has today for delivery: the Manager loop already holds a task graph per objective (tasks with dependencies,
required role, acceptance criteria, state, retries, escalation), the harness produces per-task evidence (tests executed/
passed/failed, audit verdicts, checks), the board records every plan and sign-off decision in `state/local/board_decisions.jsonl`,
and git_ops keeps a workspace registry and audit. What is missing is the human-readable delivery layer on top of that
machinery: a plan document with a goal, an appetite, a Definition of Ready/Done and owners per task; handoff records between
departments and to the owner; blockers made visible; a release-readiness report that lists evidence and a rollback; and
delivery metrics derived from the evidence store instead of claimed. The department produces those artefacts under
`docs/delivery/` and audits them with a mechanical checker (owners, evidence kinds, dependency cycles, done-without-evidence)
plus the checklist auditor.

## 1. Same shape as the other departments

The delivery department is a YAML pack (`mix_agents/departments/delivery/department.yaml`). The lead is `technical_manager`,
oversight is `technical_ceo`, and the board plans and judges as for every other department. It is a direct-build department: the
objective becomes one task of class `delivery_plan` for `codex_builder` (GPT via Codex, in the task worktree); the planner may add
`senior_engineer`; no review tasks. The auditor role `delivery.auditor` runs on the shared `dept.auditor` capability with
`checklists/audit.md` appended. Minimum task cap is $0.30, at least 12 rounds, and the audit covers Markdown, YAML and JSON.

The plan rules say the objective is to turn an approved goal into an owned, dependency-aware task graph with evidence-linked
states, and to report status only from evidence. The builder writes under `docs/delivery/`: plans with one goal, an appetite before
the task list, a Definition of Ready, a Definition of Done that means verified, a Tasks table where every row has an owner, a
registered department, an evidence kind and a state, an acyclic dependency list, milestones with dates, visible blockers and open
questions; handoff records; release-readiness reports; status reports. The fleet never releases or deploys: readiness is a
recommendation and the owner decides. DORA metrics are learning signals, never targets or comparisons between people. The worker
preface repeats the row rules, says every "done" cites its evidence and every blocker has a name and an owner, and names the checks
command to run before finishing.

## 2. What proves a delivery task done (evidence the harness collects)

The evidence kind is `artifact:delivery`. The artefact rules run first, then the department's one tool (artefact departments may
list tools; the shared collector runs them exactly as in a checks department), then the auditor.

| Check | Rule in `department.yaml` |
|---|---|
| Required files | at least one `docs/delivery/plan-*.md` |
| Plan headings | Goal, Appetite, Definition of Ready, Definition of Done, Tasks, Dependencies, Milestones, Open questions |
| Release headings | Scope, Evidence, Risks, Rollback, Go / No-go |
| Handoff headings | Verified, Next action, Known gaps |
| Minimum length | 200 words per required file |

| Tool | Command |
|---|---|
| delivery-checks | `python -m mix_agents.departments.delivery.checks .` |

The checks module parses the Tasks table of every plan under `docs/delivery/`.

| Rule | Fires when | Severity |
|---|---|---|
| DEL-NO-TASK-TABLE | a plan has no Tasks table | material |
| DEL-NO-DEPARTMENT-COLUMN | the table has no department column | material |
| DEL-OWNER | a row has no owner | material |
| DEL-DEPT-UNKNOWN | a row names a department that is not in the fleet registry | material |
| DEL-EVIDENCE-KIND | a row has no evidence kind | material |
| DEL-STATE | a row's state is not ready, in_progress, blocked, in_review, done, dropped or later | material |
| DEL-DONE-UNVERIFIED | a row marked done cites no evidence | material |
| DEL-DEP-UNKNOWN | a dependency names a task id that does not exist | material |
| DEL-CYCLE | the dependency graph has a cycle | material |
| DEL-PLACEHOLDER | TODO, TBD, FIXME, "someone" or "???" in a plan | material |
| DEL-WIP | one owner has more than 2 tasks in progress | minor |

Material findings from the artefact rules or the tool fail the task regardless of the auditor's verdict. The auditor's own material
set adds a missing goal or appetite, hidden blockers, a release recommended without rollback or while a material finding from any
department is open, metrics used as targets, and status claims not derived from evidence. Reports land in
`state/local/delivery_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

- Plans: `checklists/plan.md` (GitHub Projects docs, CC BY 4.0; the Scrum Guide 2020, CC BY-SA 4.0; Shape Up via the product
  department's notes; DORA, CC BY 4.0).
- Tracking: `checklists/tracking.md` (GitHub Projects fields and automations; Scrum Guide; DORA).
- Handoffs: `checklists/handoffs.md` (GitHub Projects, Scrum Guide, DORA value stream guidance).
- Release readiness: `checklists/release_readiness.md` (DORA, Scrum Guide, GitHub Projects, and the fleet's git and devops rules).
- Metrics: `checklists/metrics.md` (DORA and the Scrum Guide). DORA's elite/high/medium/low thresholds are not on any vendored
  page, only in the yearly reports, so the checklist forbids quoting them without a report year.
- Audit: `checklists/audit.md`, rule ids DEL-*.

Vendored under `rubrics/vendor/`: `github-docs-projects` (16 pages, CC BY 4.0, paths kept), `dora` (6 pages from dora.dev;
repository Apache-2.0, site content CC BY 4.0 per its footer), and `scrum-guide/scrum-guide-2020.txt` (the page text with HTML
removed, otherwise unmodified, CC BY-SA 4.0 with attribution to Schwaber and Sutherland; the checklists restate rather than copy at
length because of share-alike). Pointers instead of copies: Shape Up (the product department's notes) and GitHub Issues (the product
department's vendored copy).

## 4. Measurement

One benchmark task, `config/bench_tasks/delivery_plan_csv_export.yaml` (category `delivery`, task class `delivery_plan`, scoring
`artifact`, 12 rounds, 35 direct turns). It asks for the plan, one backend-to-QA handoff and a release-readiness report for a CSV
export feature with a two-week appetite, at least eight tasks across four departments, one blocked task with a named blocker, one
done task citing evidence, and a clean checks run. The artefact score requires `docs/delivery/plan-csv-export.md`,
`docs/delivery/handoffs/csv-export-1.md` and `docs/delivery/release-csv-export.md`.

Run it with `uv run python scripts/fleet.py bench --suite depts5 --categories delivery --arms fleet`. Live run pending tonight;
results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

2026-10-07: built and committed (pack, six checklists, checks module, vendored sources with licences and pins, benchmark task,
checks tests in `tests/test_yaml_departments.py`; the shared artefact collector learned to run a department's tools for this
department). Deliberately not done: no status report generated from the evidence store by the harness (status numbers are still
written by the builder from evidence it reads), no GitHub Projects integration, no DORA figures computed from git history. No
notes-only sources; the Scrum Guide has no repository and was fetched as dated page text.
