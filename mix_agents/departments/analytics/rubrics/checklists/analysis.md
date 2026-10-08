## Results interpretation checklist (distilled from GrowthBook docs app/experiment-results, app/experiment-decisions, statistics/overview, statistics/details, statistics/sequential, statistics/multiple-corrections, kb/experiments/troubleshooting-experiments (MIT); PostHog docs experiments/analyzing-results, statistics-frequentist, statistics-bayesian (MIT); Microsoft ExP "Diagnosing Sample Ratio Mismatch" and Kohavi, Tang & Xu Twyman's law (notes); own rules marked [fleet])

Gate 0: validity before any metric is read [ExP; Kohavi ch. 21]
- MUST run the SRM test first: chi-squared of observed exposures per arm against the configured split; p < 0.001 (GrowthBook default; ExP uses 0.0005) means the experiment is invalid until diagnosed. No metric is reported while an SRM is open, and the read-out's first line states the SRM p-value and counts.
- MUST diagnose an SRM in pipeline order (assignment -> execution -> log processing -> analysis filters -> experimenter actions) using segments (platform, day, cohort, region); MUST NOT "fix" an SRM by dropping the segment that explains it unless the charter's eligibility rule already excluded it [ExP taxonomy].
- MUST check exposure sanity: both arms present from day 1, daily exposures roughly flat, exposure count close to the charter's expectation, pre-exposure metric means balanced (GrowthBook flags imbalance at p < 0.001) [GrowthBook experiment-results, troubleshooting].
- MUST check the planned duration and sample size were met; if not, the read-out is labelled "underpowered" and the only allowed outcome is inconclusive or a safety stop.

Reading the primary metric
- MUST read the primary metric exactly as pre-registered (same definition, window, cap, engine); any deviation is a new exploratory analysis, labelled so.
- Fixed-horizon frequentist: significant at p < 0.05 (two-sided unless the charter said otherwise) with the confidence interval reported; MUST NOT report a p-value from an interim read as evidence [GrowthBook statistics/details; Kohavi peeking].
- Sequential: use the always-valid interval; a crossing counts whenever it occurs [GrowthBook statistics/sequential; PostHog statistics-frequentist].
- Bayesian: report chance-to-win and the credible interval against the charter's threshold (PostHog default 95%) and the stated prior; MUST NOT switch engines after seeing the data [PostHog statistics-bayesian; GrowthBook details].
- MUST report the effect as relative uplift with its interval and the absolute baseline, not a point estimate alone [GrowthBook experiment-results].

Multiple comparisons and segments
- MUST apply the charter's correction (Holm-Bonferroni for family-wise error or Benjamini-Hochberg for false discovery rate) across the goal metrics when more than one is read; guardrails are read uncorrected [GrowthBook statistics/multiple-corrections; experiment-results].
- MUST treat a significant secondary metric or segment that was not pre-registered as a hypothesis for a new experiment, never as a shipping reason [Kohavi].
- MUST NOT cherry-pick a date range, a segment, a metric variant or a cap level after seeing results; if an exploratory cut is shown, the pre-registered cut is shown next to it.

Twyman's law [Kohavi ch. 3]
- MUST treat an effect larger than the MDE by several times, or any surprising result, as a probable bug: re-check exposure logging, metric definition, outliers, bots and the join keys before believing it.
- SHOULD inspect per-day effects for novelty or primacy (effect shrinking or growing over the run) and say so in the read-out.

Outcome (one of three, written into the charter) [fleet; GrowthBook experiment-decisions]
- SHIP: SRM clean, duration and sample size met, primary metric significant in the hypothesised direction after correction, no guardrail breached.
- DO NOT SHIP: a guardrail breached, or the primary metric significant in the wrong direction, or the hypothesis disproved at adequate power.
- INCONCLUSIVE: everything else, including underpowered, interval spanning zero, or an unresolved SRM. "Inconclusive" is a legitimate, recorded result; it is never rounded to "no harm, ship it" or "trend looks good".
- The read-out MUST contain: experiment key, charter link, dates, exposures per arm and SRM p-value, engine, primary metric with interval and p-value or chance-to-win, each guardrail's status, corrected secondary metrics, the outcome, and the decision maker. Every number links to its query.

MATERIAL: metric read while an SRM is open or without the SRM line; underpowered or short run reported as a win or a loss; interim fixed-horizon p-value used as evidence; primary metric or engine changed after launch; segment or date cherry-pick; no correction across several goal metrics; outcome missing or not one of the three; a confident decision on an invalid experiment. MINOR: missing per-day plot, missing absolute baseline, missing query links on secondary metrics.
