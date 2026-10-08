## Delivery plan checklist (distilled from GitHub Projects docs (CC BY 4.0), the Scrum Guide 2020 (CC BY-SA 4.0, Schwaber & Sutherland), Shape Up (notes), DORA (CC BY 4.0); fleet rules marked [fleet])

A delivery plan turns an approved objective (PRD-lite, pitch or request) into a task graph that people and agents can execute and that the harness can verify. It lives at `docs/delivery/plan-<slug>.md` in the project repository [fleet].

Required sections, in this order
- `## Goal` MUST state one outcome in one or two sentences and name the artefact that proves it (a Product Goal / Sprint Goal in Scrum terms: the single objective the work commits to) [Scrum Guide]. A list of features is not a goal; that is MATERIAL.
- `## Appetite` MUST state the time or effort the goal is worth BEFORE the task list, and what gets cut first if it runs over (fixed time, variable scope) [Shape Up]. No appetite is MATERIAL.
- `## Definition of Ready` MUST say what a task needs before anyone starts it: owner, acceptance criteria, dependencies resolved or explicitly deferred, size estimate, evidence kind [fleet].
- `## Definition of Done` MUST be the shared quality standard every task must meet before it is called done: tests green in the harness, review verdict recorded, docs touched, evidence linked. Without a Definition of Done an Increment cannot exist [Scrum Guide]. Done MUST mean "verified", never "committed" or "PR opened" [fleet].
- `## Tasks` MUST be a table with one row per task: `id | title | owner (role or person) | department | depends on | size (S/M/L) | evidence | state`. Every row MUST have an owner and an evidence kind; a row with no owner or `TBD` is MATERIAL [GitHub Projects: assignees communicate responsibility].
- `## Dependencies` MUST list every edge of the task graph as `A -> B (why)` and MUST be acyclic; a cycle is MATERIAL. Blocked-by / blocking relations are stated, not implied [GitHub Projects best practices].
- `## Milestones` MUST name at most a handful of checkpoints, each with the tasks that must be done, the evidence that proves it, and a date or iteration [GitHub Projects: milestones and iteration fields].
- `## Risks and rabbit holes` MUST name what could blow the appetite and the no-gos that are out of scope [Shape Up].
- `## Open questions` MUST list unresolved ambiguity with an owner; never resolved silently [fleet].

Rules
- MUST break large items into tasks small enough to finish and review in one sitting; large items become parent tasks with sub-tasks and a progress count [GitHub Projects: sub-issues, smaller pull requests are easier to review].
- MUST keep the whole plan inside the appetite; what does not fit goes to `### Out` of scope or a later milestone, not to an unbounded backlog.
- MUST give every task exactly one owner (a role from the fleet's registry or a named person) and one department whose harness evidence applies [fleet].
- MUST NOT plan work the goal does not need; "nice to have" rows are MATERIAL unless under a separate `### Later` heading.
- MUST state capacity explicitly when the plan spans more than one iteration (who is available, how much) [Scrum Guide: Sprint Planning considers capacity].
- SHOULD order tasks so that the riskiest unknown is attacked first and a thin end-to-end slice exists early (an Increment is usable; work in progress is not value) [Scrum Guide, DORA: small batches].
- SHOULD map each task to a GitHub issue (or the fleet's task id) and each milestone to a GitHub milestone or iteration when the project uses GitHub [GitHub Projects].
