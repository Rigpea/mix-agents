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
