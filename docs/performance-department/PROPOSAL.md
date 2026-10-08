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

## 1. Same shape as the other departments

The Performance department is a YAML-defined pack (`mix_agents/departments/performance/department.yaml`): roles with the
distilled checklists appended, vendored sources pinned in `VENDORED.yaml`, evidence collected by the shared `checks` collector.
The board plans and evaluates exactly as for backend; disputes are settled by experiment.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the performance plan rules; evaluate against the audit evidence |
| technical_ceo + codex_chair | Claude Code / Codex | plan arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, GPT-6.1 Sol, in the task worktree | repeatable measurements before any change (micro-benchmarks, k6/Locust scripts against owned targets, Lighthouse for pages), budgets as tests with thresholds, profiling with py-spy/cProfile, fixing the measured bottleneck, re-measuring on the same workload, before/after evidence under `docs/perf/` |
| performance.auditor | `dept.auditor` (DeepSeek v4.1 flash, no reasoning; Qwen3 coder fallback), text only | applies `audit.md` to the diff and the measurement artefacts; VERDICT PASS/FAIL |
| coding_worker, debug_worker, senior_engineer | as in engineering | pieces at the planner's discretion |

Plan rules in one paragraph: the objective is a performance objective (task class `performance`): measure, then improve, without
guesses; a benchmark or load script committed to the repository; a performance budget as a test with a threshold; before/after
numbers on the same workload with the environment recorded; profiling evidence for the bottleneck; no behaviour change without
tests; no review tasks. The worker preface tells the builder to read the method, budgets, load, profiling and frontend
checklists first, measure first (p50/p95/p99, repeated runs, recorded environment), commit the harness and the numbers under
`docs/perf/`, optimise the measured bottleneck, re-measure, keep the tests green, and run the suite and
`python -m mix_agents.departments.performance.checks .` before finishing. The planner sees `method.md` and `budgets.md`.

## 2. What proves a performance task done (evidence the harness collects)

1. **pytest**, run by the harness in the worktree (behaviour-preserving tests and the budget test).
2. **Tool `perf-checks`** (`python -m mix_agents.departments.performance.checks .`, always runs, not advisory: a material finding
   exits 1). MATERIAL rules: `PERF-NO-REPORT` (no report under `docs/perf/*.md`), `PERF-NO-BASELINE` (report lacks a before or
   baseline and an after), `PERF-NO-PERCENTILES` or `PERF-AVERAGE-ONLY` (no p50/p75/p90/p95/p99 or Web Vitals, averages only),
   `PERF-NO-ENV` (neither a commit sha nor the environment, machine, versions or runs), `PERF-NO-BUDGET-TEST` (no test under
   `tests/` asserting a threshold or using pytest-benchmark, and no k6 script with thresholds), `PERF-K6-NO-THRESHOLDS` (a k6
   script that cannot fail), `PERF-REMOTE-TARGET` (a k6 or Locust script with a hard-coded non-local host). MINOR:
   `PERF-SINGLE-RUN` (the report does not state how many runs the numbers come from).
3. **The auditor** reads the changed files, the measurement artefacts, the mechanical results and `audit.md`. Mechanical material
   findings are authoritative: an auditor PASS with mechanical material findings becomes FAIL. The report is written to
   `state/local/performance_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources (licence, handling) |
|---|---|
| `method.md` | k6 testing guides and thresholds (AGPL code, unlicensed docs repository: notes only in `vendor/k6/NOTES.md`), Lighthouse `docs/variability.md` (Apache-2.0, vendored), web.dev Web Vitals (archived repo CC BY 3.0 vendored; live page CC BY 4.0 facts in `NOTES.md`), py-spy README (MIT, vendored) |
| `budgets.md` | web.dev Web Vitals, k6 thresholds (notes), Lighthouse scoring and variability |
| `load.md` | k6 test types and thresholds (notes), Locust quickstart, writing a locustfile, configuration, running distributed (MIT, vendored) |
| `profiling.md` | py-spy README (MIT), Chrome DevTools performance reference (archived repo CC BY-SA 4.0 vendored and restated; live page CC BY 4.0 facts in `NOTES.md`), the database department's queries checklist |
| `frontend.md` | web.dev Web Vitals, Lighthouse `docs/scoring.md` and `docs/variability.md`, DevTools performance reference (notes) |
| `audit.md` | the auditor's instruction with the material/minor split and the verdict format |

## 4. Measurement

One hidden-test benchmark task, `config/bench_tasks/perf_hot_path_budget.yaml` (category `performance`, task class
`performance`, scoring `hidden_tests`, max 16 rounds, 50 direct turns): make two quadratic functions linear without changing
behaviour, with a committed timeit benchmark reporting p50/p95 over at least 10 runs, a before/after report under
`docs/perf/core.md` with the environment, property tests against the original implementation and a budget test with
thresholds; hidden tests also require the performance checks to be clean. Run it with
`uv run python scripts/fleet.py bench --suite depts4 --categories performance --arms fleet`. Live run pending tonight; results
recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

2026-10-07 (wave 4, committed): pack, checks module, checklists, vendored sources, benchmark task, tests. Deliberately not done:
k6, Locust and py-spy are not installed on this machine (the load checklist records them as optional and absent; Lighthouse
12.8.2 runs via `npx -y lighthouse` and Chrome is present); no load test or Lighthouse run is executed by the harness; k6 docs
are notes only because their repository carries no licence.
