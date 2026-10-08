## Resilience checklist (distilled from Stripe's idempotent-requests reference and idempotency post (notes, copyright), Zalando chapters http-requests / http-headers / common-headers (CC BY 4.0, backend copy), RFC 9457 (vendored); fleet-only rules marked [fleet])

Timeouts and retries on outbound calls (HTTP clients, queues, third-party SDKs)
- MUST set an explicit timeout on every outbound call (connect and read); a call without a timeout is MATERIAL [fleet; backend operations.md].
- MUST retry only idempotent operations (GET, PUT, DELETE, and POST/PATCH carrying an idempotency key); retrying a non-idempotent call is MATERIAL [Zalando 149, 229; Stripe].
- Retries MUST use exponential backoff with jitter and a bounded attempt count; MUST honour `Retry-After` on 429 and 503; MUST NOT retry 4xx other than 408/429 [Stripe post; Zalando 153].
- SHOULD wrap flaky dependencies in a circuit breaker (open after N failures in a window, half-open probe, closed on success) and MUST fail fast while open with a problem-details 503 [fleet].

Idempotency keys (POST and non-idempotent PATCH)
- MUST accept `Idempotency-Key` on every POST that creates or charges; the server stores (key, request hash, status, body) in the same transaction as the write; a repeat with the same key and payload returns the stored status and body; the same key with a different payload returns 422 problem details naming the key; a key whose first request is still executing returns 409 [Stripe reference + post; fleet rule 2026-10-07, backend api.md].
- Keys are client-generated (UUID v4 or equivalent entropy), at most 255 characters, never derived from personal data, and expire after a documented TTL (Stripe: 24 hours) [Stripe reference].
- Results are stored only once execution starts; validation failures and concurrency conflicts are not stored and may be retried [Stripe reference].

Rate limiting
- MUST return 429 with problem details when a client exceeds its limit and SHOULD expose `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` (or `X-RateLimit-*`) and `Retry-After` [Zalando 153].
- Limits MUST be per credential, not per IP alone; the limit values MUST be documented in the contract [Zalando 153; fleet].

Webhooks the service sends
- MUST sign every delivery (HMAC over the raw body with a per-endpoint secret, signature and timestamp in headers) and document the scheme; receivers MUST verify the signature before parsing [fleet; Stripe practice].
- Deliveries MUST carry an event id and be retried with backoff on non-2xx; receivers MUST be idempotent on event id [fleet].

Webhooks the service receives
- MUST verify the signature and reject stale timestamps (replay window, e.g. 5 minutes); MUST return 2xx quickly and process asynchronously; MUST dedupe on event id; unverifiable deliveries are logged and rejected with 400 [fleet].

Queues and dead letters
- Consumers MUST be idempotent on message id; poison messages MUST go to a dead-letter queue after N attempts with the error recorded; MUST NOT drop messages silently [fleet; backend events/outbox].

Error contracts
- Every error response MUST be RFC 9457 Problem Details (`application/problem+json`): `type` (URI or `about:blank`), `title`, `status`, `detail` (specific, no internals), `instance`; MUST NOT leak stack traces or SQL [RFC 9457 §3, §5; Zalando 176].
