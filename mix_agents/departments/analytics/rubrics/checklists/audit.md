## Analytics audit checklist (the auditor applies events.md, experiments.md, metrics.md, analysis.md and privacy.md to the changed files, the artefacts (`docs/analytics/event-catalog.md`, `docs/analytics/metrics.md`, `docs/analytics/data-qa.md`, `docs/analytics/experiments/<key>.md`, read-outs) and the harness check output (SRM check, data-QA smoke test); sources as named in those files)

Report each finding as `path:line - <rule> - one line` grouped by file; `✓ pass` for clean files; no preamble. Then the harness block.

Instrumentation (code and catalog)
- Every tracking call matches a catalog row (name, properties, trigger); naming `category:object_action`, snake_case, present-tense verb; identity key stable and opaque; identify at login only; exposure logged at assignment, once per unit, both arms; money/status events server-side; no PII, secret, token or free text in properties; no treatment-dependent filtering, redirect or dedup key that can lose one arm.

Experiment charter
- Exists before launch (file date or commit before the flag change); hypothesis with direction and MDE; one primary metric; guardrails with breach rules; unit, hashing attribute, split, eligibility; sample size, duration (at least one full week), 80% power; engine declared; segments declared; concurrent experiments listed; stop rules; outcome section present (empty until read-out).

Metrics
- Every metric used has a definition row (type, numerator, denominator, unit, window, cap, direction, class); unit of analysis equals the randomisation unit or the ratio/delta treatment is applied; no treatment-dependent denominator; goal set unchanged after launch.

Read-out
- First line: exposures per arm, configured split, SRM p-value; no metric shown while SRM p < 0.001 or unexplained; duration and sample size met or the read-out says "underpowered"; primary metric read as registered with interval; correction applied across goal metrics; segments and dates match the charter; exploratory cuts labelled; outcome is exactly SHIP / DO NOT SHIP / INCONCLUSIVE with a decision maker; every number links to a query; large or surprising effects re-checked (Twyman).

Privacy
- Anonymous until consent where required; opt-out honoured; property classification present; retention and deletion path stated; no admin key in client code.

Harness block (from the check output): `srm_check` result (p-value, counts, verdict) when the task includes an experiment read-out or a mock dataset; data-QA smoke test executed / passed / failed; a failing SRM check that the read-out ignores is material; `executed=0` on a task that added events is material unless the task was documentation only.

What counts as MATERIAL (the only findings that fail a verdict): a confident SHIP or DO NOT SHIP on an experiment with an open or undiagnosed SRM; a metric read-out with no SRM line; underpowered or short run reported as a result; interim fixed-horizon p-value or post-hoc segment/date/metric selection used as evidence; no charter or charter after launch; no single primary metric; primary metric, engine or split changed after launch; one-sided ramp or mid-run re-targeting without re-randomisation; metric with a treatment-dependent denominator; unit mismatch without correction; event not in the catalog; identity key wrong or email-based; exposure logged after render or for one arm; PII, sensitive category or secret in a property; identified capture before consent where required; no deletion path; outcome missing or not one of the three.

Everything else is MINOR: naming style on internal events, missing owner or volume columns, missing secondary metrics, missing per-day plot or absolute baseline, chart without a date range, charter sections thin but present, "consider" and "ensure" remarks. Never report code the task did not touch except where the task's change makes it wrong (a new event that reuses an existing name with a different meaning). Never count the same defect twice across files. Never infer an SRM result or a test result the harness did not report. VERDICT: FAIL only when material >= 1.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
