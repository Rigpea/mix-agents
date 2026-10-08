# Product Management department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five resources from the owner's catalog (`remaining_deparment.md`, D08). Licences were read from the pages on 2026-10-07; one
source is vendored at a pinned commit (`mix_agents/departments/product/VENDORED.yaml`, `rubrics/vendor/github-docs-issues/`
with LICENSE + SOURCE.txt); the other four are notes only (`rubrics/vendor/<name>/NOTES.md` with URL, licence statement and a
summary in our own words). Our distillations live in `rubrics/checklists/` and cite their sources.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| Shape Up (Basecamp, basecamp.com/shapeup) | A free web book on shaping work before betting on it: appetite before solution, breadboards and fat-marker sketches, rabbit holes and no-gos, the betting table, scopes and hill charts, circuit breaker, cool-down | "Copyright ©1999-2026 37signals LLC. All rights reserved." (no reuse licence) | Notes only. The pitch-shaped PRD (problem, appetite, elements, rabbit holes, no-gos), fixed time / variable scope, scope hammering, "bets not backlogs"; in `scope.md` |
| GOV.UK Service Manual: user research (29 guides) | Official UK government guidance on user research: what user needs are and how to write them, discovery research, research questions, inclusive recruitment, consent and data, analysing sessions | Open Government Licence v3.0 ("All content is available under the Open Government Licence v3.0, except where otherwise stated") | Notes with attribution and short quotations (the current manual has no markdown repository; the 2013 alphagov repo is the legacy text). The user-need form, evidence rules, discovery outputs, research-questions-first, analysis method; in `discovery.md` and `prd.md` |
| GitHub Issues docs (`about-issues`, planning and tracking, creating an issue, issue templates and forms) | Official docs on issues as structured, linkable work items; templates and issue forms with validation | CC BY 4.0 (content) | Vendored (7 pages). Stories and requirements become issues with templates; links from PRD requirements to issues and PRs; in `stories.md` |
| Atlassian Agile Coach: user stories | A guide to the story template, when stories are written, acceptance criteria, epics | Copyright Atlassian (no reuse licence; page is client-rendered) | Notes only. `As a [persona], I want [goal], so that [reason]`, INVEST (Bill Wake), acceptance criteria before work; in `stories.md` |
| The Lean Product Playbook (Dan Olsen; the owner's own copy and notes) | The book the owner's next product is for: the Lean Product Process (seven listed steps) and the Product-Market Fit Pyramid | Copyright (Wiley 2015); official site lists the step names | Notes only: step names and the pyramid's layer names as section headings; the owner's notes are the knowledge source; nothing from the book is copied into the repository; in `lean_product.md` |

Facts that shape the department: GOV.UK's rule that anything not from users is an assumption to be proven; its user-need form
(`As a … I need … so that …`); Shape Up's order (appetite, then a bounded pitch with rabbit holes and no-gos, then a bet);
Atlassian's story form with acceptance criteria before work; Olsen's seven process steps as the questions an MVP definition
must answer. The site lists seven steps (not six) and shows the pyramid only as an image; the checklist names the market and
product layers as the author presents them publicly and marks them as structure only.

What our fleet has today for product: the chat's front desk turns one sentence into an objective with acceptance criteria and
a size (small / medium / large), and the board (Opus + GPT) plans and reviews from that sentence. There is no product artefact
(no PRD, pitch or story set), no discovery step, no hypotheses, no success metrics, no rejection conditions, and no place where
ambiguity is listed rather than silently resolved; acceptance criteria exist only per task, written by the planner. The owner's
next project is a product for *The Lean Product Playbook*, so the department's first job is a PRD-lite and MVP definition
written from the owner's notes, audited against these checklists before any build starts.

## 1. Same shape as the other departments

The product department is a YAML-defined pack (`mix_agents/departments/product/department.yaml`) whose evidence kind is `artifact`: the harness checks documents, not test runs.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the product plan rules, `scope.md` and `lean_product.md`; evaluate against the artefact evidence |
| technical_ceo + codex_chair | Claude Code / Codex | arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, in the task worktree | PRD-lite, user stories, scope statement, discovery plan under `docs/product/`; task class `product_spec` |
| senior_engineer | as in engineering | only when the plan needs it |
| product.auditor | `dept.auditor` | applies `audit.md` to the documents |

Plan rules in one paragraph: define the right problem with explicit boundaries and acceptance criteria before anyone builds; problem before solution; every requirement has a testable acceptance criterion; ambiguity goes under Open questions and is never resolved silently; scope changes are the owner's decision; no review tasks; nothing from The Lean Product Playbook is copied, its steps are followed in our own words from the owner's notes. Minimum 12 rounds, $0.30 task cap.

The worker preface asks for complete documents with the required sections, numbers for every metric (or "not measurable yet, because"), Given/When/Then acceptance criteria, an explicit Open questions section and no placeholders.

## 2. What proves a product task done (evidence the harness collects)

The artefact collector (`departments/common/evidence.py`, `collect_artifact_evidence`) applies the `artifacts` block of the pack:

| Rule | Setting | Material? |
|---|---|---|
| required_files | `docs/product/*.md` must exist | yes |
| required_headings | `docs/product/PRD*.md`: Problem, Users, Hypotheses, Value proposition, Scope, Out of scope, Acceptance criteria, Success metrics, Open questions; `docs/product/*stories*.md`: Acceptance criteria | yes, per missing section |
| min_words | 250 per document | yes |
| placeholder | TODO/TBD-style text and similar placeholders | yes, `file:line` |

The pack lists no tools. Local links are checked by the same collector. Then the auditor reads the documents with `audit.md`; a PASS with material mechanical findings becomes FAIL. Report: `state/local/product_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources | Licence handling |
|---|---|---|
| `prd.md` | GOV.UK Service Manual user research, Shape Up, GitHub Issues docs, The Lean Product Playbook (owner's notes only); fleet rules marked [fleet] | GOV.UK OGL v3.0 (notes, attributed); Shape Up copyright 37signals (notes); GitHub docs CC BY 4.0 vendored under `rubrics/vendor/github-docs-issues`; the book is not reproduced |
| `stories.md` | Atlassian user-story guide (notes), GOV.UK user needs, GitHub Issues docs | Atlassian has no reuse licence: notes only |
| `scope.md` | Shape Up ideas as fleet rules | book text not reproduced |
| `discovery.md` | GOV.UK: learning about user needs, user research in discovery, research questions, analysing a session | OGL v3.0, attributed |
| `lean_product.md` | the Lean Product Process step names as publicly listed on leanproductplaybook.com | nothing from the book copied; content from the owner's notes |
| `audit.md` | the five files above | auditor instruction |

## 4. Measurement

One artefact-scored benchmark task: `config/bench_tasks/product_prd_habits.yaml` (category `product`, task class `product_spec`, scoring `artifact`, 12 rounds / 30 direct turns; required files `docs/product/PRD-habit-tracker.md` and `docs/product/stories.md`). The builder writes the PRD-lite and at least five stories for a habit-tracking app, following the Lean Product Process order. Scoring applies the same artefact rules as the harness. Run:

```
uv run python scripts/fleet.py bench --suite depts1 --categories product --arms fleet
```

Live run pending tonight; results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

Built 2026-10-07, committed in the wave 1-2 commit. Deliberately not done: no tool-based check beyond the artefact rules (metric numbers and testability are the auditor's judgment), Shape Up and Atlassian are notes only, and the book stays on the owner's shelf. The first real use is the PRD-lite for the owner's product for The Lean Product Playbook.
