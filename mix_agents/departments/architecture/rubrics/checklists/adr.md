## ADR checklist (distilled from MADR, adr/madr templates and explanatory ADRs (MIT OR CC0-1.0), arc42 §9 architecture decisions (CC BY-SA 4.0), and the fleet's existing ADR rule in the backend department)

When an ADR is required (MUST, before or with the implementing change; the harness's ADR check fails a task that triggers
one of these without a `docs/adr/NNNN-<slug>.md`)
- A new deployable unit, data store, cache, queue, message broker, external service or SaaS dependency.
- A change of authentication or authorisation scheme, of API versioning or compatibility policy, of consistency model for a
  data set, of the primary database or migration strategy.
- Any one-way door (see review.md): a choice that is expensive or impossible to reverse (data format, public contract,
  vendor lock-in, split into services).
- A deliberate deviation from a department rule or an accepted ADR (the deviation IS the decision).

File and fields (MUST, MADR 4 shape)
- Path `docs/adr/NNNN-<kebab-slug>.md`, NNNN zero-padded and increasing; one decision per file; never edit an accepted ADR's
  decision, supersede it with a new one that links back.
- `# <title>` stating the decision as a short noun phrase ("Use PostgreSQL for the order store").
- `- Status:` one of proposed | accepted | deprecated | superseded by NNNN; `- Date:` ISO date; `- Deciders:` who decided.
- `## Context and Problem Statement`: the situation and the question, two to five sentences, with the constraints that bind
  (from nfr.md and the objective).
- `## Decision Drivers`: the forces that matter, as bullets, each a measurable or checkable concern (latency target, team
  skills, cost ceiling, compliance, operability).
- `## Considered Options`: at least two REAL options (a strawman is a MATERIAL finding); each named in one line.
- `## Decision Outcome`: `Chosen option: "<option>", because <the driver(s) it wins on>`.
- `### Consequences`: `Good, because ...` and `Bad, because ...` bullets; at least one of each (a decision with no cost has
  not been examined).
- `### Confirmation`: how we will know the decision holds (a test, a metric, a review); the harness or a named check.
- `## Pros and Cons of the Options`: per option, `Good, because` / `Neutral, because` / `Bad, because` bullets tied to the
  drivers.
- `## More Information`: links to the C4 view, the NFR table, related ADRs, the sources used.

Quality rules
- MUST compare options on the stated drivers, not on preference; MUST name the option that was rejected and why.
- MUST state what would invalidate the decision (a driver changing) and whether the door is one-way or two-way.
- SHOULD be under one page; the detail belongs in the design doc or the code.
- MUST NOT contain secrets, credentials or customer data.
