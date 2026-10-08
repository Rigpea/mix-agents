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
