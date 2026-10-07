## Testing checklist (distilled from obra/superpowers skills `test-driven-development`, `systematic-debugging`, `verification-before-completion` (MIT); Schemathesis README and reference/checks (MIT); testcontainers-python README and `postgres` module (Apache-2.0); fastapi-best-practices "Set tests client async from day 0" (MIT))

TDD loop (Superpowers "Red-Green-Refactor"; "if you didn't watch the test fail, you don't know if it tests the right thing")
- MUST write the failing test before the production code, for new features, bug fixes, refactors and behaviour changes alike. One behaviour per test, a name that says which production change would make it fail, real code over mocks unless a dependency is unavoidable.
- MUST run the test and watch it FAIL for the right reason (an assertion about the missing behaviour, not an import error or a typo) before writing code. A new test that passes immediately is testing existing behaviour: fix the test.
- MUST write the minimal code to pass, then run the whole suite (the project's, not just your file) and watch it pass with pristine output (no warnings, no stray prints). Other tests failing -> fix now, not later.
- Then refactor: remove duplication, improve names, extract helpers; tests stay green. Repeat.
- Red flags that mean "delete the code and start over with the test": code before test; test added "later"; cannot explain why the test failed; "I already manually tested it"; "keep it as reference".
- Bug fix: MUST start with a failing regression test that reproduces the bug; for a regression test also verify it fails when the fix is reverted (write -> pass -> revert fix -> MUST FAIL -> restore -> pass) [verification-before-completion "Regression tests"].

Systematic debugging (Superpowers; "find root cause before attempting fixes; symptom fixes are failure")
- Phase 1 MUST come before any fix: read the error message fully, reproduce consistently, check recent changes, gather evidence at each boundary (log the actual payload / SQL / status), trace the data flow.
- Phase 2: find a working example and compare; list the differences; understand the dependency's real behaviour.
- Phase 3: form ONE hypothesis, test it with the smallest change, verify before continuing; if you do not know, say so and gather more evidence instead of guessing.
- Phase 4: write the failing test, implement one fix, run the suite. If the fix does not work, return to Phase 1. If three fixes have failed, the problem is the design: stop and raise it (the Manager re-plans).
- Red flags: "quick fix for now"; "just try changing X"; several changes then run tests; "it's probably X"; a new problem appears in a different place after every fix.

Verification before completion (Superpowers; "evidence before claims, always")
- Before saying done, fixed, passing or complete: identify the command that proves it, run the FULL command fresh, read the whole output and the exit code, count failures, and only then make the claim with the output quoted. The harness re-runs the suite itself; a summary that disagrees with the harness is rejected.
- MUST NOT use "should", "probably", "seems to", and MUST NOT report partial runs (`-k one_test`) as the suite passing.

What to test for an API change
- MUST cover: the happy path with the exact response shape; every documented error status (400/422 validation, 401 anonymous, 403 other user's object, 404 unknown id, 409 conflict/duplicate idempotency key); pagination edges (empty page, last page has no `next`, invalid cursor -> 400, `limit` above the cap -> 400); idempotent replay returns the stored response and does not duplicate the side effect; the migration up and down.
- Use the async client: `httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")` fixture, `pytest.mark.asyncio`; override `get_db` and the auth dependency through `app.dependency_overrides` and reset after each test [FastAPI BP; AGENTS.md].
- Test data: builders/factories with defaults, explicit values only for what the test asserts; no shared mutable fixtures across tests; no `sleep`, no wall-clock dependence (inject the clock), no network.

Contract and property testing with Schemathesis
- SHOULD run Schemathesis against the app's own OpenAPI once the routes exist. Installed here: schemathesis 4.x, whose CLI has no `--app`; for an ASGI app use the pytest integration: `schema = schemathesis.openapi.from_asgi("/openapi.json", app)` then `@schema.parametrize()` on a test that calls `case.call_and_validate()` (the harness does exactly this under `_contract/` and removes it); against a running server: `schemathesis run <url>/openapi.json --checks all --max-examples 20`.
- Built-in checks and what a failure means: `not_a_server_error` (any 5xx = a bug); `status_code_conformance` (a code the spec does not document); `content_type_conformance`, `response_schema_conformance`, `response_headers_conformance` (the response does not match the contract); `negative_data_rejection` (invalid input accepted); `positive_data_acceptance` (valid input rejected); `missing_required_header`; `unsupported_method` (undocumented method not answered with 405); `ignored_auth` (a protected operation answered without credentials); `use_after_free` / `ensure_resource_availability` (resource lifecycle broken). A Schemathesis failure is MATERIAL for routes the task wrote.

Integration tests against a real database
- SHOULD run integration tests on the production engine with Testcontainers when Docker is available: `from testcontainers.postgres import PostgresContainer`; `with PostgresContainer("postgres:16") as pg: engine = create_engine(pg.get_connection_url())`, as a session-scoped fixture that runs migrations once; the package is `testcontainers` (`testcontainers[postgres]`). Fall back to SQLite only for pure unit tests, and never let a SQLite-only suite be the sole evidence for Postgres-specific SQL (JSONB, arrays, `ON CONFLICT`, row locks).
- Keep tests independent: each test runs in a transaction rolled back at the end, or truncates its tables; order MUST NOT matter.

Reviewer quick scan: new route without a test for each documented error code; test that never asserts on a response body; `time.sleep` in tests; tests sharing a module-level mutable object; a migration without `downgrade` coverage; a "passes" claim with no run output in the worker summary.
