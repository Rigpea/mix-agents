# System Architecture department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five references from the owner's catalog (D09), read 2026-10-07. One is vendored at a pinned commit under
`mix_agents/departments/architecture/rubrics/vendor/arc42/` with its licence; the rest are recorded as notes in our own
words because their licences do not allow copying or because the site is not in a repository the vendoring script can
pin. Our distillations live in `rubrics/checklists/` (c4, adr, nfr, tradeoffs, review, audit) and cite their sources.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| C4 model (c4model.com: abstractions, diagrams, notation, review checklist) | Four abstractions (person, software system, container, component, plus code) and four core diagrams (context, container, component, code) with supplementary landscape, dynamic and deployment views; notation rules (type, description and technology on every element, labelled unidirectional relationships with protocol between containers, title and legend on every diagram) and a review checklist | Creative Commons Attribution 4.0 (site footer); no source repository found, so notes only | The text form of C4 views the fleet writes (`checklists/c4.md`), the per-element and per-relationship rules the auditor checks, the review checklist |
| arc42 template (arc42/arc42-template, EN AsciiDoc sections 1-12, v9) | A 12-section architecture documentation structure: goals and quality goals, constraints, context and scope, solution strategy, building-block / runtime / deployment views, concepts, decisions, quality requirements, risks, glossary | CC BY-SA 4.0 (LICENSE.txt; Gernot Starke and Peter Hruschka) | Vendored. The NFR table (§1.2 quality goals, §10 quality requirements), the solution-strategy and risk sections in `tradeoffs.md`, the "decisions belong in §9 as ADRs" rule; restated, not quoted at length, because of ShareAlike |
| MADR (adr/madr templates and explanatory ADRs) | Markdown Architectural Decision Records: title, status, context and problem statement, decision drivers, considered options, decision outcome, consequences, confirmation, pros and cons, more information | MIT OR CC0-1.0 (vendored once, by the backend department) | The ADR fields as MUST rules and the "when an ADR is required" list (`checklists/adr.md`); the harness's existing ADR check reads the same shape |
| Martin Fowler, "Monolith First" + "Patterns of Distributed Systems" (catalog by Unmesh Joshi) | The argument for starting with a modular monolith and splitting only on stable boundaries with a concrete force; a catalog of 30 named distributed-systems patterns (write-ahead log, leader and followers, majority quorum, lease, idempotent receiver, versioned value ...) | Copyright Martin Fowler, no licence displayed; notes only (pattern names with one-line gists in our words) | The default shape rule and the "speculative split is material" finding; a vocabulary the planner names when a design truly needs coordination (`checklists/tradeoffs.md`) |
| AWS Well-Architected Framework (six pillars and their design principles) and Google Cloud Architecture Framework (six pillars, two perspectives) | Non-functional risk lenses: operational excellence, security, reliability, performance, cost, sustainability (Google folds privacy and compliance into security) with named design principles per pillar | AWS documentation terms (copyright); Google content CC BY 4.0 on the page but not in a repository; both notes only | One question per pillar in the NFR checklist and the review rubric; nothing mandates a cloud vendor |

Where the sources disagree: arc42 documents decisions inside the architecture document (§9) while MADR keeps one file per
decision; the fleet keeps one MADR file per decision under `docs/adr/` (the harness checks that shape) and lets the arc42
§9 section list them. Google's framework merges privacy and compliance into security; our NFR table keeps privacy and
compliance as its own line so the Compliance department's applicability check has a home.

What our fleet has today for architecture: Fable (the CEO seat) reviews the Manager's plan for medium and large objectives
and guides struggling tasks; the board (Opus + GPT-6.1 Sol as managers, Fable + GPT-6 Astra as chairs) arbitrates plan and
review splits and settles review disputes by experiment; the backend department requires a MADR record for every
architecture-level choice and the harness fails a task that triggers one without `docs/adr/*.md` in MADR shape. What is
missing: C4 views the auditor can check against the code, an NFR table with numbers instead of adjectives, an architecture
review rubric the board can apply to a design, and a trade-off vocabulary planners use when they name the shape of a system.

## 1. Same shape as the other departments

The architecture department is a YAML-defined pack (`mix_agents/departments/architecture/department.yaml`) with evidence kind `artifact`.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the architecture plan rules, `tradeoffs.md` and `review.md`; evaluate against the artefact evidence |
| technical_ceo + codex_chair | Claude Code / Codex | arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, in the task worktree | C4 context and container views, NFR checklist, trade-off analysis under `docs/architecture/`; MADR records under `docs/adr/`; task class `architecture` |
| senior_engineer | as in engineering | only when the plan needs it |
| architecture.auditor | `dept.auditor` | applies `audit.md` to design documents and ADRs |

Plan rules in one paragraph: make a sound structural choice and preserve its rationale; C4 views as text with Mermaid where useful, an NFR checklist with numbers, one MADR record per decision with context, drivers, at least two real options, outcome with good and bad consequences and a confirmation; simplest architecture consistent with the requirements, monolith first, speculative microservices rejected, one-way doors named; no review tasks. Minimum 12 rounds, $0.30 task cap.

The worker preface: every container names its technology, every NFR has a number or "not applicable, because", every ADR compares real options and says what would invalidate it, no placeholders.

## 2. What proves an architecture task done (evidence the harness collects)

| Rule | Setting | Material? |
|---|---|---|
| required_files | `docs/adr/*.md` must exist | yes |
| required_headings | `docs/adr/*.md`: Context, Considered Options, Decision Outcome, Consequences; `docs/architecture/*.md`: Context, Containers | yes, per missing section |
| min_words | 200 per document | yes |
| placeholder | placeholder text | yes, `file:line` |

No tools are configured. The auditor then applies `audit.md` (options not considered, consequences missing, constraints missing, undocumented one-way doors, diagram inconsistent with the ADR or the code, speculative service splits); material mechanical findings override a PASS. Report: `state/local/architecture_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources | Licence handling |
|---|---|---|
| `c4.md` | c4model.com (abstractions, diagrams, notation, review checklist), arc42 §3 and §5 | C4 site CC BY 4.0, notes only (no source repository); arc42 CC BY-SA 4.0 vendored under `rubrics/vendor/arc42`, restated |
| `adr.md` | MADR templates and explanatory ADRs (the backend department's copy), arc42 §9, the backend ADR rule | MADR MIT OR CC0-1.0, pointer |
| `nfr.md` | arc42 §1.2 and §10, AWS Well-Architected pillars, Google Cloud Architecture Framework pillars, System Design Primer trade-offs | AWS and Google: notes only (not open licences); Primer CC BY 4.0 via the backend copy |
| `tradeoffs.md` | Fowler's Monolith First (notes), System Design Primer, Patterns of Distributed Systems (names only), arc42 §4 and §11 | Fowler pages carry no licence: notes only |
| `review.md` | arc42 §1-§4 and §9-§11, MADR, Monolith First, the C4 review checklist, the AWS / Google pillars | as above |
| `audit.md` | the five files above | auditor instruction |

## 4. Measurement

One artefact-scored benchmark task: `config/bench_tasks/arch_adr_notifications.yaml` (category `architecture`, task class `architecture`, scoring `artifact`, 12 rounds / 30 direct turns; required files `docs/architecture/overview.md` and `docs/adr/0001-notification-delivery.md`). A small FastAPI monolith must add notifications delivered within 60 seconds and never lost on restart; the ADR must compare in-process tasks, a transactional outbox with a polling worker and a managed queue, in MADR shape, monolith first. Run:

```
uv run python scripts/fleet.py bench --suite depts1 --categories architecture --arms fleet
```

Live run pending tonight; results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

Built 2026-10-07, committed in the wave 1-2 commit. Deliberately not done: no diagram rendering or check that a C4 view matches the code (the auditor judges consistency from text), AWS, Google, Fowler and Patterns of Distributed Systems are notes only, and MADR is referenced from the backend department's vendored copy rather than copied again.

## 6. Project-planning extension (2026-10-16)

Owner's request: an agent that plans projects out, breaks each project into chunks for the frontend and the backend, and shows them
in an interactive graph; added to this department rather than as a new one ("architect exists already so maybe add to its
definition"). Second instruction: the graph is a vertical hierarchy, what is above is done before what is below, so that the
division of work is visible when two people split it.

### What was researched (read 2026-10-16)

| Resource | What it is | Licence | Taken |
|---|---|---|---|
| britt/claude-code-skills (`project-planning`, `issue-decomposition`, `dependency-mapping`, `timeline-planning`, `architecture-diagramming`) | An orchestrating skill that turns a description into 5-15 INVEST issues with plan-local ids, a Mermaid dependency graph with the critical path, a Gantt from S/M/L/XL estimates, one confirmation gate | MIT, commit `3ca55a9` | Vendored under `rubrics/vendor/britt-claude-code-skills/`. Plan-local ids, cycles are errors, critical path as the longest chain, size-weighted estimates, ask once |
| obra/superpowers (`brainstorming`, `writing-plans`) | Questions-then-playback before planning; plans as bite-sized tasks with exact files, an Interfaces block (consumes / produces) per task, a self-review for coverage and type consistency | MIT, commit `bb92a77` | Vendored under `rubrics/vendor/superpowers/`. The contract-before-both-sides rule, task right-sizing (smallest unit a reviewer can accept alone), file structure first |
| petestewart/claude-skills (`plan`, `project-planner`) | PROBLEM → PRD → specs → PLAN.md pipeline with phased tasks and an orchestrator that dispatches subagents | MIT (README statement; no LICENSE file), commit `96f3056` | Vendored under `rubrics/vendor/petestewart-claude-skills/`. Phases as milestones; the plan as the single source the executors read |
| github/spec-kit (`plan-template.md`, `tasks-template.md`) | Spec-driven development: a foundational phase, then one phase per user story, `[P]` for parallel tasks, `backend/src/` and `frontend/src/` path conventions | MIT, commit `c6a4c18` | Vendored under `rubrics/vendor/spec-kit/`. Foundational chunks first, one slice per story, parallelism expressed by absent dependencies |
| Shrimp Task Manager, Backlog.md, Task Master | Runtimes: an MCP task server with a React viewer; markdown tasks with a Kanban web UI; PRD-to-tasks CLI with dependency validation | MIT; MIT; MIT + Commons Clause | Not copied (runtimes, and the Commons Clause); ideas in `rubrics/vendor/planning-tools/NOTES.md` |
| Cytoscape.js 3.34.4, dagre 2.0.0, cytoscape-dagre 4.0.1 | Graph rendering and layered layout libraries | MIT | Evaluated, not vendored: the viewer is dependency-free so the generated file opens offline; they are the upgrade path for plans with hundreds of chunks |

### What the department does now

A project breakdown is a third artefact beside C4 views and ADRs: `docs/architecture/plan-<slug>.md` with Goal, Shape, a Chunks
table (`id | chunk | layer | depends on | contracts | size | acceptance`, optional `owner` and `status`), a Contracts table (`id |
kind | provider | consumers | shape`), Milestones, Risks and rabbit holes, Open questions. The status column follows the studio
board in `studio-ops/docs/github-workflow.md` (Inbox → Validate → Ready → In progress → Review → Done, plus Parked; `blocked` as
the label is): `inbox`, `validate`, `ready`, `in progress`, `review`, `done`, `parked`, optionally followed by `blocked`; common
aliases (todo, not done, wip, in review, completed, on hold) are accepted, and a missing column means every chunk is in the inbox. Layers are frontend, backend, data, shared,
infra, qa, docs. Rules in `checklists/breakdown.md`; the auditor's material list in `audit.md` gained a breakdown block.

The mechanical checks (`python -m mix_agents.departments.architecture.checks .`, the pack's one tool) parse those tables:

| Rule | Fires when | Severity |
|---|---|---|
| ARCH-PLAN-NO-CHUNK-TABLE | a plan has no Chunks table with id and layer columns | material |
| ARCH-PLAN-LAYER / -SIZE / -ACCEPTANCE | a layer outside the seven, a size not S/M/L, an acceptance cell that is not a testable sentence | material |
| ARCH-PLAN-DUPLICATE-ID / -DEP-UNKNOWN / -CYCLE | duplicated ids, a dependency on an unknown id, a cycle | material |
| ARCH-PLAN-CONTRACT-KIND / -UNKNOWN / -SHAPE | a kind outside endpoint, event, schema, component, file, job; a provider, consumer or referenced contract that does not exist; a shape without the concrete interface | material |
| ARCH-PLAN-CONTRACT-DEP | a consumer that does not depend (directly or transitively) on the contract's provider | material |
| ARCH-PLAN-NO-CONTRACT | frontend and backend chunks with no contract between them | material |
| ARCH-PLAN-MILESTONE-UNKNOWN | a milestone naming a chunk that does not exist | material |
| ARCH-PLAN-GRAPH-MISSING / -STALE | no `plan-<slug>.graph.html` beside the plan, or one generated from an older version (sha256 of the parsed plan in a meta tag) | material |
| ARCH-PLAN-PLACEHOLDER | TODO, TBD, FIXME, "someone", "???" | material |
| ARCH-PLAN-STATUS | a status outside the studio board's set | material |
| ARCH-PLAN-DONE-BEFORE-DEPS / -WIP | a chunk done while a dependency is not done; an owner with more than one chunk in progress (the board's one active build issue per person) | minor |
| ARCH-PLAN-NO-SLICE / -ORPHAN / -TOO-BIG | first milestone not spanning frontend and backend; a chunk in no milestone; more than 40 chunks | minor |

The checks also print the critical path (longest chain weighted S=1, M=3, L=5). `... checks render .` writes the graph: one
self-contained HTML file per plan (`graph_template.html`, no network, no library), with one column per layer so two people can each
take a column, rows by dependency level from the top (level 0 needs nothing; every chunk sits below everything it depends on),
edges pointing down, the critical path thick, hover highlighting of what a chunk needs (orange) and what it unblocks (blue).
Every node carries its board status as a pill (done nodes tinted, parked nodes dashed, blocked nodes with a red bar) and the
owner's initials; the header shows a status progress bar with counts; each column header counts its done chunks. The side panel
opens on an overview (in progress, can start now, blocked, per-owner progress, the critical path, milestone progress) and shows,
per chunk, its acceptance, what it needs first and whether that is done, what it unblocks, its contracts and milestones. Filters:
layer toggles, status, milestone, owner, search; pan and zoom. A worked example: `docs/architecture-department/example/plan-saved-searches.md`
and its graph.

Required headings for `docs/architecture/plan-*.md` are Goal, Shape, Chunks, Contracts, Milestones, Open questions; the shared
artefact collector now applies only the most specific heading pattern to a file, so the C4 rule (`docs/architecture/*.md`:
Context, Containers) no longer fires on breakdowns.

### Updating statuses on the graph

The plan file is the single source; the graph is always rendered from it. Three ways to change a chunk's status, owner or blocked
flag, all ending in the same file and a fresh graph:

| Way | How | When |
|---|---|---|
| Edit the table | change the status cell in `docs/architecture/plan-<slug>.md`, run `... checks render .` | the builder or a reviewer in the repository |
| `set` command | `python -m mix_agents.departments.architecture.checks set . plan-<slug> <chunk> "<status>" [--owner=NAME] [--blocked\|--unblocked]` (aliases such as todo, wip, in review, completed, on hold are normalised) | scripts, the fleet, a quick terminal update |
| On the graph | `python -m mix_agents.departments.architecture.checks serve .` (binds 127.0.0.1:8765, no authentication, edits only files under the given root), open `http://127.0.0.1:8765/plan-<slug>.graph.html`, use the Update form in a chunk's panel; the server rewrites the plan's cells and re-renders | the owner and a partner working from the graph |

A graph opened as a plain file (`file://`) cannot write to disk: its Update form keeps the changes in that browser, shows them on the
graph, and offers "Download updated plan" (the plan text with the changed cells, to save over the plan file) or "Copy as commands"
(the equivalent `set` commands). Those edits are keyed to the graph's plan hash, so they vanish once a newer graph is rendered. The
cell rewriting is the same in Python (`rewrite_chunk_cells`) and in the viewer: only the status and owner cells of the named row
change, the two columns are appended when the table lacks them, everything else is kept byte for byte.

### Measurement

Second benchmark task `config/bench_tasks/arch_plan_saved_searches.yaml` (category `architecture`, scoring `artifact`, 12 rounds /
35 direct turns; required files the plan and its graph): saved searches with email alerts in a FastAPI + HTMX monolith, at least
ten chunks across frontend, backend, data and qa, three contracts, three milestones with a thin first slice, both commands clean.
Not yet run live.

### Status

2026-10-16: built, tests added (`tests/test_yaml_departments.py`: rule coverage, render and staleness, silence without a plan, studio-board statuses, the set command and the serve endpoint;
`tests/test_common_departments.py`: most-specific heading pattern), suite green. Deliberately not done: no owners, states or dates in
the breakdown beyond owner and status (delivery's plan carries dates and evidence), no GitHub issue creation (the vendored skills do
that; the fleet's tasks live in its own state), no Gantt (sizes are weights, not days), no sync with the GitHub Project board (the
status vocabulary matches it so a later sync is a mapping, not a redesign).

Working rule (owner, 2026-10-16): every change to this extension is recorded in the department itself (this proposal, the
`breakdown.md` checklist, the role prompts in `department.yaml`, the tests) in the same commit, so a future task can reproduce the
behaviour from the pack alone.
