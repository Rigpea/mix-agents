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
