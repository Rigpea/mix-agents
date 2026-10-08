# Microsoft Research Experimentation Platform (ExP) — notes only (copyright Microsoft; research articles with no reuse licence displayed; read 2026-10-07)

Group page: https://www.microsoft.com/en-us/research/group/experimentation-platform-exp/ (mission text only; no technical
content). Articles index: https://www.microsoft.com/en-us/research/group/experimentation-platform-exp/articles/ . Article read in
full: "Diagnosing Sample Ratio Mismatch in A/B Testing" (Fabijan et al., 14 Sep 2020),
https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/ . Titles seen on the index
but not read (pointers only): "A/B Interactions: A Call to Relax", "Deep Dive Into Variance Reduction", "For Event-based A/B
tests: why they are special", "A/B Testing Infrastructure Changes at Microsoft ExP", "External Validity of Online Experiments:
Can We Predict the Future?", "Universal insights despite data boundaries: how Microsoft's Experimentation adapted to EU data
protection", "Treatment Effect Assessment at Scale: Accounting for Correlated Metrics and Metric Relevance". Nothing is quoted;
the ideas below are restated in our words.

## Sample ratio mismatch (SRM), from the diagnosing article

1. Definition: the observed split of units between variants differs from the configured split (e.g. 50/50 configured, 48/52
   observed) by more than chance. It is a form of survivorship bias: some units were lost or added unevenly, so the groups are
   no longer comparable and every downstream metric is suspect.
2. Test: a chi-squared goodness-of-fit test of observed counts against expected counts. Microsoft uses a deliberately
   conservative threshold, p < 0.0005, so that an alert almost always means a real problem; the check runs before any result
   is read. (GrowthBook's vendored docs use 0.001 by default; PostHog runs the same test after 100 exposures.)
3. Prevalence: about 6% of experiments at Microsoft showed an SRM, which is why the check is mandatory and automated rather
   than an analyst's optional step.
4. Root-cause taxonomy by pipeline stage:
   - Assignment: faulty bucketing or hashing, wrong or missing unit ids, carry-over from an earlier experiment on the same ids.
   - Execution: redirects or latency that drop users from one arm, treatment-induced crashes or churn before logging, bots
     filtered unevenly.
   - Log processing: joins that drop or duplicate rows for one arm, late-arriving data, deduplication keyed on something the
     treatment changes.
   - Analysis: a segment or trigger condition that depends on the treatment (e.g. "users who saw the new page"), filtering
     applied after assignment.
   - The experimenter: uneven ramp-up of arms, self-assignment or allow-lists, restarting one arm.
5. Response: stop reading metrics; diagnose by segment (platform, day, cohort, country) and by pipeline stage until the cause
   is found; fix and re-run or re-randomise. A confident product decision on an SRM-flagged experiment is invalid.

## Why it matters to our checklists

- `experiments.md` makes the SRM check a precondition of any read-out; `analysis.md` treats an unexplained SRM as MATERIAL.
- The taxonomy is the diagnosis order our analyst follows and the list of "things that can bias assignment" in `events.md`.
- The ExP posture generally: trustworthiness first (alerts and guardrails before uplift), data quality as a first-class
  deliverable, interactions between concurrent experiments rare enough to run experiments in parallel by default.
