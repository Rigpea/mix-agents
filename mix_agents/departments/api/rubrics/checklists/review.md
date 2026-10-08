## API review skill (what to check, in order, in a contract diff and in an integration adapter diff; sources as in contract.md, compatibility.md, resilience.md, security.md)

Contract diff (OpenAPI / AsyncAPI)
1. Is the document the generated one (FastAPI `app.openapi()`) and does Spectral pass with 0 errors? List warnings.
2. Classify every change: additive / deprecating / breaking (compatibility.md). Breaking without a version step = MATERIAL.
3. For each operation touched: `operationId`, `summary`, `tags`, `security`, `responses` for every raised error with problem+json, examples present and valid.
4. Naming: plural kebab-case paths, snake_case fields, no verbs, no `/v1/` path versions.
5. Pagination on every collection (cursor + capped limit), idempotency on every creating POST, rate-limit headers documented.
6. Events: channel addresses, message payload schemas, correlation id, versioning rule stated.

Adapter / integration diff (code that calls another system)
1. Timeout on every call; retries only on idempotent operations, with backoff + jitter and a bound; `Retry-After` honoured.
2. Idempotency key sent on creating calls and stored on the receiving side; dedupe on message/event id for consumers.
3. Circuit breaker or equivalent fail-fast on the dependency; problem-details 503 when open.
4. Credentials from the environment with least scope; outbound hosts allow-listed; TLS verification on.
5. Webhooks: signature verification + replay window before parsing (receive); HMAC signature + event id + retries (send).
6. Errors mapped to problem details without leaking the upstream's internals; upstream failures logged with request id.
7. Tests: at least one negative test per boundary (missing auth, invalid input, upstream timeout, replayed webhook) and a contract run (Schemathesis against the app's document, or Pact verification when a consumer contract exists).

Output format
- Group findings by file, `path:line - rule - one line`; state the classification of the contract change; end with `VERDICT: PASS|FAIL` and `material: N, minor: M` (audit.md).
