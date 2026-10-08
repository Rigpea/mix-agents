## Performance audit checklist (the auditor applies method.md, budgets.md, load.md, profiling.md and frontend.md to the changed files, the diff, the harness test run and any benchmark/profile output the task produced; sources as named in those files)

Report each finding as `path:line - <rule id or short rule> - one line` grouped by file; `✓ pass` for clean files; no preamble. Then the measurements block and the tests block.

Measurements block
- Does the task's report contain a before and an after on the SAME workload and environment (commit, machine, data set, throttling preset, load profile)? Quote the numbers it gives. Missing baseline, missing environment record, or a single run with no spread = MATERIAL.
- Are percentiles reported (p50/p95/p99 for services; 75th-percentile Web Vitals or Lighthouse medians for pages), not only averages? Averages only = MATERIAL for a performance claim.
- Is the claimed improvement larger than the run-to-run spread? If the spread is unknown, the claim is unsupported = MATERIAL.
- Is every budget the task touched stated as a number with a tool that can fail it, and is the baseline recorded beside it? A budget without a check, or a check whose threshold was moved to pass = MATERIAL.

Code (changed files)
- Behaviour change without a pinning test: caching without an invalidation rule, batching/async that changes ordering or error semantics, removed validation "for speed" = MATERIAL.
- N+1 query patterns, unbounded result sets, missing pagination caps, synchronous blocking in async paths introduced by the change = MATERIAL (cross-check backend/database checklists).
- Load-test scripts: target host not owned/authorised, no thresholds, thresholds without `abortOnFail`-style guards, production target = MATERIAL; script not committed under `perf/` or run configuration not recorded = MATERIAL.
- Frontend: images/embeds without dimensions, render-blocking additions in `<head>`, new third-party scripts in the critical path, long synchronous work on interaction handlers = MATERIAL when the task is a performance task, MINOR otherwise.
- Profiles/benchmarks referenced but not attached to the evidence = MINOR; wording, naming, report formatting = MINOR.

Tests block (from the harness run)
- executed / passed / failed; a failed test on code the task touched is MATERIAL; a performance task that removed or weakened tests is MATERIAL.

What counts as MATERIAL (the only findings that fail a verdict): an improvement claim without before/after numbers on the same workload; a missing environment record; an optimisation that changes behaviour without tests; a load test against a non-owned or production target or without thresholds; a budget regression or a budget without a check; a moved threshold. Everything else is MINOR.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
