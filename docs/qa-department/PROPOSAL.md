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

## 1. Same shape as the other departments

The QA department is a YAML-defined pack (`mix_agents/departments/qa/department.yaml`): roles, plan rules, checklists appended to the role prompts, vendored sources pinned in `VENDORED.yaml`, evidence collected by the generic checks collector. The board plans and evaluates it exactly as for engineering and backend; disputes are settled by experiment.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the QA plan rules and `strategy.md`; evaluate every task against the checks evidence |
| technical_ceo + codex_chair | Claude Code / Codex | plan arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, in the task worktree | writes tests, fixtures and data builders, runs them, fixes flakiness; task class `qa_testing` |
| coding_worker, debug_worker, senior_engineer | as in engineering | small isolated pieces; diagnosing a failing test; genuinely hard pieces |
| qa.auditor | `dept.auditor` capability (OpenRouter, text only) | applies `audit.md` to the diff of tests and the code they cover; VERDICT PASS/FAIL |

Plan rules in one paragraph: a QA objective turns requirements into reproducible proofs. Every acceptance criterion maps to at least one named test; the layer is chosen by risk (unit for logic, integration with a real database or the ASGI interface across boundaries, Playwright only for real user journeys); no "run the suite" or "review" tasks because the harness runs pytest and the QA checks itself; tests must fail for the right reason first; no retry-until-green. Minimum 16 rounds and a $0.50 task cap.

The worker preface tells the builder to read the testing checklists first, map each criterion to a test by name, write the failing test first, keep tests deterministic (no sleeps, no network, no shared mutable state), run the whole suite before finishing and report the exact command and counts.

## 2. What proves a QA task done (evidence the harness collects)

1. **pytest**, run by the harness in the worktree (executed / passed / failed, output tail).
2. **Configured tools** from `department.yaml`:

| Tool | Command | Condition | Material? |
|---|---|---|---|
| qa-checks | `python -m mix_agents.departments.qa.checks .` | always | yes, non-zero exit |
| coverage | `python -m pytest --cov=. --cov-report=term-missing:skip-covered --cov-fail-under=0` | only when `pyproject.toml` exists | advisory (recorded, never blocks), 240 s timeout |

A tool whose program is not installed is recorded as `skipped` with the reason; it never fails a task.

3. **QA mechanical rules** (`qa/checks.py`, each finding `file:line`, exit 1 = MATERIAL): QA-SLEEP (`time.sleep` or a non-trivial `asyncio.sleep` in a test), QA-SKIP (`@pytest.mark.skip`/`xfail`, `pytest.skip()`/`xfail()`), QA-TRUE (`assert True` / `assert 1`), QA-NOASSERT (test function with no assert and no `pytest.raises`), QA-RETRY (a `for ... in range(n>=2)` loop wrapping a try/except around an assertion).
4. **The auditor** reads the numbered changed files, the test run and the tool results together with `audit.md`. A PASS from the auditor with a material mechanical finding becomes FAIL; when the auditor returns nothing usable the verdict is mechanical-only (FAIL if any material finding, PASS otherwise). The report lands in `state/local/qa_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources (VENDORED.yaml) | Licence handling |
|---|---|---|
| `strategy.md` | Fowler/Vocke "The Practical Test Pyramid" (notes only), pytest `explanation/flaky.rst` + `how-to/skipping.rst`, Playwright `best-practices` + `test-retries`, the harness rules | pyramid article has no licence: notes only; pytest MIT and Playwright Apache-2.0 vendored |
| `unit.md` | pytest how-to pages (fixtures, parametrize, assert, mark, monkeypatch, tmp_path, usage); Vitest guide (features, mocking, coverage, filtering) | MIT, vendored under `rubrics/vendor/pytest` and `vitest` |
| `integration.md` | testcontainers-python and Schemathesis (pointers to the backend department's copies), Hypothesis tutorials | MPL-2.0 Hypothesis docs vendored; pointers for the rest |
| `e2e.md` | Playwright `best-practices`, `locators`, `test-assertions`, `test-retries`, `trace-viewer`, `test-snapshots`, `ci` | Apache-2.0, vendored |
| `triage.md` | pytest `flaky.rst`, Playwright `trace-viewer`, Superpowers systematic debugging as distilled in backend `testing.md` | as above |
| `evidence.md` | the harness contract (`tools/worker_tools.collect_evidence`, backend `audit.py`), pytest `usage`, Vitest `coverage` | fleet rules plus MIT docs |
| `audit.md` | the six files above | the auditor's instruction; MATERIAL/MINOR split; verdict line |

## 4. Measurement

One hidden-test benchmark task: `config/bench_tasks/qa_duration_tests.yaml` (category `qa`, task class `qa_testing`, capability `codex_builder`, scoring `hidden_tests`, 16 rounds / 40 direct turns). The builder must write `tests/test_dur.py` for a `parse_duration` function with six acceptance criteria mapped to named tests, parametrize, `pytest.raises(match=)`, one Hypothesis property test, and both the suite and the QA checks clean. Run:

```
uv run python scripts/fleet.py bench --suite depts1 --categories qa --arms fleet
```

Live run pending tonight; results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

Built 2026-10-07 and committed in the wave 1-2 commit. Unit tests cover the pack loading, the five QA rules and the generic checks collector. Deliberately not done: mutation testing (no tool installed, only the coverage advisory), Playwright is documented but not installed as a harness tool, the Fowler article is notes only, and the integration checklist points at the backend department's testcontainers and Schemathesis copies rather than vendoring them twice.
