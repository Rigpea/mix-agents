## Dashboards checklist (Grafana "Dashboard best practices" summarised in our own words, see vendor/grafana-docs/NOTES.md; Prometheus "Consoles and dashboards" and "Instrumentation" (Apache-2.0, vendored). Fleet-only rules are marked [fleet].)

Before the first panel
- MUST write the monitoring strategy first: the service's purpose, the journeys that matter, the signals that say it is healthy, who reads the dashboard and in which situation (on-call at 3 am, product review, capacity planning).
- One dashboard answers one question or tells one story; a dashboard without a stated purpose (in its description) is removed.

Structure
- MUST organise dashboards hierarchically: an overview per service with the RED signals of its journeys (rate, errors, duration), drill-down links to component dashboards, then to instance or resource dashboards using USE (utilisation, saturation, errors) for resources.
- Keep the top row to what the on-call needs first: current SLI vs SLO, error-budget remaining, active alerts; details below.
- Prefer five or fewer panels per row and about ten per dashboard; a reader should understand each panel without explanation; use text panels and panel descriptions for the context that is not obvious.

Consistency
- MUST use consistent, normalised units across panels and dashboards (percent for utilisation, seconds for durations, bytes for sizes; base units as in the metric names) and consistent colours for the same meaning; axes start at zero for rates and counts.
- MUST template with variables (environment, service, instance, route) instead of copying dashboards per environment; duplication is sprawl.
- Name dashboards meaningfully (`<service> overview`, `<service> HTTP`, `<service> database`); record the owner (team) as a tag; prefix temporary ones with `TMP` and delete them within a sprint [fleet].

Queries
- Use recording rules for anything expensive or repeated (`job:http_requests_total:rate5m`); histogram quantiles from `histogram_quantile()` over the request-duration histogram, never from per-instance summaries averaged together.
- Show SLI ratios as the same query the SLO uses (one source of truth), with the SLO target drawn as a threshold line.
- Avoid per-user, per-request or free-text label breakdowns (cardinality); show "top N routes by error rate" rather than every route.

Maintenance
- Dashboards live in version control as JSON (provisioned), reviewed like code; manual edits in the UI are exported back or discarded [fleet].
- Review quarterly: remove unused dashboards, merge duplicates, fix broken panels; every alert's runbook links to the dashboard that shows its symptom.

Reviewer quick scan (MATERIAL unless noted): a dashboard with no purpose or owner; mixed units on one axis; per-request or per-user label breakdowns; an SLO panel whose query differs from the SLO definition; hard-coded environment or instance where a variable belongs (minor); more than ~15 panels on one dashboard (minor).
