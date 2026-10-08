## Experiment design checklist (distilled from GrowthBook docs using/experimenting, using/experimentation-best-practices, using/experimentation-problems, statistics/power, statistics/sequential, kb/experiments/aa-tests, kb/experiments/carryover-bias, kb/experiments/holdouts, app/experiment-configuration, app/experiment-decisions, features/safe-rollouts (MIT); PostHog docs experiments/best-practices, sample-size-running-time, exposures, traffic-allocation (MIT); Kohavi, Tang & Xu and Microsoft ExP (notes); own rules marked [fleet])

Charter before launch (`docs/analytics/experiments/<key>.md`, written and approved before the flag turns on) [fleet; Kohavi pre-registration]
- MUST state the hypothesis as "If we <change>, then <primary metric> will <direction> by at least <MDE> because <mechanism>".
- MUST name exactly one primary (goal) metric, the secondary metrics, and the guardrail metrics by their catalog ids (see `metrics.md`); the decision rule (ship if primary significant and positive and no guardrail breached; otherwise do not ship) is written down now, not after the data [GrowthBook experiment-decisions; experimenting].
- MUST record the randomisation unit (same as the identity key in `events.md`), the hashing attribute, the traffic split, the targeting/eligibility condition, and the expected exposure count per day.
- MUST compute the sample size and duration from the baseline, variance, MDE and 80% power at alpha 0.05 (two-sided unless justified) and write them in the charter; MUST plan at least one full weekly cycle (7 days) even when the sample size is reached earlier; SHOULD plan two [GrowthBook statistics/power; PostHog sample-size-running-time; Kohavi novelty].
- MUST declare the statistics engine in advance: fixed horizon (one read at the planned end) or sequential (always-valid intervals, reads allowed); Bayesian read-outs are allowed only with the prior stated in the charter [GrowthBook statistics/sequential, details; PostHog statistics-frequentist, statistics-bayesian].
- MUST declare the segments that will be reported (at most a handful, chosen now); any other segment later is exploratory and labelled so [Kohavi multiple comparisons].
- MUST list the concurrent experiments on the same surface and either accept the small interaction risk explicitly or put them in a mutually exclusive namespace [GrowthBook experimentation-problems "Interaction Effects and Mutual Exclusion"; ExP "A/B Interactions"].

Assignment and rollout
- MUST randomise by hashing the unit id with the experiment key (sticky, deterministic, no re-assignment on reload); MUST NOT assign by time, by server, or by first-come allow-lists [GrowthBook features/basics; ExP assignment stage].
- MUST NOT change the traffic split, the targeting, or the variants of a running experiment; a change means a new phase with re-randomisation (new seed) or a new experiment, otherwise carry-over bias contaminates the read-out [GrowthBook carryover-bias].
- MUST ramp evenly: a 5%/5% smoke phase of a few days to catch crashes and logging errors, then the planned split; ramping one arm faster than the other is an SRM by construction [PostHog best-practices; ExP].
- SHOULD use a safe rollout (guardrail-monitored ramp) for changes with no hypothesis to test, and an experiment for changes with one; MUST NOT call a rollout an experiment [GrowthBook safe-rollouts].
- SHOULD keep a holdout for long-lived changes whose cumulative effect matters [GrowthBook holdouts].

Validity checks the experiment ships with [fleet]
- MUST run an A/A test (or reuse a recent one on the same pipeline) before the first real experiment on a surface: expect ~5% of metrics significant at alpha 0.05, zero SRM [GrowthBook aa-tests; Kohavi].
- MUST have the SRM check (chi-squared of observed vs configured counts, threshold p < 0.001 [GrowthBook], p < 0.0005 at ExP) run automatically before any metric is displayed; the harness ships `srm_check` in the analysis package when the project has none [fleet].
- MUST have exposure logging verified in the smoke phase: both arms present, counts match the split, no exposure after the treatment rendered (see `events.md`).

Run and stop rules
- MUST NOT read the primary metric before the planned end under fixed-horizon statistics; under sequential statistics reads are allowed but stopping early requires the sequential bound, not a nominal p-value [GrowthBook sequential; PostHog statistics-frequentist].
- MUST stop early only for a guardrail breach or an SRM (a safety stop), recorded as such; MUST NOT stop early for a good-looking primary metric [Kohavi peeking].
- MUST NOT extend a finished experiment "to reach significance" beyond the planned duration unless the charter named an extension rule in advance.
- MUST write the outcome (ship / do not ship / inconclusive) into the charter with the date, the read-out link and the decision maker (see `analysis.md`), and keep the charter in the project's experiment log even when inconclusive [Kohavi institutional memory].

MATERIAL: no charter or charter written after launch; no single primary metric; no sample-size/duration computed; peeking with a fixed-horizon engine; split or targeting changed mid-run without re-randomisation; one-sided ramp; no SRM check; no exposure verification; outcome not recorded. MINOR: missing secondary metrics, no holdout where one would help, charter sections thin but present.
