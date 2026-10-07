# Stripe, "Designing robust and predictable APIs with idempotency" (2017) — read, not vendored

- URL: https://stripe.com/blog/idempotency (read 2026-10-07).
- Licence: copyright Stripe, LLC; no licence displayed. Summary in our own words only.

The protocol (our words):
1. Networks fail in ways the client cannot distinguish: the request may never have arrived, or the response may have been lost
   after the server acted. A retry must therefore be safe.
2. GET, PUT and DELETE are idempotent by HTTP semantics; POST (create, charge, send) is not, so POST endpoints take an
   `Idempotency-Key` header.
3. The client generates a unique key per logical operation (a UUID is fine) and sends the same key on every retry of that
   operation; a new operation gets a new key.
4. The server stores, per key, the state of the request and the response it produced for the first successful execution.
5. A repeated request with a known key does not execute again: the server replies with the saved response, so the side
   effect happens once even if the client retries many times.
6. Keys are scoped per account/client and expire after a retention period (Stripe prunes them after 24 hours), after which a
   repeat is treated as new.
7. Client retries use exponential backoff (wait proportional to 2^n) with random jitter so retrying clients do not stampede.
8. On the server, structure the operation so its side effects happen exactly once and the rest is replayable; record the key
   atomically with the work when possible.
9. Conventions this department adds from current practice (not from the post): the same key with a different payload is a
   client error (HTTP 422, problem detail "idempotency key reused with different parameters"); a repeat while the first
   request is still in flight is a conflict (HTTP 409); the saved response is returned with its original status code.

How the department uses it: every mutating endpoint that creates or triggers something external follows this protocol; the
auditor checks for the header, the key store, the replay and the mismatch/in-flight behaviour.
