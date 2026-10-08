# QA & Testing department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five references from the owner's catalog (D04), read on 2026-10-07. Every licence was read from the repository's LICENSE
file or the page; every vendored copy is pinned to the commit read that day in `mix_agents/departments/qa/VENDORED.yaml`
and sits under `rubrics/vendor/<name>/` with its LICENSE and a SOURCE.txt. Two sources were already vendored by the backend
department and are referenced, not duplicated (`rubrics/vendor/pointers/SOURCE.txt`). One source could not be copied
(no licence) and has a `NOTES.md` with a summary in our own words. Our distillations live in `rubrics/checklists/`.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| pytest docs (pytest-dev/pytest `doc/en/`: how-to fixtures, parametrize, assert, skipping, usage, mark, monkeypatch, tmp_path; reference fixtures; explanation fixtures, anatomy, flaky) | The official manual for the Python test runner the whole fleet already uses: fixture scopes and lifecycle, parametrisation, assertion introspection, `pytest.approx`, marks and `--strict-markers`, `skip`/`xfail` with `strict`, and a dedicated page on flaky tests (root causes: system state, overly strict assertions, thread safety; strategies: quarantine, delete or rewrite, randomised order, no rerun-until-green) | MIT | Vendored (13 files). `unit.md` and `strategy.md` rules on fixtures, parametrisation, marks, strict xfail, no sleeps; `triage.md` classification of flakes |
| Vitest docs (vitest-dev/vitest `docs/guide/`: index, features, cli, mocking, coverage, snapshot, test-context, filtering) | The unit-test runner for JS/TS projects: Jest-compatible `expect`, `vi.fn/mock/spyOn`, fake timers, `v8` (default) or `istanbul` coverage with thresholds, snapshots, filtering, `.only` | MIT | Vendored (9 files). The JS/TS half of `unit.md`; coverage provider facts in `evidence.md` |
| Playwright docs (microsoft/playwright `docs/src/`: intro, writing-tests, best-practices, test-assertions, locators, test-retries, trace-viewer, test-snapshots, ci) | The browser E2E framework: locator priority (role, label, text, test id; CSS/XPath last), web-first auto-retrying assertions, isolation per test, retries as a CI-only tool with `trace: on-first-retry`, trace viewer, screenshot assertions, CI setup | Apache-2.0 | Vendored (10 files). `e2e.md` entirely; the retries/trace rule in `strategy.md` |
| Testcontainers Python (README + postgres module) | Throwaway real databases in Docker for integration tests (`PostgresContainer`, `get_connection_url()`) | Apache-2.0 | Already vendored by the backend department (pointer). `integration.md` "real dependencies" rules; Docker-present-else-SQLite fallback recorded in evidence |
| Schemathesis (README + checks reference) | Property-based API testing from the app's own OpenAPI; conformance checks the fleet's backend harness already runs through the pytest integration | MIT | Already vendored by the backend department (pointer). `integration.md` contract rules, including the two opinion checks the fleet deliberately does not run |
| Hypothesis docs (HypothesisWorks/hypothesis `hypothesis/docs/`: quickstart, usage, stateful, tutorial settings/flaky/replaying-failures/strategies, how-to suppress-healthchecks/custom-database, explanation test-case-count) | Property-based testing for Python: `@given` + strategies, `@settings` (max_examples, deadline, phases, database, derandomize), settings profiles, the failure database and `@example` for durable regressions, health checks and when to suppress one, stateful rule-based testing | Mozilla Public License 2.0 (file-level copyleft: the copied doc files stay MPL; our distillations are ours) | Vendored (13 files). `integration.md` property-testing rules; `strategy.md` determinism rules |
| Martin Fowler / Ham Vocke, "The Practical Test Pyramid" | The argument for many unit, some integration, few E2E tests; test behaviour not implementation; contract tests; delete duplicated high-level tests; test code is production code | Copyright, no licence displayed: **not vendorable** | `rubrics/vendor/fowler-test-pyramid/NOTES.md` (12-point summary in our own words); the "mix by risk" section of `strategy.md` |

What our fleet has today for QA: the harness is already the authority on tests. It runs `python -m pytest` itself in the
task's worktree after every attempt and records executed / passed / failed, who ran it and the output tail; since the
2026-10-07 defect it counts from the summary line or the progress glyphs, so a project's own `-q` cannot hide the result.
`test_writing` tasks may change files under `tests/` only; edits to the code under test are reverted and reported, so a
test task cannot "fix" the code to make its tests pass. The design department audits pages (three-viewport screenshots,
layout probe, token adherence, auditor); the backend department runs a static security scan, an OpenAPI export with
Spectral and a Schemathesis conformance run through the pytest integration. The board (Opus + GPT-6.1 Sol) must both
accept every attempt on that evidence, and a split goes to an experiment. What is missing is what makes testing a
discipline rather than a gate: no coverage measurement, no check that a new test can actually fail (a finished test task
was accepted today on a run that proved nothing about the tests' strength), no flaky-test policy (nothing stops a worker
from adding a retry or a sleep), no E2E layer for user journeys, no triage rubric when a run fails (the loop retries with
feedback but never classifies real vs flaky vs environment), and no per-criterion mapping from acceptance criteria to
named tests. The benchmark has no QA category; `test_writing` is a task class inside coding tasks.
