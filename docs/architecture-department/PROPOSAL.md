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
