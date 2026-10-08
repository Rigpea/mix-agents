## Test strategy checklist (distilled from Fowler/Vocke "The Practical Test Pyramid" (notes only), pytest docs `explanation/flaky.rst` + `how-to/skipping.rst` (MIT), Playwright `best-practices` + `test-retries` (Apache-2.0); the fleet's own harness rules)

Purpose: turn each requirement into a reproducible proof the harness can run, never into a model's assurance that it works.

Mix by risk (the pyramid)
- MUST write many small fast unit tests, some integration tests (one external system at a time, run locally in a container), very few end-to-end tests (only high-value user journeys). The higher the layer, the fewer the tests. [Fowler]
- MUST place a check at the lowest layer that can prove it; a high-level test that only duplicates a lower one SHOULD be deleted, not kept "for safety". [Fowler]
- MUST test observable behaviour (given input, expected output or effect), never private methods or internal structure; a private method that needs a test is a design smell. [Fowler]
- SHOULD NOT unit-test trivial code (plain getters/setters, dataclass fields).
- MUST cover error paths and auth paths of new behaviour, not only the happy path (backend `testing.md`).

Acceptance criterion -> test mapping
- MUST map every acceptance criterion of a task to at least one named test (or a harness-run check) and record the mapping in the task summary: `criterion -> test_file::test_name`. A criterion with no test is MATERIAL (audit.md).
- MUST write the failing test before the code (TDD loop in backend `testing.md`); a test that passes on first run proves nothing until it has been seen failing for the right reason.

Isolation and determinism
- MUST make tests independent of order and of each other: fresh fixtures per test, `tmp_path`/`tmp_path_factory` for files, no shared mutable module state, no reliance on a prior test's side effects. [pytest fixtures, flaky.rst "System state"]
- MUST avoid time-based coupling: no `time.sleep` to wait for state; use explicit synchronisation, injected clocks, or `pytest.approx` for floats and timing tolerances. [flaky.rst "Overly strict assertion"]
- MUST pin randomness (seeded RNG, Hypothesis `derandomize` or `database` policy) so a failure replays.
- Thread or async tests MUST not depend on scheduling; shared state across threads is a flakiness source. [flaky.rst "Thread safety"]

No retry-until-green
- MUST NOT add retries, reruns or `flaky` decorators to make a failing test pass; a retry hides the defect and poisons the evidence. CI rerun-on-failure plugins MAY be used only to classify (quarantine) flakes, never to turn red into green. [flaky.rst "CI tools that rerun on failure", "Quarantine"]
- Playwright retries MAY be enabled on CI only, with trace `on-first-retry`, and a test that needed a retry MUST be reported as flaky, not passed. [Playwright test-retries, ci]
- MUST NOT mark a failing test `skip`/`xfail` to pass a gate; `xfail` MUST use `strict=True` (or `xfail_strict = true` in config) so an unexpected pass fails. [skipping.rst strict]

Failures are never ignored
- A failing required test blocks acceptance regardless of what the worker says; the harness run is the authority (the fleet's measured rule: executed/passed/failed come from the run, not the summary).
- Every failure MUST be triaged (triage.md): reproduced, classified (real / flaky / environment), given a minimal repro and an owner.
- MUST NOT delete or weaken an assertion to fix a failure without a recorded reason in the commit body.

Flaky-test policy
- A test that fails intermittently on unchanged code is flaky: MUST be quarantined (marked, excluded from the gate with a ticket) or rewritten within the task, never retried into green; the quarantine list is visible in the PR body. [flaky.rst "Quarantine", "Delete or rewrite the test"]
- SHOULD run the suite with randomised order periodically to expose state leaks (pytest-randomly / `-p no:randomly` to pin). [flaky.rst "Plugins"]

Pipeline order
- SHOULD run fast unit tests first, integration next, E2E last; a failure stops the later stages. [Fowler]
