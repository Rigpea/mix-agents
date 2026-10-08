## Integration test checklist (distilled from testcontainers-python README + postgres module (Apache-2.0, vendored under the backend department), Schemathesis README + checks reference (MIT, same), Hypothesis docs `tutorial/settings`, `tutorial/flaky`, `tutorial/replaying-failures`, `how-to/suppress-healthchecks`, `stateful` (MPL-2.0), Fowler notes)

Real dependencies, one at a time
- An integration test proves the code talks correctly to ONE external system (database, HTTP API, queue, filesystem); it MUST run that system locally, never a shared or production instance. [Fowler]
- MUST use Testcontainers (`PostgresContainer` from `testcontainers.postgres`) when Docker is available (present on this machine) for a real database; the fixture SHOULD be session-scoped, run migrations once, and each test MUST start from a known state (transaction rollback or truncation). SQLite is the fallback when Docker is absent, recorded as such in the evidence.
- Connection details come from the container (`get_connection_url()`), never from hard-coded hosts or the developer's `.env`.
- MUST test the boundary's failure modes too: timeouts, connection refused, constraint violations, 4xx/5xx from the API.

Contract tests (Schemathesis)
- SHOULD run Schemathesis against the app's own OpenAPI once routes exist. Installed here: schemathesis 4.x; for an ASGI app use the pytest integration (`schema = schemathesis.openapi.from_asgi("/openapi.json", app)`, `@schema.parametrize()`, `case.call_and_validate(checks=[...])`); the fleet's backend harness runs the conformance checks (`not_a_server_error`, `status_code_conformance`, `content_type_conformance`, `response_schema_conformance`, `response_headers_conformance`) and treats a violation as material. `positive_data_acceptance` / `negative_data_rejection` are opinions about inputs the schema cannot express and are NOT run (measured 2026-10-07: they failed a correct opaque-cursor contract).
- A contract failure is a bug in the code OR the spec; the fix MUST change the one that is wrong, with the ADR/spec updated when it is the spec.

Property-based tests (Hypothesis)
- SHOULD use `@given` with strategies for pure functions, parsers, serialisers, idempotency and invariants (round-trips, ordering, commutativity), instead of hand-picked examples alone.
- MUST keep examples deterministic enough to replay: Hypothesis saves failures to its database (`.hypothesis/` by default) and replays them first; `@example(...)` MUST be added for every bug found so the regression survives a database wipe. [replaying-failures]
- `@settings(max_examples=N)` tunes effort (default profile 100); register profiles (`settings.register_profile("ci", ...)`, `--hypothesis-profile`) rather than editing tests per environment; `derandomize=True` for fully reproducible CI runs. [settings]
- Health checks (`HealthCheck.too_slow`, `function_scoped_fixture`, `data_too_large`, ...) MUST NOT be suppressed wholesale; suppress a named one with a comment saying why. [suppress-healthchecks]
- A Hypothesis test MUST be deterministic given its inputs: no state carried between examples, fixtures that reset per example, no wall-clock dependence (`tutorial/flaky`).
- Stateful (rule-based) tests SHOULD model multi-step APIs (create/read/update/delete sequences) with invariants. [stateful]

Test data
- SHOULD use builders/factories with sensible defaults and explicit overrides (`make_user(email=...)`) instead of giant fixtures; data MUST be minimal for the behaviour under test.
- MUST NOT depend on production data, real customer records or network resources.
