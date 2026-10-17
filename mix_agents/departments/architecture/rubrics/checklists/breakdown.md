## Project breakdown checklist (distilled from britt/claude-code-skills project-planning, issue-decomposition, dependency-mapping and timeline-planning (MIT); obra/superpowers brainstorming and writing-plans (MIT); petestewart/claude-skills plan and project-planner (MIT); github/spec-kit plan and tasks templates (MIT); the C4 container view (c4.md); fleet rules marked [fleet])

A project breakdown turns an approved goal (a PRD-lite, a picked need, a feature request) into chunks of work that the fleet's
departments can build in parallel, split by the layer each chunk lives in, with the contracts between layers named before anyone
builds either side. It lives at `docs/architecture/plan-<slug>.md`; its interactive graph is generated beside it as
`docs/architecture/plan-<slug>.graph.html` by `python -m mix_agents.departments.architecture.checks render .` [fleet]. The
delivery department later adds owners, states and evidence to the same chunks; this document decides the shape, not the schedule.

Required sections, in this order
- `## Goal` MUST state one outcome in one or two sentences and the artefact that proves it [spec-kit plan: summary first].
  A list of features is not a goal; that is MATERIAL.
- `## Shape` MUST name the containers the work touches (frontend, backend, data store, jobs, external systems) with their
  technology, which existing ADRs bind the work, and why the frontend/backend split falls where it does. Where the work needs a
  new one-way door, the ADR is written first (adr.md) and linked here.
- `## Chunks` MUST be a table `id | chunk | layer | depends on | contracts | size | acceptance` with two optional columns:
  `owner` (who takes the chunk when two people split the work) and `status` (the studio board's status for the chunk:
  `inbox`, `validate`, `ready`, `in progress`, `review`, `done` or `parked`, optionally followed by `blocked`; a missing column
  means every chunk is in the inbox) [studio-ops/docs/github-workflow.md: statuses Inbox → Validate → Ready → In progress →
  Review → Done plus Parked; blockers carry the `blocked` label; one active build issue per person]. One row per chunk:
  - `id` short and stable (`C1`, `FE-2`, `BE-3`); dependencies and milestones refer to it [project-planning: plan-local ids].
  - `layer` one of `frontend`, `backend`, `data`, `shared`, `infra`, `qa`, `docs`. A chunk that straddles layers is split; a
    chunk with an unknown layer is MATERIAL.
  - `depends on` the ids this chunk cannot start without, comma-separated, or `-`. The graph MUST be acyclic; a cycle or an
    unknown id is MATERIAL [dependency-mapping: flag cycles as errors].
  - `contracts` the contract ids this chunk provides or consumes, or `-`.
  - `size` S, M or L (S fits one sitting, M a day or two, L up to a week); anything larger is split [issue-decomposition: small,
    1-5 days]. Sizes feed the critical path (S=1, M=3, L=5) [timeline-planning].
  - `acceptance` one testable sentence: what a reviewer can run or see to accept the chunk [issue-decomposition: testable
    acceptance criteria]. Empty, "works", "done" or a placeholder is MATERIAL.
- `## Contracts` MUST be a table `id | kind | provider | consumers | shape`: every edge where one layer calls, reads or renders
  what another produces. `kind` is one of endpoint, event, schema, component, file, job; `provider` is the chunk id that
  produces it; `consumers` the chunk ids that use it; `shape` the concrete interface (method and path with request and response
  fields, the event name and payload, the table and columns, the component props) [writing-plans: Interfaces, Consumes and
  Produces]. A plan with frontend and backend chunks and no contract is MATERIAL. Every consumer MUST depend, directly or
  through other chunks, on the provider; a consumer that does not is MATERIAL.
- `## Milestones` MUST be a table `id | milestone | chunks | proves`: at most a handful of checkpoints, each listing the chunk
  ids it needs and the demonstration that proves it. The first milestone SHOULD be a thin end-to-end slice that touches both
  the frontend and the backend (an Increment is usable; two half-built layers are not) [spec-kit tasks: MVP story first;
  Scrum Guide via delivery/plan.md].
- `## Risks and rabbit holes` MUST name what could blow the size estimates (unknown APIs, data migrations, auth, third-party
  limits) and the no-gos [project-planning: risks and assumptions].
- `## Open questions` MUST list unresolved ambiguity with an owner; never resolved silently [fleet].

Rules
- Understand before decomposing: read the PRD, the existing code layout, the ADRs and the data model first; in an existing
  codebase, follow its conventions and name the files each chunk touches [project-planning step 2; writing-plans: file
  structure first]. Ask every open question once, in one batch, under Open questions [brainstorming: questions, then play
  back; project-planning: ask once].
- Split by what changes together, then by layer: a chunk is the smallest unit a reviewer could accept or reject on its own
  with its own test [writing-plans: task right-sizing]; setup, configuration and docs fold into the chunk that needs them.
- Name the interface before the implementation: the contract row is written before the two chunks that share it, with the
  exact shape, so frontend and backend can be built in parallel against it [writing-plans: Interfaces; spec-kit: contracts/].
- Foundational chunks (schema, auth, routing, shared components) come first and are few; everything else is grouped by the
  user-visible slice it serves so slices can ship independently [spec-kit tasks: foundational phase, then one phase per story].
- Mark what can run in parallel by leaving dependencies out, not by adding a flag; the graph shows parallel work as nodes at
  the same rank [spec-kit `[P]`; dependency-mapping: parallel opportunities].
- The critical path (the longest weighted chain) is stated in the Shape section or the milestone table so the owner sees what
  bounds the calendar [dependency-mapping, timeline-planning].
- The generated graph reads top-down: each layer is a column, each chunk sits one level below the lowest chunk it depends
  on, so everything above a chunk is finished before it starts and the columns show how the work divides between people
  [fleet; dependency-mapping: parallel work at the same level].
- Between five and forty chunks: fewer is a task, not a project; more means the plan needs sub-plans per slice [issue-decomposition:
  5-15 issues per plan]. A plan over forty chunks is a MINOR finding.
- Status and owner are the only tracking fields here, and they follow the studio board so the graph reads like the board; dates,
  evidence and handoffs live in the delivery plan (`docs/delivery/plan-*.md`). A chunk marked done while a chunk it depends on is
  not done, or an owner with two chunks in progress, is a MINOR finding [studio workflow rule 7; fleet].
- Run `python -m mix_agents.departments.architecture.checks render .` to generate the graph and then
  `python -m mix_agents.departments.architecture.checks .` before finishing; a missing or stale graph is MATERIAL [fleet].
- Updating statuses later, three equivalent ways, all of which keep the plan file as the single source and re-render the graph:
  edit the status cell in the Chunks table and run the render command; run
  `python -m mix_agents.departments.architecture.checks set . plan-<slug> <chunk-id> "<status>" [--owner=NAME] [--blocked|--unblocked]`;
  or open the graph through `python -m mix_agents.departments.architecture.checks serve .` (127.0.0.1 only) and change the
  status, owner or blocked flag in the chunk's Update form, which writes the plan and re-renders. A graph opened as a plain file
  keeps such edits in the browser and offers the updated plan file for download or the equivalent `set` commands; the plan is
  not changed until one of those is applied [fleet].
