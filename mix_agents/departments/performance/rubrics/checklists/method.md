## Performance method checklist (distilled from the k6 testing guides and thresholds docs (notes), Lighthouse `docs/variability.md` (Apache-2.0), web.dev Web Vitals (CC BY 4.0), py-spy README (MIT); fleet-only rules marked [fleet])

Measure before you change anything
- MUST establish a baseline on the same workload before any optimisation: the metric, its percentiles, the environment, the commit; an improvement claim without a baseline is not evidence [fleet; Lighthouse variability "aggregate values ... instead of single test results"].
- MUST record the environment with every measurement: machine/CPU, memory, OS, Python/Node version, database and its size, network conditions or throttling preset, concurrent load, date/time and the commit SHA [Lighthouse variability: client hardware, resource contention and web-server load are named variance sources].
- MUST state the traffic profile: open model (arrivals per second) or closed model (N virtual users), ramp-up / plateau / ramp-down, think time; "100 users" means nothing without it [k6 open vs closed].
- MUST report p50, p95 and p99 (p99 only when the sample is large enough to make it meaningful), never only averages; error rate and throughput next to latency [k6 summary metrics; web.dev measures at the 75th percentile for user-facing vitals].
- MUST warm up (JIT, caches, connection pools) and discard the warm-up window; MUST run at least 3 times and report the median plus the spread, or run long enough that the plateau is stable [Lighthouse: "median of 5 runs is twice as stable as 1 run"].
- SHOULD call a difference real only when it exceeds the run-to-run spread on the same workload; otherwise report "no measurable change" [Lighthouse variability].
- MUST keep the comparison fair: same workload, same data set, same environment, same code except the change under test [fleet].

Safety and authorisation
- MUST NOT load-test any target the owner does not control or has not explicitly authorised; the target host and the authorisation note go in the test plan [fleet; the harness has no outbound load tools and never will by default].
- MUST stop at the authorised limits (VUs, rate, duration) and MUST set `abortOnFail` style guards so a failing threshold ends the run instead of hammering a struggling system [k6 thresholds `abortOnFail`].
- MUST run load tests against a disposable or staging environment with production-like data shape, never production, unless the owner approves a specific window [fleet].
- MUST NOT optimise by changing behaviour: every optimisation ships with the existing tests green and, where behaviour could differ (caching, batching, async), a test that pins the behaviour [fleet].

Prioritisation
- MUST pick the next bottleneck by measured impact on the user-facing metric (profile first), not by code aesthetics; a 2 % win on the hot path beats a 50 % win on a cold one [fleet; py-spy exists to find where time goes].
- SHOULD write the budget before the optimisation (see budgets.md) so "done" is a number, not a feeling.
