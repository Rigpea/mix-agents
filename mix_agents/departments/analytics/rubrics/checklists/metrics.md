## Metrics checklist (distilled from GrowthBook docs app/metrics, app/metrics/examples, statistics/aggregation, statistics/quantile, statistics/cuped, using/fundamentals, using/experimenting (MIT); PostHog docs product-analytics/insights, experiments/analyzing-results (MIT); Kohavi, Tang & Xu OEC and guardrails (notes); own rules marked [fleet])

Taxonomy (`docs/analytics/metrics.md`, one row per metric) [fleet]
- MUST define every metric with: id, plain-language meaning, type (proportion / mean / ratio / quantile / retention / funnel), numerator event and filter, denominator (unit or event), unit of analysis, conversion or lookback window, cap or winsorisation rule, direction (higher or lower is better), owner, and the events it reads from the event catalog [GrowthBook app/metrics].
- MUST classify each metric as goal (primary or secondary), guardrail (organisational: latency, error rate, revenue, unsubscribes, support tickets; trust: SRM, exposure rate, telemetry fidelity), or diagnostic [GrowthBook experiment-configuration; Kohavi guardrails].
- MUST keep one primary metric per experiment that reflects long-term value (an OEC), not the easiest one to move; a short-term proxy MUST state the long-term outcome it stands for and how that link was validated [Kohavi OEC; GrowthBook using/fundamentals].
- MUST NOT define a metric whose denominator or filter depends on the treatment (e.g. "revenue per user who saw the new page"), which biases the comparison [ExP analysis-stage SRM; GrowthBook experimentation-problems].

Unit and window
- MUST analyse at the randomisation unit; a per-event or per-session metric under user-level randomisation is a ratio metric with the unit as denominator (delta method / user-level aggregation), never a naive per-event average [GrowthBook statistics/aggregation; Kohavi unit mismatch].
- MUST set a conversion window tied to first exposure for one-off outcomes and a lookback window for habitual behaviour; the window length is in the charter [GrowthBook app/metrics].
- MUST cap or winsorise heavy-tailed metrics (revenue, counts) at a documented percentile and report the uncapped figure as a diagnostic [GrowthBook app/metrics "Capped Value"].
- SHOULD use quantile metrics for latency-type outcomes rather than means [GrowthBook statistics/quantile].

Variance and sensitivity
- SHOULD enable CUPED / regression adjustment with the pre-exposure value of the same metric when available; the pre-period is before exposure, never overlapping [GrowthBook statistics/cuped].
- MUST NOT add metrics after launch to the goal set; extra metrics after launch are diagnostic and reported as such [Kohavi multiple comparisons].

Guardrails
- MUST attach at least these guardrails to every experiment that touches a user-facing path: error rate, latency (p95) or page-load, and the product's revenue or retention proxy; plus the trust guardrails SRM and exposure rate [Kohavi; GrowthBook safe-rollouts].
- MUST define the breach rule per guardrail (e.g. statistically significant degradation at alpha 0.05 or any degradation beyond an absolute threshold) and the action (stop) in advance.

Dashboards and insights [PostHog insights]
- SHOULD build each reported metric as a saved insight/query with its definition visible; a number in a document MUST link to the query that produced it.
- MUST state the date range, filters and unit on every chart.

MATERIAL: metric without a written definition; treatment-dependent denominator or filter; unit of analysis different from the randomisation unit without the ratio/delta treatment; primary metric changed after launch; experiment without guardrails or without a breach rule. MINOR: missing cap on a bounded metric, missing owner, chart without a stated date range.
