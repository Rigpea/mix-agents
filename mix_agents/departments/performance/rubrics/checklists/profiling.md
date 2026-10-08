## Profiling checklist (distilled from the py-spy README (MIT), the Chrome DevTools performance reference (notes), the database queries checklist; fleet-only rules marked [fleet])

CPU, Python
- py-spy samples a running Python process without changing its code: `py-spy record -o profile.svg --pid <pid>` or `py-spy record -o profile.svg -- python app.py` (flame graph; `--format speedscope` or raw with `--format`); `py-spy top --pid <pid>` for a live view; `py-spy dump --pid <pid>` for the current stacks (a hang diagnosis) [py-spy README].
- `--subprocesses` includes child processes; `--native` adds native-extension frames on supported platforms; attaching to another process may need `sudo` [py-spy README].
- `python -m cProfile -o out.prof` plus `pstats`/`snakeviz` for a deterministic in-process profile when sampling is not enough [fleet].
- MUST profile the actual workload (the benchmark or a replay of real requests), not a toy call; MUST keep the profile file in the evidence directory and quote the top frames in the report [fleet].

Memory and leaks
- SHOULD use `tracemalloc` snapshots (before/after a soak) or `memray` when a soak test shows growth; MUST report the growth rate per hour and the suspect allocation site [fleet].

Databases
- MUST run `EXPLAIN (ANALYZE, BUFFERS)` for every query a task makes important; N+1 patterns are found by counting queries per request (SQLAlchemy `echo` or an event counter in a test) and fixed with joins/`selectinload`, not with caching [database queries.md].

Caching decisions
- A cache is an optimisation with a correctness cost: MUST name the invalidation rule (TTL, event, write-through) and the staleness the product accepts; MUST measure hit rate and the p95 with and without it; a cache without an invalidation rule is a bug [architecture tradeoffs.md].

Browser (frontend)
- DevTools Performance panel: "Record and reload" for load performance, "Record" for runtime; apply CPU and network throttling while recording for a mid-range device; read the Insights sidebar (LCP sub-parts, render-blocking requests, INP, layout-shift culprits, third parties), the main-thread flame chart, Bottom-up for where time is actually spent; long tasks are > 50 ms [DevTools notes].
- MUST save the profile and attach it to the evidence; MUST compare before/after profiles on the same page and throttling preset [fleet].

Reporting
- Before/after on the same workload, same environment, percentiles and spread, the top frames or queries that moved, and the test that pins the behaviour. Without all of these the optimisation is not accepted [fleet; audit.md].
