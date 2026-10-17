## Pyramid checklist (the TLPP method in our own words, from the owner's reading notes as restated in the TLPP plans `docs/plan/01-04`; step and layer names as publicly listed; nothing from the book is reproduced; fleet rules marked [fleet])

The product-market fit pyramid has the market below (target customer, underserved needs) and the product above (value proposition,
feature set, user experience). Every layer is a hypothesis with evidence and a status; a later layer never runs before the earlier
one has evidence; when a test breaks a layer, work goes back to that layer, not to the start. Problem space (steps 1-3, the
customer's world) comes before solution space (steps 4-7, ours); a feature written where a need belongs is a MATERIAL finding.
Documents live under `docs/tlpp/products/<product>/` with the file names below; each has the listed `##` sections in order [fleet].

### 1-target-customer.md
- `## Hypothesis`: who the customer is, written fast as a best guess, with a status (guess, interviewing, supported, refuted,
  replaced) and a confidence; user versus buyer named when they differ.
- `## Segments`: the four dimensions (demographic or firmographic; psychographic; behavioural; needs-based), the adoption segment
  (innovators, early adopters, early majority, late majority, laggards, in our own words) and which segment goes first and why.
- `## Persona`: one composite from the pool (`docs/tlpp/scans/<slug>/personas.json` or the TLPP pool) with its grounding score and the real people
  behind it; a persona under the grounding threshold (60) is labelled "not yet grounded" and cannot carry a later step alone.
- `## Screener`: the questions that admit or exclude a candidate for interviews and tests, each tied to a segment dimension.
- `## Evidence`: observed respondents versus expected segment; a mismatch spawns a new candidate rather than being ignored.
- `## Status` and `## Open questions` (owner-decided items listed, never resolved silently).

### 2-underserved-needs.md
- `## Needs`: a table `need | population | source` of needs as benefits in the customer's words (feature → benefit → need: the
  need exists first, a feature is one solution). Needs from the scan export are cited by statement; interview needs by interview id.
- `## Importance and satisfaction`: importance on a unipolar labelled scale, satisfaction with today's solution on a bipolar one,
  the same scale for every need; figures without real ratings are marked "estimated from online text" (sample size zero gives
  direction, small samples give direction, large ones give confidence); every rating carries a date and a sample size.
- `## Hierarchy`: needs grouped by level (owner's five default levels); lower levels must be met before higher ones count.
- `## Kano`: must-have, performance or delighter per need with a reason and a date (classes migrate down over time).
- `## Rankings`: gap (importance − satisfaction, with its two flaws noted), opportunity score (importance + max(importance −
  satisfaction, 0)), value delivered (importance × satisfaction), opportunity to add value (importance × (1 − satisfaction)); the
  owner's formulas as recorded in the plans.
- `## Underserved needs`: the shortlist `need | population | importance | satisfaction | why underserved`, estimates labelled.
- `## Open questions`.

### 3-value-proposition.md
- `## Needs versus alternatives`: a table `need | us | alternative A | alternative B ...` with the current solutions named (including
  manual workarounds and doing nothing).
- `## Must-haves` (parity: met, not differentiating), `## Performance` (where we compete and by how much), `## Delighters` (what
  differentiates; delighters decay, so they carry a date).
- `## Differentiation`: the one-paragraph promise: which needs we meet better than the alternatives and which we deliberately do
  not; a promise that lists features instead of needs is MATERIAL.
- `## Open questions`.

### 4-feature-set.md
- `## Features`: a table `feature | need | benefit | size` ; every feature cites the need it serves (a feature without a need is
  MATERIAL); features are chunked small enough to estimate and to test one at a time.
- `## Stories`: user stories whose "so that" clause is the need, with acceptance criteria.
- `## Prioritisation`: value against effort (the owner's ROI reading), the ranking used, and what the ranking says.
- `## MVP scope`: the smallest feature set that tests the value proposition, each feature tied to a need and a Kano class (must-haves
  to parity, enough performance, at least one delighter where the promise rests on it).
- `## Out`: everything deferred, with the reason.
- `## Open questions`.

### 5-ux-prototype.md
- `## Fidelity`: which fidelity (sketch, wireframe, mock, clickable, live) and which breadth (qualitative with few people,
  quantitative with many) answers the current question, and why.
- `## Flows`: the user flows the prototype must demonstrate, each tied to a story.
- `## Design principles`: the few rules the prototype follows (in the owner's words; hand-off to the design department where
  pages are built).
- `## Prototype plan`: what is built, by whom, by when, what it must show, what it deliberately leaves out.
- `## Open questions`.

### 6-customer-test.md
- `## Who`: candidates who pass the screener, 5 to 8 people per round (the method's range; more rounds, not larger ones), how
  they were reached, consent noted, pseudonyms only.
- `## Script`: the one-to-one script (per benefit: what does this mean to you, how might it help, how valuable, why), a separate
  note-taker, exact quotes marked as quotes.
- `## Measures`: what is observed and counted (task completion, confusion points, the "would you use this" question, willingness
  to take a next step), decided before the round.
- `## Results`, `## Learnings` (what confirmed and what broke which layer), `## Decision`: persevere, pivot (which layer) or stop,
  ending with `Decision: owner`.
- `## Open questions`.

### 7-iterate.md
- `## Fit signal`: the metric that signals fit for this product (for example a retention curve that flattens, repeat use, a
  "very disappointed" style survey the owner chooses), with its threshold and the date it is measured.
- `## Metrics`: a table `metric | how measured | source | target` (a metric without a measurement method is MATERIAL); the owner's
  acquisition-activation-retention-revenue-referral style funnel in our own words.
- `## Retention`: the retention curve by cohort, read for a flattening; small samples give direction only.
- `## Business equation`: how the product makes money, written as the few variables that multiply (users, conversion, price,
  retention, cost), with the ones the next iteration moves.
- `## Experiments`: the A/B or before/after tests planned, each with the metric it moves and the decision it informs.
- `## Decision`: persevere / pivot / stop with `Decision: owner`.
- `## Open questions`.

Rules
- Every number carries a source: the scan export, an interview id, a test round, or "estimated" [fleet].
- Personas and needs come from the pool (people are evidence, never invented); a quote keeps its handle, platform and source [fleet].
- Scans run only through the department's scanner under its caps; the owner raises caps in `department.yaml`, nowhere else [fleet].
- The product department's PRD-lite is written from steps 1-4; the design department builds the prototype of step 5; the
  delivery department plans the build; this department owns the evidence and the decision recommendations [fleet].
