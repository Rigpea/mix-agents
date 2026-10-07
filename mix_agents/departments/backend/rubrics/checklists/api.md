## API checklist (distilled from the Zalando RESTful API Guidelines, chapters urls / http-requests / http-status-codes-and-errors / json-guidelines / pagination / compatibility / deprecation / http-headers / data-formats (CC-BY 4.0; rule ids in brackets); FastAPI Best Practices README "Follow the REST", "Docs" (MIT); Stripe, "Designing robust and predictable APIs with idempotency")

Contract first
- MUST write or update the OpenAPI description with the change; the spec is the contract and reviewers judge the diff against it [Zalando 151, 111]. FastAPI generates it: every route MUST set `response_model`, `status_code`, `summary`/`description`, and declare every documented error response.
- MUST specify success and error responses per operation [151]; MUST return a JSON object (never a bare array or scalar) as the top-level body [110].
- SHOULD hide `/docs` and `/openapi.json` outside allowed environments (`openapi_url=None` otherwise) [FastAPI BP "Docs"; ASVS 13.4.5].

URLs and naming
- MUST pluralise resource names (`/orders`, `/orders/{order_id}`), kebab-case path segments, snake_case query parameters and JSON properties, no trailing slash, no verbs in paths [134, 129, 130, 136, 141, 118].
- MUST identify sub-resources via path segments (`/orders/{order_id}/items`); SHOULD keep nesting to two levels [143, 147].
- MUST NOT use `/api` as a base path or URL versioning (`/v1/`); compatible extension is the default, media-type versioning only when unavoidable [135, 115, 113, 114].
- SHOULD reuse the same path-variable name for the same entity across routes so one dependency validates it (`{profile_id}` everywhere) [FastAPI BP "Follow the REST"].

Methods and status codes [148, 149, 220, 243]
- GET safe and idempotent, never with a body; PUT replaces (idempotent); PATCH partial (SHOULD be idempotent); DELETE idempotent; POST creates or triggers.
- 200 any success with a body; 201 created (POST/PUT, with `Location`); 202 accepted for async processing; 204 success without a body (never with a body); 207 only for batch/bulk. SHOULD NOT use 3xx redirects in an API [251].
- Fleet rule (decided 2026-10-07): 400 for a malformed request or a missing required header; 422 for schema or business validation failures (FastAPI's default; Zalando prefers 400 and marks 422 do-not-use, we keep FastAPI's convention and document it in the OpenAPI); 401 unauthenticated; 403 authenticated but not permitted (document only object-level denials); 404 unknown resource; 405 method not allowed (with `Allow`); 406 / 415 media type problems; 409 conflict (duplicate secondary key, stale state); 412 / 428 for `If-Match` preconditions; 429 rate limited.
- 429 MUST carry `Retry-After` (seconds) or the `X-RateLimit-Limit` / `X-RateLimit-Remaining` / `X-RateLimit-Reset` trio [153].
- 5xx: 500 unexpected; 502/503/504 upstream or overload; MUST NOT expose stack traces or internals in any error body [177].
- SHOULD be careful interpreting 404 from a dependency (it may mean "not configured", not "absent") [257].

Errors
- MUST return RFC 9457 problem details, media type `application/problem+json`, fields `type` (URI), `title`, `status`, `detail`, `instance`; every 4xx and 5xx the service produces [176]. Extension members are allowed; `detail` MUST NOT contain stack traces, SQL or secrets [177].
- Register one exception handler for validation errors, one for `HTTPException`, one catch-all for unexpected errors (generic message, logged with the request id).

JSON and data formats
- MUST use snake_case property names, pluralised array names, `UPPER_SNAKE_CASE` enum strings [118, 120, 240].
- MUST use the same semantics for `null` and an absent property; MUST NOT use `null` for booleans; SHOULD return `[]` not `null` for empty arrays [123, 122, 124].
- MUST serialise dates and times as RFC 3339 strings with an upper-case `T` and `Z` (`2026-10-07T14:07:17Z`); `_at` suffix for timestamps, `_date` for dates [169, 235].
- MUST represent money as an object `{amount: decimal-as-string or number with fixed scale, currency: ISO 4217}` and never a bare float; MUST state number formats (`int64`, `decimal`) in the schema [173, 171, 170].
- MUST use IDs that are URL-safe; SHOULD only use UUIDs when needed [228, 144].

Pagination [159, 160, 248, 161, 254]
- MUST paginate every collection endpoint. SHOULD use cursor pagination (`cursor`, `limit`), not offset; MUST cap `limit` server-side (document the max) and reject out-of-range values with 422 (validation).
- SHOULD return a page object: `{items: [...], next: <cursor or null>, prev?: ..., self?: ...}`; `next` absent/null on the last page. SHOULD avoid a total count (expensive, inaccurate).
- Cursors MUST be opaque to clients (encode the sort key + tie-breaker id), stable under inserts, and invalid cursors MUST yield 400.

Idempotency [229, 230, 231; Stripe]
- POST that creates MUST be safe to retry: either accept an `Idempotency-Key` header (client-generated unique key) or use a secondary key (unique business key stored on the resource, duplicates -> 409).
- With `Idempotency-Key`: store key -> (request hash, response status, body) with hard transaction semantics together with the resource write; replay the stored response for the same key + same payload; same key + different payload MUST return 422 problem details whose detail names the key (fleet rule; Zalando says 400, Stripe's post does not specify); a key reused while the first request is still in flight SHOULD return 409; keys MUST expire after a documented TTL (Zalando's example: 24 h); apply to POST and any non-idempotent PATCH.
- Clients retry with exponential backoff plus jitter [Stripe]; the server MUST document which operations are idempotent.

Headers [233, 184, 178, 180, 189]
- MUST accept and propagate a request/flow id (`X-Request-Id` or `X-Flow-ID`): read it, generate one when absent, write it to every log line and outgoing call, return it in the response.
- MUST set `Content-Type` correctly (with charset for text); MUST return `Location` on 201; MAY support `ETag` + `If-Match` for optimistic concurrency [182].
- Deprecation: MUST mark deprecated operations in the OpenAPI (`deprecated: true`); SHOULD send `Deprecation` and `Sunset` headers; MUST NOT start using a deprecated API [187, 189, 191].

Compatibility [106, 107, 108]
- MUST NOT break clients: adding optional fields/endpoints/enum values is fine; renaming or removing fields, changing types or semantics, or tightening validation is a breaking change and needs a new media-type version and a deprecation plan.
- Clients MUST tolerate unknown fields; servers SHOULD keep enums open (`examples`, not a closed list) when values may grow [112].
