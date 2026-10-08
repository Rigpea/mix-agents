# Observability & SRE department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five references from the owner's catalog (D10), read on 2026-10-07. Every licence was read from the repository's LICENSE
file or the page; every vendored copy is pinned to the commit read that day in `mix_agents/departments/sre/VENDORED.yaml`
and sits under `rubrics/vendor/<name>/` with its LICENSE and a SOURCE.txt. Two sources could not be copied (a NoDerivatives
licence; an AGPL repository with no separate docs licence) and have a `NOTES.md` with a summary in our own words. Pages the
backend department already vendored are referenced, not duplicated (`rubrics/vendor/pointers/SOURCE.txt`). Our distillations
live in `rubrics/checklists/`.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| Google SRE Workbook, "Implementing SLOs" and "Alerting on SLOs" (sre.google/workbook) | The reference on SLIs as good/valid ratios, SLO targets and windows, error budgets and the policy that spends them, and burn-rate alerting with multiple windows (14.4x/1 h, 6x/6 h, 1x/3 d as the worked example) | **CC BY-NC-ND 4.0: not vendorable** | Summarised in our own words in the backend department's `vendor/sre-workbook/NOTES.md`; becomes `checklists/slo.md` (which journeys get SLOs, SLI spec vs implementation, windows, policy, burn-rate alerts, precision/recall/detection/reset) |
| Google SRE Workbook, "Incident Response" | Incident Command: declare early, three roles (incident commander, operations lead, communications lead), explicit handoffs, mitigate before diagnosing, fixed communication cadence, drills, blameless postmortems; four case studies | **CC BY-NC-ND 4.0: not vendorable** | Summarised in `vendor/sre-workbook/NOTES.md`; becomes `checklists/incidents.md` (declaration criteria, roles, mitigation-first with the fleet's git/migration rules, 30-minute cadence, postmortem fields with owners, drills) |
| OpenTelemetry Semantic Conventions (open-telemetry/semantic-conventions `docs/`: general trace + attributes, HTTP spans/metrics/exceptions, database spans/exceptions, exceptions on logs; commit 68e89181) | The shared vocabulary for spans, metrics and logs: span names `{method} {route}`, required/recommended/opt-in attributes with stability levels, the `http.server.request.duration` histogram and its buckets, database span attributes, exception events | Apache-2.0 | Vendored (13 pages, 450 KB with the rest). The attribute names and span-naming rules in `checklists/telemetry.md` are taken verbatim as rules; messaging spans and database metrics (100+ KB each) are read at the pinned commit when needed |
| OpenTelemetry Python docs (opentelemetry.io `content/en/docs/languages/python/`: exporters, propagation, distro, cookbook; signals/baggage; commit 1338cb24, the same as the backend copy) | How to configure exporters (OTLP gRPC 4317 / HTTP 4318, console for debugging), propagate W3C context, use the distro and bootstrap, custom spans and metrics in code | CC BY 4.0 (content), Apache-2.0 (code) | Vendored (5 pages + LICENSE-CODE); getting-started, instrumentation, libraries and the signals pages are pointers to the backend copy. Becomes the packages/configuration section of `checklists/telemetry.md` |
| Prometheus "Best practices" (prometheus/docs `docs/practices/`: alerting, naming, instrumentation, histograms, rules, consoles; commit 605cf81f) | Alert on symptoms as high in the stack as possible, few alerts, every page actionable; metric naming (prefix, base units, `_total`), counter vs gauge, histogram vs summary, label cardinality (under 10, review over 100); recording-rule naming; console design | Apache-2.0 | Vendored (6 pages). Becomes `checklists/alerting.md` (what to alert on, batch/capacity/metamonitoring rules, naming), the metrics section of `telemetry.md`, and the query rules in `dashboards.md` |
| Grafana docs (grafana/grafana `docs/sources/dashboards/build-dashboards/best-practices/` and `alerting/fundamentals/`; commit b6bf67fc) | Dashboard practice: strategy first, one purpose per dashboard, hierarchy with drill-downs, USE/RED, consistent units, template variables, ownership and naming, remove sprawl; alert rule anatomy (query, condition, pending period, labels, annotations, notification policies, silences) | **grafana/grafana is AGPL-3.0; no separate docs licence found on the page or in `docs/`: not vendorable** | Summarised in `vendor/grafana-docs/NOTES.md`; becomes `checklists/dashboards.md` and the annotation/runbook and silence rules in `alerting.md` |

Where sources differ: Prometheus naming puts the unit and type in the metric name (`http_request_duration_seconds`), while
OpenTelemetry's conventions keep units out of the name (`http.server.request.duration` with a unit field). The department
follows the OpenTelemetry names for instrumentation (the SDK and the exporter translate them for Prometheus, appending the
unit) and the Prometheus rules for any metric a service defines directly for a Prometheus client. Both agree on base units,
counters that only go up, histograms for durations and low-cardinality labels.

What our fleet has today for SRE: the backend department's `operations.md` checklist already carries the health/readiness,
timeout/retry, structured-logging and OpenTelemetry package rules, the HTTP span conventions and a one-paragraph SLO/burn-rate
rule, and its pattern vocabulary names `ops/health-readiness`, `ops/otel-instrumentation` and `ops/structured-logging` as
building blocks a planner can assign; its harness audits code against them. The fleet itself records every model call,
worker run, board decision, dispute and git operation in SQLite under `state/local/` (executions with latency, tokens, cost,
verdicts; activities; lessons; board decisions; disputes; git audit) and shows them on the command-center dashboard and the
report page, with usage limits and reset times read from the providers, never estimated. What is missing is the SRE
discipline on top of the instrumentation: no SLO artefact exists for any service the fleet builds (no SLI definitions, no
error-budget policy), no alert rules or burn-rate configuration are produced or checked, no dashboard definitions are
version-controlled, no incident record or postmortem template exists for the fleet or its products, and the harness has no
evidence that instrumentation actually emits a span or a log field (a test that asserts `http.route` on a captured span, or
`request_id` on a captured log record). The checklists in this department turn those gaps into rules the auditor can apply
and the planner can assign.
