# Google SRE Workbook, chapters "Implementing SLOs" and "Alerting on SLOs" — read, not vendored

- URLs: https://sre.google/workbook/implementing-slos/ and https://sre.google/workbook/alerting-on-slos/ (read 2026-10-07).
- Licence: Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0), as stated on the
  site. NoDerivatives and NonCommercial forbid copying or adapting the text into this repository. What follows is a summary
  of the ideas in our own words; the chapters themselves are the reference.

Summary (our words):
1. An SLI is a ratio: good events over valid events (successful requests / all requests, requests under a latency bound / all).
2. Write the SLI specification (what users care about) separately from the SLI implementation (how it is measured); several
   implementations can serve one specification with different cost, coverage and fidelity.
3. An SLO is a target for the SLI over a window; the error budget is the complement (1 - SLO) over that window.
4. Do not aim at 100%: each extra nine costs far more than the one before and users stop noticing; the budget exists to be spent
   on change.
5. Start from measured current performance, round to defensible numbers, get product, development and operations to agree,
   and write down why the target was chosen.
6. Prefer rolling windows in whole weeks (weekends are consistent); four weeks is a sound default for decisions, shorter
   windows for tactical reactions.
7. Use budget consumption to size incidents and to rank reliability work against features; when the budget is exhausted an
   agreed policy applies (feature freeze, reliability focus) rather than a negotiation.
8. Review SLOs periodically; targets, measurement points and the policy mature with the service.
9. Alerting on a raw error rate over a short window is fast but imprecise (pages for events that never threaten the budget);
   long windows improve precision but reset slowly; a duration condition has poor recall and detection time.
10. Burn rate (how fast the budget is being consumed relative to the SLO) is the right alert variable: 1x spends the budget
    exactly over the window, 14.4x spends 2% of a 30-day budget in an hour.
11. Multiple burn rates with multiple windows (for example 14.4x over 1 h, 6x over 6 h, 1x over 3 days) give good precision and
    recall and match urgency to severity; a short confirmation window (5 min within 1 h, 30 min within 6 h) fixes reset time.
12. Low-traffic services need synthetic traffic, aggregation across services, or adjusted targets, because one failure moves the
    ratio too much; very high targets (99.999%) must be met by design, not by paging.
13. Standardise the alert configuration across services with a few request-class buckets instead of bespoke rules.

How the department uses it: the operations checklist asks every service objective for at least one SLI/SLO statement, an
error-budget note in the ADR, and burn-rate-style alert thresholds when alerting is in scope.
