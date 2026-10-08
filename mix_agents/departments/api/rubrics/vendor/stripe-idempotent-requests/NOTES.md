# Stripe API reference, "Idempotent requests" — read, not vendored

- URL: https://docs.stripe.com/api/idempotent_requests (read 2026-10-07).
- Licence: copyright Stripe, Inc.; no reuse licence displayed. Facts recorded in our own words; nothing copied beyond field names.

Facts the page states (our words):
1. The mechanism is the `Idempotency-Key` HTTP request header; client libraries expose it as an `IdempotencyKey` request option.
2. It applies to `POST` requests only. `GET` and `DELETE` are idempotent by definition and a key on them has no effect.
3. The client generates the key; Stripe suggests a V4 UUID or another random string with enough entropy; keys are at most 255
   characters; sensitive data (emails, personal identifiers) must not be used as keys.
4. The server saves the status code and body of the FIRST request made for a key, whether it succeeded or failed (500 errors
   included), and returns the same result for later requests with that key.
5. Results are saved only once an endpoint actually starts executing. If the parameters fail validation, or the request collides
   with another request for the same key still executing, nothing is saved and the request may be retried.
6. The server compares the incoming parameters with the original request's parameters and returns an error when they differ,
   to prevent accidental misuse of a key.
7. Keys may be pruned once they are at least 24 hours old; a key reused after pruning starts a new request.

What the fleet takes from it (api checklists `resilience.md`): key per operation, server-side store of (key, request hash, status,
body), replay on match, error on mismatch, 409 while the original is still in flight (our addition: the page says "conflicts" without
a code), documented TTL (24 h is Stripe's figure), POST and non-idempotent PATCH only.
