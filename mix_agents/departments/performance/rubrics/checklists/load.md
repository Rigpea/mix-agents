## Load testing checklist (distilled from the k6 test-types guide and thresholds docs (notes), Locust docs `quickstart.rst`, `writing-a-locustfile.rst`, `configuration.rst`, `running-distributed.rst` (MIT); fleet-only rules marked [fleet])

Tools (neither is installed on this machine as of 2026-10-07; both are optional, recorded when absent)
- k6: JavaScript scripts, `k6 run script.js`; load in `options` (`vus`, `duration`, `stages`, `scenarios`), thresholds in `options.thresholds`; a failed threshold exits non-zero [k6 notes]. AGPL-3.0 tool: run it, never vendor it.
- Locust: Python `locustfile.py` with `HttpUser` classes, `@task` methods, `wait_time = between(1, 5)` (or `constant_throughput`, `constant_pacing`, `poisson`), `on_start` for login; headless run `locust --headless --users 10 --spawn-rate 1 -H http://host --run-time 5m --csv out --html report.html`; `--master` / `--worker` for distributed load; group dynamic URLs with `name="/item"` so stats aggregate [Locust docs].
- Wait times apply per task, not per request; `constant_throughput(X)` targets X task iterations per second per user [Locust writing-a-locustfile].

Scenario types and what each proves (k6 cheat sheet, our words)
- Smoke: 2-5 VUs, 30 s to 3 min; on every relevant change; proves the script and the baseline. MUST run first.
- Load (average): production-average load, 5-60 min; proves normal use stays within budget.
- Stress: above-average load, 5-60 min; proves graceful degradation and recovery.
- Soak: average load for hours (3, 4, 8, 12, 24, 48-72 h plateaus); proves no leaks or slow degradation.
- Spike: very high load for a few minutes; proves behaviour at peaks. Breakpoint: increase until failure; finds the ceiling.
- Keep the load pattern simple (ramp-up, plateau, ramp-down); no rollercoasters; one change per run so results are attributable [k6 general recommendations].

Rules
- MUST write thresholds as pass/fail before running (p95/p99 latency, error rate, optionally throughput); MUST NOT tune thresholds after the fact to make a run pass [fleet; k6 thresholds].
- MUST commit the scripts and the run configuration (users, spawn rate, run time, target, data set) to the repository under `perf/` so the run is reproducible; the report (CSV/HTML/JSON summary) goes to the evidence directory, not the branch [fleet].
- MUST target only owned or authorised hosts and stop at authorised limits (`abortOnFail`); MUST run from a machine with enough headroom that the load generator is not the bottleneck (watch its CPU; distribute with Locust workers when needed) [k6; Locust running-distributed].
- MUST report: tool and version, scenario type, VUs or arrival rate, duration, target and its environment, p50/p95/p99, error rate, throughput, threshold results, and the baseline they compare against [fleet].
- SHOULD use tags/sub-metrics (k6) or `name=` grouping (Locust) so one slow endpoint cannot hide inside an aggregate [k6 thresholds on tagged metrics].
