## API audit checklist (the auditor applies contract.md, compatibility.md, resilience.md, security.md and review.md to the changed files, the diff, the harness test run and, when present, the exported OpenAPI document with its Spectral and Schemathesis results)

Report each finding as `path:line - <rule id or short rule> - one line` grouped by file; `✓ pass` for clean files; no preamble. Then the contract block (what changed in the document and its classification) and the tests block (harness counts; contract run results).

MATERIAL (any one fails the verdict)
- An error response the code can return that the contract does not document, or a documented response the code never returns (Schemathesis conformance failure, Spectral `error`).
- A breaking change to a published operation or message schema without a version step and deprecation headers (removed/renamed field or operation, optional made required, type or format change, narrowed range, changed status semantics).
- A retry around a non-idempotent call, or a retry without backoff/jitter and a bound.
- An outbound call without a timeout; TLS verification disabled; a user-controlled URL fetched without an allow-list.
- A webhook handler that parses or acts before verifying the signature, or without replay protection; an outgoing webhook without a signature or event id.
- A creating POST without `Idempotency-Key` handling when the contract or task requires it; a key reuse with a different payload not rejected.
- A route or operation without authentication/authorization, or a per-object route without an ownership check; secrets in code, logs or the contract.
- An error body that is not RFC 9457 problem details or that leaks internals (stack trace, SQL, upstream response bodies).
- A collection endpoint without pagination or with an uncapped limit.
- New behaviour at a boundary with no negative test.

MINOR (reported, never fail the verdict alone)
- Missing `summary`, `tags`, examples or descriptions; naming nits; missing `Deprecation`/`Sunset` on an operation already marked deprecated in the document; missing rate-limit headers on a non-public API; style of the client code; documentation wording.

Never report code the task did not touch except where a changed operation's callers break. Never speculate about files you were not shown.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
