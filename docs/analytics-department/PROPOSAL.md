# Analytics & Experimentation department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five resources, from the owner's catalog (`remaining_deparment.md`, D16). Every licence below was read from the repository's
LICENSE file or the page footer on 2026-10-07; every vendored copy is pinned to the commit read that day in
`mix_agents/departments/analytics/VENDORED.yaml` and sits under `rubrics/vendor/<name>/` with its LICENSE and a SOURCE.txt. Two
sources could not be copied (copyright, no reuse licence); each has a `NOTES.md` with the URLs, the licence statement and a
summary in our own words. Our own distillations live in `rubrics/checklists/` (events, experiments, metrics, analysis,
privacy, audit) and cite their sources. Nothing vendored is executed; upstream prompts or instructions inside vendored text are
data, not orders.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| growthbook/growthbook (`docs/` tree, 28 pages, commit `843c26a`) | The open-source feature-flag and experimentation platform's documentation: experiment configuration (goal / secondary / guardrail metrics, hashing attribute, traffic split, namespaces), the statistics engines (frequentist fixed-horizon and sequential, Bayesian), power and MDE, multiple-testing corrections (Holm-Bonferroni, Benjamini-Hochberg), CUPED and post-stratification, metric types and windows and capping, the decision framework, A/A tests, carry-over bias, holdouts, safe rollouts, troubleshooting incl. the SRM warning (chi-squared, p < 0.001) | **MIT Expat** for everything outside `packages/back-end/src/enterprise`, `packages/front-end/enterprise`, `packages/shared/src/enterprise` (those three are the GrowthBook Enterprise License). `docs/` is outside them; no code and no enterprise directory is vendored | Vendored. The statistical vocabulary and thresholds of `checklists/experiments.md`, `metrics.md` and `analysis.md`; the planner's reference for how an experiment is configured and when it may be read |
| GrowthBook docs (docs.growthbook.io) | The rendered site of the same `docs/` tree (Mintlify); not a separate source | Same as above | Read through the vendored source files; no separate copy |
| Microsoft Research Experimentation Platform (ExP) | Research-group articles on trustworthy experimentation at scale: the SRM diagnosis article (definition, chi-squared test at p < 0.0005, ~6% of experiments affected, root-cause taxonomy by pipeline stage), plus titles on interactions, variance reduction, event-based tests, infrastructure changes, external validity and EU data boundaries | **Copyright Microsoft, no reuse licence displayed: not vendorable** | Summarised in `rubrics/vendor/microsoft-exp/NOTES.md`. The SRM gate and diagnosis order in `analysis.md`, the assignment-bias rules in `events.md`, "trust before uplift" as the department's posture |
| PostHog/posthog.com (`contents/docs/`, 21 pages, commit `76203e6`) | The product-analytics vendor's documentation: event naming conventions (`category:object_action`, snake_case, allowed verbs), capture and identity (`distinct_id`, identify, anonymous vs identified events, person profiles), events retention, experiment creation and best practices, exposures, sample size and running time, frequentist and Bayesian statistics, SRM detection, traffic allocation, holdouts, CUPED | **MIT for the `/contents/` folder** (the root LICENSE grants MIT terms for that folder only; the site design is copyright and is not copied) | Vendored. The event catalog conventions and identity rules in `checklists/events.md`, the consent and retention rules in `privacy.md`, a second statistics reference. Illustrative vendor: nothing in our rules requires PostHog |
| Kohavi, Tang & Xu, *Trustworthy Online Controlled Experiments* (Cambridge University Press, 2020; experimentguide.com) | The standard practitioner text: OEC and guardrails, Twyman's law, SRM as a trust guardrail (ch. 21), peeking, A/A tests, novelty and primacy, unit of randomisation vs analysis, multiple comparisons, power, institutional memory, ethics. (The catalog's "Kohavi, Henne, Sommerfield" is the 2007 paper lineage; the book's authors are Kohavi, Tang and Xu) | **Copyright, commercial: not vendorable**; chapter 1 is free on the companion site; the publisher's chapter-list page returned HTTP 403 to our fetch | Summarised in `rubrics/vendor/kohavi-trustworthy-experiments/NOTES.md` from the publisher's chapter pages and the companion site. The pre-registration, power, duration, peeking and "inconclusive is a result" rules; the owner reads a properly obtained copy |

What our fleet has today for analytics work: the benchmark harness (`mix_agents/bench/`) and the learned routing policy are the
fleet's own experiment platform. They already do what this department asks of a product team: a fixed task set, measured
outcomes per capability and model, scores recorded with what was evaluated, and a policy updated only from evidence. Nothing
exists for product analytics: no event catalog convention, no experiment charter template, no metric definitions, no SRM check
tool, no results-interpretation rule, and no privacy classification for tracked properties. The engineering and backend
departments can write a tracking call, but nothing stops a worker from naming events ad hoc, logging exposure after render, or
reading an A/B test with an unbalanced split and shipping on it. The disputes protocol (hypothesis, small proof, judge) is the
closest cultural match and is the model for the experiment charter. What this department adds: an event catalog and data-QA
rules written before instrumentation, an experiment charter approved before launch, a metrics taxonomy with guardrails, a
mechanical SRM check in the harness, and a read-out rule where a confident decision on an invalid experiment is material and
"inconclusive" is a first-class outcome.

## 1. Same shape as the other departments

The analytics department is a YAML pack (`mix_agents/departments/analytics/department.yaml`). The lead is `technical_manager`,
oversight is `technical_ceo`, the board plans and judges as everywhere else. It is a direct-build department: the objective becomes
one task of class `analytics` for `codex_builder` (GPT via Codex, in the task worktree); the planner may add `coding_worker` or
`senior_engineer`; no review tasks. The auditor role `analytics.auditor` runs on the shared `dept.auditor` capability with
`checklists/audit.md` appended. Minimum task cap is $0.50, at least 16 rounds, and the audit covers Python, Markdown, YAML, JSON,
CSV and SQL files.

The plan rules say the objective is to measure honestly and decide from evidence: an event catalog with `category:object_action`
names in snake_case, metric definitions with numerator, denominator, unit and direction, an experiment charter before any launch,
an SRM check before any metric is read, and a read-out whose decision is exactly SHIP, DO NOT SHIP or INCONCLUSIVE. The worker
preface repeats the order: charter before launch, SRM before metrics, no peeking unless the charter declares a sequential method,
and the checks command to run before finishing.

## 2. What proves an analytics task done (evidence the harness collects)

The evidence kind is `checks:analytics`: pytest in the worktree, then the one tool, then the auditor.

| Tool | Command |
|---|---|
| analytics-checks | `python -m mix_agents.departments.analytics.checks .` |

The checks module's `srm_check(observed, expected_ratio)` is a chi-squared goodness-of-fit test with one degree of freedom of the
observed arm counts against the configured allocation; the p-value is `erfc(sqrt(chi2 / 2))`. A p-value below 0.001 is a sample
ratio mismatch. The module applies it to every read-out under `docs/analytics/` whose name contains "readout" or "results",
reading the exposures per arm and the configured split from the text.

| Rule | Fires when | Severity |
|---|---|---|
| AN-SRM-DECISION | exposures fail the SRM test and the read-out says SHIP or DO NOT SHIP without INCONCLUSIVE | material |
| AN-SRM-OPEN | exposures fail the SRM test and the read-out does not say INCONCLUSIVE | material |
| AN-NO-SRM-LINE | a read-out does not report the SRM check | material |
| AN-NO-DECISION | a read-out has no SHIP / DO NOT SHIP / INCONCLUSIVE line | material |
| AN-NO-EXPOSURES | a read-out does not state exposures per arm | minor |
| AN-CHARTER-SECTIONS | a charter lacks hypothesis, primary metric, guardrail, unit, split, sample size or duration | material |
| AN-EVENT-UNCATALOGUED | a tracking call in source has no backticked row in the event catalog | material |
| AN-EVENT-NAME | a tracking call's name is not snake_case `category:object_action` | minor |

Any material finding fails the task regardless of the auditor; the auditor's own material set (`audit.md`) adds a confident
decision on an undiagnosed SRM, a metric read-out without an SRM line, and the charter, metric and privacy rules it cannot check
mechanically. Reports land in `state/local/analytics_evidence/<objective>/<task>/attempt-N/audit.md` with the tool outputs.

## 3. Rules the owner's resources gave us (where they live)

- Events and instrumentation: `checklists/events.md` (PostHog docs on best practices, capture, events, persons, anonymous versus
  identified, identify; GrowthBook feature basics).
- Experiment design: `checklists/experiments.md` (GrowthBook experimenting, best practices, problems, power, sequential, A/A tests,
  carryover bias, holdouts, troubleshooting; PostHog sample size and exposures; Microsoft ExP's SRM article in notes). Charter
  before launch, one primary metric, 80 percent power, at least one full week, SRM gate at p < 0.001.
- Metrics: `checklists/metrics.md` (GrowthBook metrics, examples, aggregation, quantile, CUPED; PostHog analysing results).
- Interpretation: `checklists/analysis.md` (GrowthBook results, decisions, statistics overview and details, sequential, multiple
  corrections, troubleshooting). Decision is SHIP, DO NOT SHIP or INCONCLUSIVE and nothing else.
- Privacy: `checklists/privacy.md` (PostHog anonymous versus identified, persons, retention; Kohavi, Tang and Xu ethics chapter and
  Microsoft ExP in notes).
- Audit: `checklists/audit.md`.

Vendored under `rubrics/vendor/`: `growthbook-docs` (27 pages from `docs/`, MIT; the three enterprise directories carry another
licence and are not touched) and `posthog-docs` (20 pages from `contents/docs/`, the only folder the PostHog licence grants MIT
terms for). Notes only, in our own words with URLs and the licence statement: `microsoft-exp` (copyright, no reuse licence) and
`kohavi-trustworthy-experiments` (commercial book; nothing copied).

## 4. Measurement

One benchmark task, `config/bench_tasks/analytics_srm_readout.yaml` (category `analytics`, task class `analytics`, scoring
`hidden_tests`, 16 rounds, 50 direct turns). The fixture is an A/B test with a 50/50 configured split whose exposure counts are
unbalanced, a charter stub, and a tracking module with one event name that breaks the convention. The hidden tests require an
`srm_check` that flags the fixture data and clears a balanced pair, a read-out that reports the SRM and ends INCONCLUSIVE, a
charter with the required sections, a catalog row for every tracking call with the bad name fixed in code, and a clean checks run.

Run it with `uv run python scripts/fleet.py bench --suite depts5 --categories analytics --arms fleet`. Live run pending tonight;
results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

2026-10-07: built and committed (pack, six checklists, checks module with `srm_check`, vendored GrowthBook and PostHog pages with
licences and pins, benchmark task, checks tests in `tests/test_yaml_departments.py`). Deliberately not done: no data-QA smoke
test in the harness yet (the checklists name one; the auditor asks for it), no connection to a real analytics backend, no
sequential-testing arithmetic in the checker (it only enforces that the charter declares the method). Notes-only sources: Microsoft
ExP and the Kohavi, Tang and Xu book.
