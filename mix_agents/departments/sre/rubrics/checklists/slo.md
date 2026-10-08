## SLI / SLO / error-budget checklist (distilled in our own words from the Google SRE Workbook chapters "Implementing SLOs" and "Alerting on SLOs" (CC BY-NC-ND 4.0: summarised, not vendored; notes in the backend department's vendor/sre-workbook/NOTES.md); the fleet's rules are marked [fleet])

Which journeys get an SLO
- MUST define SLOs only for user-meaningful journeys (log in, place an order, load the dashboard, deliver a notification), one journey at a time; internal components inherit from the journeys that use them. Health probes, admin endpoints and batch internals never carry an SLO of their own.
- A new service objective MUST name at least one journey, its SLI, its SLO and its error budget in `docs/operations/slo.md` (or the ADR that introduces the service) before it is considered done [fleet].

SLIs
- An SLI is a ratio of good events to valid events, measured as close to the user as possible (load balancer or server access logs, not inside the handler). For request/response services: availability = non-5xx responses / all responses; latency = responses under a threshold / all responses, with one or two thresholds per endpoint class (for example 300 ms and 1 s); for pipelines: freshness and correctness ratios; for batch: completed-on-time / scheduled.
- Write the SLI specification (what users care about) separately from the SLI implementation (which metric, which query, which exclusions); state what is excluded (health probes, synthetic traffic, known bad clients) and why.
- The `http.server.request.duration` histogram with `http.route` and `http.response.status_code` labels is enough for both availability and latency SLIs; the query MUST be recorded next to the SLO.

SLOs and windows
- A target is a number below 100% chosen from measured current performance, rounded down to something defensible, agreed with the product owner, with the reason written down; "99.99%" without a design that can deliver it is a wish, not an SLO.
- Windows are rolling and in whole weeks (28 days is the default for decisions; shorter windows for tactical reaction); the window and the target are stated together ("99.9% of requests under 1 s over 28 days").
- Error budget = 1 - SLO over the window (99.9% over 28 days is about 40 minutes of unavailability or 0.1% of requests); size incidents by the budget they consumed, and rank reliability work against features by budget remaining.

Error-budget policy
- MUST write the policy before the budget is needed: what happens when it is exhausted (feature freeze, reliability focus, who decides exceptions), who owns the decision, how long the freeze lasts; the policy is a document, not a negotiation during an incident.
- Low-traffic services: use synthetic traffic, aggregate across services, or adjust targets and windows, because one failure moves the ratio too much; do not page on a handful of requests.

Alerting on SLOs (burn rate)
- MUST alert on burn rate (how fast the budget is being spent relative to the SLO), not on raw error-rate thresholds; burn rate 1 spends the whole budget exactly at the end of the window.
- SHOULD use multiple burn rates with multiple windows and a short confirmation window; the Workbook's example configuration for a 30-day SLO is the department's default: page at 14.4x over 1 h (5 min confirmation, 2% of budget), page at 6x over 6 h (30 min confirmation, 5%), ticket at 1x over 3 days (6 h confirmation, 10%). Different numbers MUST be justified in `slo.md`.
- Evaluate every alert by precision (few false pages), recall (misses no significant burn), detection time and reset time; a rule that fails one of the four is reworked, not silenced.
- Standardise: a few request-class buckets with shared rules instead of bespoke thresholds per endpoint.

Review
- SLOs, measurement points and the policy are reviewed on a schedule (quarterly) and after any incident that consumed a large share of the budget; the review notes what changed and why.

Reviewer quick scan (MATERIAL unless noted): an SLO without an SLI definition and query; a target of 100%; an SLO on a component nobody uses directly; a burn-rate alert without a confirmation window; an error-budget note without a policy (minor on a first iteration, material thereafter).
