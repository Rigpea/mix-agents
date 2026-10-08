## QA audit checklist (the auditor applies strategy.md, unit.md, integration.md, e2e.md, triage.md and evidence.md to the changed files, the diff and the harness run; sources as named in those files)

Report each finding as `path:line - <rule> - one line`, grouped by file; `✓ pass` for clean files; no preamble. Then the run block.

Code and tests (changed files)
- New behaviour without a test: a function, route, branch or error path added or changed with no test that exercises it. MATERIAL.
- A test that cannot fail: asserts a constant, asserts on a mock's own return value, has no assertion, or the mutation-lite check shows it passes with the implementation reverted. MATERIAL.
- Flakiness hidden: `time.sleep` used to wait, a retry decorator or rerun plugin added, `waitForTimeout`, a loosened float/timing assertion without `approx`. MATERIAL.
- Gate bypass: `skip`/`xfail` (non-strict) or `.only` added in the same change that was meant to fix a failure; an assertion deleted or weakened without a reason in the commit body. MATERIAL.
- Implementation-detail assertions: tests on private methods, call counts of internal collaborators, or exact log strings the task did not ask for. MATERIAL when they are the only tests; MINOR otherwise.
- Acceptance criterion without a test: a criterion in the task with no mapped `test_file::test_name`. MATERIAL.
- Shared mutable state between tests, order dependence, writes outside `tmp_path`, tests hitting real network/production. MATERIAL.
- Over-mocking (the unit under test's own logic mocked), giant fixtures, copy-pasted variants that should be parametrised, unregistered marks, missing reasons on skips. MINOR.

Run block (from the harness evidence, authoritative)
- executed / passed / failed and `tests_run_by`; a failed test on code this task wrote is MATERIAL; `executed=0` on a task that added behaviour is MATERIAL unless the task was documentation only.
- coverage total and changed-file coverage when available; `cannot_fail` and `flaky` lists; criterion map completeness.
- Collection errors are failures.

What counts as MATERIAL (fails the verdict): any item marked MATERIAL above. Everything else is MINOR. Never report code the task did not touch except where a changed test now contradicts it.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
