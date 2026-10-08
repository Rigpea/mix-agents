## Test evidence checklist (the fleet's harness contract, plus what the QA department adds; sources: the harness code `tools/worker_tools.collect_evidence`, backend `audit.py`, pytest `how-to/usage` (MIT), Vitest `coverage` (MIT))

What the harness already records for every attempt (authoritative; the worker's summary is not evidence)
- `tests_executed`, `tests_passed`, `tests_failed`, `tests_run_by` (`harness` when we ran pytest ourselves; `agent` only when the worker ran it and we could not; `none`), `test_output` tail (2000 chars), `files_changed`, `diff`.
- Counts come from pytest's summary line, or from the progress glyphs when a project's `-q` plus ours hides the summary (measured defect, fixed 2026-10-07).
- Backend tasks add: static security scan, OpenAPI export + Spectral, Schemathesis conformance run, ADR check, auditor verdict. Design tasks add: screenshots at three viewports, layout probe, token adherence, auditor verdict.

What QA adds (the department's evidence kind)
- Coverage summary when `pytest-cov` / `coverage` is available: `coverage run -m pytest` + `coverage report --format=total` (or `--cov` with `--cov-report=term-missing:skip-covered`); report the total and the changed files' coverage; absence is recorded (`coverage: unavailable`), never faked. A drop in coverage of changed files is MINOR unless the task's criteria set a threshold.
- Mutation-lite: for a task that adds tests, the harness verifies the tests can fail: it reverts the task's non-test changes (or the named module) in a scratch copy and re-runs the new tests; tests that still pass are reported as `cannot_fail` (MATERIAL). (Superpowers: "if you didn't watch the test fail, you don't know if it tests the right thing".)
- Per-criterion mapping: `criterion -> test_file::test_name` from the task summary, checked against the collected test ids (`pytest --collect-only -q`); a criterion without a mapped, existing test is MATERIAL.
- Flaky signal: the new tests are run twice; a result that differs between runs is `flaky` (MATERIAL until triaged).
- Collection errors (`ImportError`, syntax) count as failures and are reported verbatim.

Evidence record fields (as written to the audit report under `state/local/qa_evidence/<objective>/<task>/attempt-N/`)
- command, exit code, timestamp, counts, coverage total, changed-file coverage, cannot_fail list, flaky list, criterion map, auditor verdict with material/minor counts.

Rules
- MUST NOT report "tests pass" without the run's exit code and counts in the record.
- MUST keep the evidence outside the worktree (never committed to the branch).
