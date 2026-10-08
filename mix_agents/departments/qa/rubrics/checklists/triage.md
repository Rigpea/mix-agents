## Failure triage checklist (distilled from pytest `explanation/flaky.rst` (MIT), Playwright `trace-viewer` (Apache-2.0), Superpowers systematic-debugging as already distilled in backend `testing.md`; the fleet's evidence rules)

Order of work on any failing test
1. MUST reproduce before touching anything: run the exact failing test alone (`python -m pytest -q path::test_name -p no:cacheprovider`), then with the suite; note whether it fails alone, only in the suite (order/state leak), or only sometimes (flaky).
2. MUST read the whole failure output: assertion introspection, the last log lines, the traceback's first frame in project code.
3. MUST classify, with the evidence that justifies the class:
   - `real`: the code does not meet the criterion (the test is right) -> fix the code; the test stays.
   - `wrong-test`: the test asserts something the task did not ask or an implementation detail -> fix the test, say so in the commit body.
   - `flaky`: fails intermittently on unchanged code -> find the root cause class (shared state, time, concurrency, external resource, overly strict float/timing assertion) [flaky.rst]; quarantine with a ticket if not fixable in the task.
   - `environment`: missing dependency, port in use, Docker absent, network -> fix the environment or record the skip reason; never a pass.
4. MUST produce a minimal reproduction: the smallest input or sequence that still fails, ideally as a new test (regression) or an `@example` for Hypothesis.
5. MUST name an owner (the task that introduced it, or the module owner) and the next action.
6. MUST NOT: add retries, loosen the assertion without a reason, mark `skip`/`xfail` to get green, or re-run until it passes.

Evidence record (what the fleet stores for every run; triage adds the classification)
- command, working directory, environment facts (python/node version, Docker yes/no), exit code, timestamp, output tail, counts (executed/passed/failed), run by `harness`.
- classification (`real` | `wrong-test` | `flaky` | `environment`), root-cause note, minimal repro, owner, action, links to the trace/screenshots for E2E.

Signals of a bad triage (MATERIAL in audit.md)
- "passes locally" without the harness run; "intermittent, ignoring"; a retry decorator; an assertion deleted; a skip added in the same change that was meant to fix the failure.
