## SRE audit checklist (the auditor applies telemetry.md, slo.md, alerting.md, dashboards.md and incidents.md to the changed files, the diff, the harness test run and any tool output it is given; sources as named in those files)

Report each finding as `path:line - <rule id or short rule> - one line` grouped by file; `✓ pass` for clean files; no preamble. Then the SLO/alerts block and the tests block.

Code (changed files)
- Instrumentation: a new HTTP route, outbound call, database access path, queue consumer or background job added without instrumentation (no span, no metric, no access-log line), or with custom middleware that breaks the FastAPI/httpx/SQLAlchemy instrumentations or strips `traceparent`.
- Correlation: a request handler, job or task that does not carry the request id (and the fleet's task/objective ids) into its logs, spans and downstream calls; a log statement without the structured fields (level, request_id, trace_id).
- Sensitive data: secrets, tokens, Authorization/Cookie headers, full bodies, passwords or personal data in a log statement, a span attribute, a metric label or an alert annotation.
- Metrics: a counter that can go down, a gauge used for a duration, a name without a prefix/unit/`_total`, a label with user ids, request ids, free text or full URLs (cardinality), `rate()` of a gauge in a rule.
- Health: missing or authenticated `/health` or `/ready`, readiness that does not check the database or required backing services, heavy work at import time, no graceful shutdown.
- Operations: outbound call without a timeout; retry of a non-idempotent call; unbounded queue under overload.

SLO / alerts block (when `docs/operations/slo.md`, alert rule files or dashboards changed)
- An SLO without an SLI definition and the exact query; a 100% target; an SLO on an internal component with no user journey; a burn-rate alert without a confirmation window or with unexplained thresholds; an error-budget statement without a policy.
- An alert rule without a runbook link, an action, a severity label or slack (`for:`/confirmation); an alert on a cause with no symptom alert above it; a page without a mitigation in the runbook.
- A dashboard without purpose/owner, with mixed units or high-cardinality breakdowns, or an SLO panel whose query differs from the SLO definition.
- An incident record or postmortem missing roles, timeline, impact, root causes or action-item owners; a rollback plan that rewrites history or runs a destructive migration without the recorded assessment.

Tests block (from the harness run): executed / passed / failed counts; instrumentation added without a test that asserts the span/metric/log field exists (e.g. a test client request producing a span with `http.route`, or a captured log record carrying `request_id`) is material; `executed=0` on a task that added routes or jobs is material unless the task was documentation only.

What counts as MATERIAL (the only findings that fail a verdict): any sensitive-data item; any new endpoint, job or outbound call without instrumentation or without request-id propagation; missing or authenticated health/readiness; an SLO without an SLI definition; a page-severity alert without a runbook/action/mitigation; a postmortem without owners; a rollback plan that violates GIT-012/GIT-016; a failing test on code this task wrote.

Everything else is MINOR: naming, dashboard layout, panel count, wording of annotations, a first-iteration error-budget note without a policy, "consider", "ensure", style. Never report code the task did not touch except where a new route or job is plainly missing instrumentation the task was asked to add.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
