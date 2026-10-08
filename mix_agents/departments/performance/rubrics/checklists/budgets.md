## Performance budgets checklist (distilled from web.dev Web Vitals (CC BY 4.0), k6 thresholds (notes), Lighthouse scoring and variability (Apache-2.0); fleet-only rules marked [fleet])

What a budget is
- A budget is a number with a unit, a percentile, a workload and an environment, checked by a tool that can fail: e.g. "GET /items p95 < 200 ms at 50 virtual users, SQLite, Apple M-series, warm" [fleet].
- MUST exist for every user-facing endpoint or page the objective touches; MUST be stated in the PRD/architecture NFRs when the product department produced them [fleet; architecture nfr.md].

API and service budgets
- MUST set latency budgets as percentiles (p95, p99) and an error-rate ceiling, in the k6/Locust threshold form: `http_req_duration: p(95)<N`, `http_req_failed: rate<0.01` [k6 README example: p(95)<200, rate<0.01].
- SHOULD set throughput floors (requests per second at the budgeted latency) for capacity planning, and a per-request database budget (number of queries per request: no N+1; query time per important query from EXPLAIN ANALYZE) [fleet; database queries.md].
- MUST cap payload sizes and pagination limits so the budget cannot be exceeded by input alone [backend api.md].

Web budgets (Core Web Vitals, 75th percentile of page loads, mobile and desktop separately)
- LCP (Largest Contentful Paint) good <= 2.5 s; INP (Interaction to Next Paint) good <= 200 ms; CLS (Cumulative Layout Shift) good <= 0.1 [web.dev vitals]. These are the budget unless the owner sets stricter ones.
- Lab proxies: INP cannot be measured in the lab; use Total Blocking Time (TBT) in Lighthouse/DevTools as the proxy and confirm INP with field data (CrUX, web-vitals library) [web.dev vitals].
- SHOULD budget bundle size per route (compressed JS/CSS bytes), image bytes and font count; MUST ship images with explicit dimensions (CLS) [web.dev; design frontend checklist].
- Lighthouse scores vary run to run: MUST gate on the median of >= 5 runs (or lighthouse-ci's representative run), on adequate hardware, with other processes quiet, using simulated throttling consistently [Lighthouse variability].

How a budget becomes a test
- MUST commit the check: a k6/Locust script with thresholds, a pytest that times a function with `pytest-benchmark`-style repetition or a fixed-iteration loop and asserts a ceiling with a documented margin, or a Lighthouse CI assertion; the check runs in the harness or CI, not in the worker's head [fleet].
- MUST record the baseline next to the budget (value, date, commit, environment) so a regression is a diff, not an opinion [fleet].
- A budget regression on code the task touched is MATERIAL in review; a budget without a measurement is a TODO, which is also MATERIAL [fleet].
