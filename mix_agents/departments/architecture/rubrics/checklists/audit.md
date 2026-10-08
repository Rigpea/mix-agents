## Architecture audit checklist (what the architecture auditor checks in a design document, an ADR or a C4 view; sources as in adr.md, c4.md, nfr.md, tradeoffs.md, review.md)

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

MINOR (listed, not blocking)
- Wording, missing legend entries for colours or shapes, acronyms unexplained, ADR longer than a page, missing "More
  Information" links, missing date or deciders, inconsistent file naming.

Consistency block: for each container in the container view, the module or service in the repository that implements it
(or "missing"); for each accepted ADR touched by this change, whether the code matches its chosen option.

Close with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
