# Performance Engineering department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Seven resources named in the owner's catalog (D11). Every licence below was read from the repository's LICENSE file or the
page footer on 2026-10-07; every vendored copy is pinned to the commit read that day in
`mix_agents/departments/performance/VENDORED.yaml` and sits under `rubrics/vendor/<name>/` with its LICENSE and a SOURCE.txt.
Two sources are notes only (k6: AGPL code and an unlicensed docs repository); the two Google sites have no current public
source, so their archived repositories are vendored and the live pages' facts are recorded in a NOTES.md beside each copy. Our
own distillations live in `rubrics/checklists/` and cite their sources; CC BY-SA material (the archived DevTools pages) is
restated, not quoted at length.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| grafana/k6 (README.md @ 2b205c08) and the k6 docs (grafana/k6-docs @ 2644fd08, `docs/sources/k6/next/`: thresholds, metrics, test types) | A Go load-testing tool scripted in JavaScript: VUs or arrival-rate scenarios, built-in HTTP metrics, thresholds that fail the run, six test types (smoke, load, stress, soak, spike, breakpoint) | Code and README **AGPL-3.0**; docs repository declares **no licence** | Notes only (`rubrics/vendor/k6/NOTES.md`): the threshold grammar (`p(95)<200`, `rate<0.01`, `abortOnFail`, `delayAbortEval`), the metric names, the test-type cheat sheet and the "start with a smoke test, keep patterns simple" guidance; k6 may be run as a tool, never vendored or installed by default |
| locustio/locust (`docs/`: index, quickstart, writing-a-locustfile, configuration, running-distributed) | A Python load tool: `HttpUser` classes with `@task` methods and `wait_time`, a web UI or `--headless --users --spawn-rate --run-time`, CSV/HTML reports, master/worker distribution | MIT | Vendored. The Python-native way for this fleet to write load scenarios; `name=` grouping, wait-time models, headless CI runs |
| GoogleChrome/lighthouse (`readme.md`, `docs/readme.md`, `docs/scoring.md`, `docs/variability.md`) | Google's page-quality auditor; scoring rules per category and a candid analysis of run-to-run variance and how to deal with it | Apache-2.0 | Vendored. The rule that a Lighthouse gate is a median of >= 5 runs on quiet hardware with a fixed throttling preset; the category scoring facts; `npx lighthouse` works here (12.8.2) |
| Chrome DevTools Performance reference (archived GoogleChrome/developer.chrome.com @ 51dd7dd5 `site/en/docs/devtools/performance/`; live page read 2026-10-07) | The Performance panel: record vs record-and-reload, CPU/network throttling, Insights sidebar, flame chart, call tree / bottom-up / event log, long tasks (> 50 ms), screenshots, saved profiles | Archived repo: content **CC BY-SA 4.0**; live page footer: **CC BY 4.0** | Archived pages vendored, live facts in NOTES.md; the browser profiling procedure in `profiling.md` and `frontend.md` |
| web.dev Web Vitals (archived GoogleChrome/web.dev @ a64d870f `src/site/content/en/vitals/index.md`; live article read 2026-10-07) | The Core Web Vitals definition: LCP, INP, CLS with their thresholds at the 75th percentile, field vs lab measurement, the tools | Archived repo: content **CC BY 3.0**; live page footer: **CC BY 4.0** | Archived article vendored (it predates INP's promotion), live thresholds in NOTES.md: LCP <= 2.5 s, INP <= 200 ms, CLS <= 0.1; the web budgets in `budgets.md` and `frontend.md` |
| benfred/py-spy (README.md) | A sampling profiler for running Python processes: `record` (flame graph / speedscope), `top`, `dump`; `--subprocesses`, `--native`; no code changes needed | MIT | Vendored. The CPU-profiling procedure in `profiling.md` |

Where sources disagree or stop short: k6 and Locust model load differently (JavaScript VUs/arrival rates with thresholds in the
tool vs Python users with wait-time models and reports); the department treats them as interchangeable generators and puts the
thresholds, environment record and reporting rules in the checklists so the evidence is the same whichever tool a repository
uses. The Google sources describe page performance; the API/service rules (p95 budgets, error rate, N+1) come from k6's
threshold model and the fleet's own backend and database checklists, not from a performance-specific standard.

What our fleet has today for performance: telemetry records latency per call for every model and host, and provider health
excludes hosts measured far slower than the fastest (a routing decision made from latency, not a product one); the benchmark
harness records latency and tokens per task. For the products the fleet builds there is nothing yet: no load tests, no
performance budgets, no profiling evidence, no Web Vitals or Lighthouse gates. Tooling on this machine (2026-10-07): k6 and
Locust are not installed (no CLI, no Python module); Chrome is present and `npx -y lighthouse --version` prints 12.8.2, so page
audits can run via `npx lighthouse`; py-spy is not installed but is a `pip install py-spy` away. The department's checks must
therefore record an absent tool as a gap, not a pass, and lean on what is present: pytest-timed benchmarks, Lighthouse via npx,
and the database department's EXPLAIN evidence.
