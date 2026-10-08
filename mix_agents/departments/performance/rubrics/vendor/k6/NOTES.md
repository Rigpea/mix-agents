# Grafana k6: notes only (not vendored)

- Code and README: https://github.com/grafana/k6 (README.md read at commit 2b205c08fcef8589efacbceb3c3512485c5a55d6).
  Licence: AGPL-3.0 (LICENSE.md). The fleet's rule for AGPL (vcs department, Renovate): cite, never vendor. k6 may be RUN
  as a tool (AGPL binds distribution of derivative software, not use); it is not installed on this machine as of 2026-10-07.
- Documentation: https://grafana.com/docs/k6/latest/ (source grafana/k6-docs, read at commit
  2644fd0889682074d5db4c2e981e9996e69c5232, directory `docs/sources/k6/next/`). The docs repository declares NO licence (no
  LICENSE file; none in README.md) -> all rights reserved by default -> notes only.

Facts restated in our own words:

Thresholds (`using-k6/thresholds.md`)
- Thresholds are pass/fail criteria set in `options.thresholds`; a failed threshold makes `k6 run` exit non-zero, which is how a
  load test becomes a CI gate.
- Expression syntax per metric type: Counter `count`, `rate`; Gauge `value`; Rate `rate`; Trend `avg`, `min`, `max`, `med`,
  `p(N)` (any percentile, e.g. `p(95)<200`).
- The README's example: `http_req_failed: ['rate<0.01']` (error rate under 1 %) and `http_req_duration: ['p(95)<200']`
  (95 % of requests under 200 ms); `p(99) < 3000` in the README script.
- `abortOnFail: true` stops the test as soon as a threshold fails; `delayAbortEval: '10s'` delays that evaluation so a cold
  start does not abort the run. Thresholds can be set on tagged sub-metrics (e.g. a check's rate or one URL's duration).
- Built-in HTTP metrics: `http_req_duration` (= sending + waiting + receiving), `http_req_waiting` (time to first byte),
  `http_req_blocked`, `http_req_connecting`, `http_req_tls_handshaking`, `http_req_sending`, `http_req_receiving`,
  `http_req_failed` (rate of failed responses), `http_reqs`; plus `iterations`, `iteration_duration`, `dropped_iterations`,
  `vus`, `vus_max`, `data_received`, `data_sent`, `checks`.

Test types (`testing-guides/test-types/`), the cheat sheet in our words
- Smoke: a few VUs (2-5, "more than 5 VUs could be considered a mini-load test"), seconds to a few minutes; run whenever the
  code changes, to validate the script and baseline metrics before anything bigger.
- Load (average): production-like average load, 5-60 minutes; checks performance under normal use.
- Stress: above-average load, 5-60 minutes; how the system behaves beyond normal use.
- Soak: average load for hours (typical plateaus 3, 4, 8, 12, 24, 48-72 h); finds leaks and degradation over time; same
  ramp-up/ramp-down as an average-load test, only the plateau is longer.
- Spike: very high load for a few minutes; seasonal peaks.
- Breakpoint: load increases until the system breaks; run a few times to find the ceiling.
- General guidance: start with a smoke test; the right mix depends on the risk profile ("no single test type eliminates all
  risk"); keep load patterns simple (ramp-up, plateau, ramp-down; no "rollercoaster" series); model load as VUs (closed
  model) or iterations per second (open model, arrival-rate executors); results must be comparable and reproducible.

Running
- `k6 run script.js`; options in the script (`vus`, `duration`, `stages`, `scenarios`, `thresholds`) or on the command line;
  summary printed at the end with avg/min/med/max/p(90)/p(95) per metric; `--out json=...` for raw samples.
