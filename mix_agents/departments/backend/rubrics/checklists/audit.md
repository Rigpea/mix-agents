## Backend audit checklist (the auditor applies api.md, security.md, fastapi.md, testing.md, operations.md and architecture.md to the changed files, the diff, the harness test run and, when present, the exported OpenAPI; sources as named in those files)

Report each finding as `path:line - <rule id or short rule> - one line` grouped by file; `✓ pass` for clean files; no preamble. Then the OpenAPI block and the tests block.

Code (changed files)
- Security: string-built SQL (f-string, `%`, `.format`, interpolated `text()`); route that reads or writes per-user data without an auth dependency and an object-level check; secret, password, token or key literal; `jwt.decode` without `algorithms=[...]`; `allow_origins=["*"]` with credentials; `verify=False`; `shell=True` with request data; plain-text password storage or comparison; `debug=True`; exception text or stack trace returned to the client; credentials or tokens in a log statement; credentials in URLs.
- Async: blocking I/O (sync DB call, `requests`, `time.sleep`, file I/O, sync SDK) inside an `async def` route or dependency.
- API: route without `response_model` or documented error responses; non-JSON-object top-level body; camelCase fields; 422/400 used against the fleet rule (400 malformed/missing header, 422 validation, idempotency mismatch 422); collection endpoint without pagination or without a `limit` cap; POST create that is not retry-safe (no idempotency key and no unique secondary key); error body that is not problem+json; missing `Location` on 201; 204 with a body.
- Data: migration without `downgrade` or with dynamic structure; schema change without a migration; destructive change without expand/contract; check-then-write on a limited resource without a lock or unique constraint.
- Architecture: a new service, store, cache, queue, auth scheme, versioning or consistency choice without `docs/adr/NNNN-*.md`, or an ADR whose chosen option differs from the code; a cache without an invalidation rule; a queue consumer that is not idempotent.
- Operations: outbound call without a timeout; retry of a non-idempotent call; heavy work at import time; health endpoint behind auth.
- Testing: new behaviour without a test; documented error codes without tests; `time.sleep` in tests; shared mutable test state; a worker summary claiming "passes" that the harness run contradicts.

OpenAPI block (computed when `openapi.json` was exported): list operations missing `responses` for the errors they raise, routes with no `summary`, paths with verbs or camelCase, and any Schemathesis failures by check name (`not_a_server_error`, `status_code_conformance`, `response_schema_conformance`, `negative_data_rejection`, `ignored_auth`, ...). Each Schemathesis failure on a route the task wrote is material.

Tests block (from the harness run): executed / passed / failed counts; a failed test on code this task wrote is material; `executed=0` on a task that added routes is material unless the task was documentation only.

What counts as MATERIAL (the only findings that fail a verdict): any security item above; a contract mismatch (response does not match the spec, undocumented status code, Schemathesis conformance failure); missing auth or object-level authorization on a route that handles user data; string-built SQL; a secret in code; an error response leaking internals; new behaviour without tests or a failing harness test; blocking I/O in an async route; an architecture-level change with no ADR; a migration that cannot be reversed; a non-idempotent create exposed to retries.

Everything else is MINOR: naming, docstrings, type hints, logging detail, import order, "consider", "ensure", style, missing summaries on internal routes, `print` instead of the logger. Never report code the task did not touch except where the task's change makes it wrong (e.g. a new route bypassing an existing auth dependency). Never count the same defect twice across files. Never infer a test result the harness did not report. VERDICT: FAIL only when material >= 1.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
