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
