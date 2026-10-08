## Alerting checklist (distilled from Prometheus "Alerting", "Recording rules", "Metric and label naming" (Apache-2.0, vendored at 605cf81f); Grafana alerting fundamentals (summarised in our own words, see vendor/grafana-docs/NOTES.md); SRE Workbook burn-rate ideas (see slo.md). Fleet-only rules are marked [fleet].)

What to alert on
- MUST alert on symptoms users feel (high latency, user-visible errors, data late enough to hurt, batch not succeeded recently enough), as high in the stack as possible; causes belong on consoles and dashboards, not in pages.
- Page on latency at one point in the stack only; page on user-visible errors only; lower-level errors that do not surface to users are not pages unless they are severe for another reason (money, data).
- Separate request classes only when their characteristics differ or a low-traffic class would be drowned by a high-traffic one.
- Batch jobs: page when the job has not succeeded recently enough to matter, with a threshold of at least two full runs (a job every 4 h taking 1 h gets a 10 h threshold); if a single failed run is unacceptable, run it more often instead of paging per failure.
- Capacity: alert when a resource is close enough to its limit that a human must act before users are affected; this is a ticket unless the trend is steep.
- Metamonitoring: an alert that proves the monitoring path itself works (blackbox end to end) beats individual alerts on each monitoring component.

Every alert has
- MUST: a name in CamelCase that says what is wrong (`HighRequestLatency`, `OrderPipelineStale`), a severity label, a summary and a description annotation, a runbook link, and a stated action; an alert with "nothing to do" is deleted, not acknowledged forever.
- MUST: slack for blips (`for:` duration or a confirmation window) and a threshold tied to the SLO's burn rate where an SLO exists; raw thresholds only where no SLO applies (capacity, batch freshness).
- SHOULD: labels that route it (service, team, environment) and annotations that tell the responder where to look (dashboard URL, affected journey).

Severity levels [fleet]
- `page`: a user-visible journey is failing or burning budget fast (14.4x/1 h or 6x/6 h); wakes someone up; must have a mitigation in the runbook.
- `ticket`: slow burn (1x/3 d), capacity, stale batch, dependency degradation without user impact yet; handled in business hours.
- `info`: recorded, not routed; used for dashboards and postmortems.

Rules and naming
- Recording rules carry the aggregation level in the name (`level:metric:operations`, e.g. `job:http_requests_total:rate5m`); alert rules use the recorded series; both are version-controlled next to the service and linted (`promtool check rules` when available).
- Metric names used in rules follow the naming practices (prefix, base unit, `_total`); never `rate()` a gauge; histograms for latency so percentiles and SLI ratios come from the same series.

Noise control
- Group alerts by service and environment; inhibit lower-level alerts when a higher-level symptom alert fires; use silences with an expiry and an owner for known work, never open-ended.
- Review the alert log monthly [fleet]: any alert that fired without an action taken is rewritten or removed.

Reviewer quick scan (MATERIAL unless noted): alert without runbook link or action; alert on a cause with no symptom alert above it; page severity without a mitigation; threshold alert where an SLO exists; `rate()` of a gauge; alert name that does not say what is wrong (minor); missing `for:` or confirmation window on a page.
