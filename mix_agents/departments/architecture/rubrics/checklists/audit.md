## Architecture audit checklist (what the architecture auditor checks in a design document, an ADR, a C4 view or a project breakdown; sources as in adr.md, c4.md, nfr.md, tradeoffs.md, review.md, breakdown.md)

Report each finding as `path:line - <rule> - one line`, grouped by file; `✓ pass` for clean files; no preamble. Then the
consistency block and the closing verdict.

MATERIAL (any one fails the verdict)
- ADR without at least two real considered options, or with a strawman option (adr.md).
- ADR without consequences, or with only good consequences; no confirmation (how we will know).
- Decision outcome not tied to a stated driver ("because it is better" is not a driver).
- Constraints missing: no NFR table, or a line that reads TBD / high / fast / secure / scalable without a number or a
  "not applicable, because" (nfr.md).
- An undocumented one-way door: a new store, queue, deployable, external service, auth scheme, API version, consistency
  change or service split with no `docs/adr/NNNN-*.md` in MADR shape (adr.md, review.md).
- Diagram or text inconsistent with the code or the ADRs: a container or technology that the repository does not have, a
  chosen option the code does not implement, views that disagree with each other (c4.md).
- A speculative service split, a second database for convenience, or an event bus with one producer and one consumer, with
  no driver from the NFR table (tradeoffs.md).
- A dependency with no stated failure mode (timeout, retry, fallback, user impact), or a cache with no invalidation rule.
- Secrets, credentials or customer data inside the documents.

MATERIAL in a project breakdown (`docs/architecture/plan-*.md`, breakdown.md; the mechanical checks ARCH-PLAN-* run first and
are authoritative)
- A chunk that straddles layers (a row that changes the schema, the endpoint and the page), or whose layer is not one of
  frontend, backend, data, shared, infra, qa, docs.
- A contract without an exact shape (no method and path with fields, no event name and payload, no table and columns, no
  component props), or a frontend chunk built against an endpoint, event or component that no backend or shared chunk provides.
- An acceptance sentence that cannot be run or observed ("works", "is implemented", "looks good").
- A dependency cycle, a dependency on an id that does not exist, or a consumer that does not depend on its provider.
- A first milestone that is not a usable end-to-end slice when the plan has both frontend and backend chunks.
- Owners, states, dates or estimates in days inside the breakdown (they belong to the delivery plan), except the optional
  owner column that names who takes a chunk when two people split the work.
- A missing or stale generated graph (`plan-<slug>.graph.html` beside the plan).

MINOR (listed, not blocking)
- Wording, missing legend entries for colours or shapes, acronyms unexplained, ADR longer than a page, missing "More
  Information" links, missing date or deciders, inconsistent file naming.

Consistency block: for each container in the container view, the module or service in the repository that implements it
(or "missing"); for each accepted ADR touched by this change, whether the code matches its chosen option.

Close with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
