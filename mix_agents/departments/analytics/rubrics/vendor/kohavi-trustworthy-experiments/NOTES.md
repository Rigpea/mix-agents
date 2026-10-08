# Trustworthy Online Controlled Experiments: A Practical Guide to A/B Testing — notes only (Kohavi, Tang, Xu; Cambridge University Press, 2020; copyright, commercial; read 2026-10-07)

Companion site: https://experimentguide.com/ (free Chapter 1 PDFs and errata; "Copyright © 2026 Experiment Guide"). Publisher:
https://www.cambridge.org/core/books/trustworthy-online-controlled-experiments/ (the chapter-list page returned HTTP 403 to our
fetch; the structure below comes from the publisher's per-chapter pages that were reachable via search and from the companion
site). The catalog names "Kohavi, Henne, Sommerfield"; that is the 2007 KDD paper lineage. The book's authors are Kohavi, Tang
and Xu. Nothing from the text is copied; the owner reads a properly obtained copy. The concepts below are restated in our words
and are the vocabulary our checklists use.

## Structure (as published)

Part I Introductory topics for everyone: 1 Introduction and motivation; 2 Running and analyzing experiments, an end-to-end
example; 3 Twyman's law and experimentation trustworthiness; 4 Experimentation platform and culture. Part II Selected topics for
everyone: organisational metrics; metrics for experimentation and the Overall Evaluation Criterion (OEC); institutional memory
and meta-analysis; ethics in controlled experiments. Part III Complementary and alternative techniques (observational causal
studies, surveys, user research). Part IV Advanced topics for building an experimentation platform (randomisation units,
ramping, variance, leakage and interference). Part V Advanced topics for analysing experiments, including chapter 21 "Sample
Ratio Mismatch and Other Trust-Related Guardrail Metrics".

## Concepts we rely on (our words)

1. OEC: one agreed primary criterion, decided before launch, that reflects long-term value, not a metric that is easy to move.
   Short-term proxies must be validated against long-term outcomes.
2. Guardrail metrics come in two kinds: organisational guardrails (latency, errors, revenue, unsubscribes) that a change must
   not harm, and trust guardrails (SRM, cache hit rates, cookie write rates, telemetry fidelity) that tell you whether the
   experiment itself is valid.
3. Twyman's law: any figure that looks interesting or unusual is usually wrong. Surprising wins get the most scrutiny, not the
   fastest launch.
4. SRM is the single most important trust check; even a small-looking imbalance (50.2/49.8 on millions of users) can be a
   fatal bias. Analyse nothing until it passes.
5. Peeking: reading a fixed-horizon p-value repeatedly and stopping on the first significant read inflates the false-positive
   rate badly. Fix the duration and sample size in advance, or use a sequential method designed for it.
6. A/A tests: run the pipeline with identical arms to calibrate the false-positive rate (around 5% of metrics at alpha 0.05
   should flag) and to surface bugs in assignment, logging and metric code.
7. Novelty and primacy effects: early days overstate or understate the effect; run at least one full weekly cycle and look at
   per-day effects before trusting the aggregate.
8. Randomisation unit and analysis unit must match (user-level randomisation with page-level metrics needs the delta method or
   user-level aggregation), otherwise variance is understated.
9. Multiple comparisons: many metrics and segments produce spurious significance; pre-register the primary metric, correct or
   discount the rest, treat segment "wins" as hypotheses for a new experiment.
10. Statistical power: compute the sample size for the minimum effect worth detecting before launch; an underpowered
    inconclusive result is not "no effect".
11. Institutional memory: every experiment, including the inconclusive and failed ones, is recorded with its hypothesis,
    metrics, duration and decision, so the organisation learns rather than re-running the same test.
12. Ethics: experiments on people need consent proportionate to risk, data minimisation, and a path to opt out.

## Where these appear

`metrics.md` (OEC, guardrails, unit of analysis), `experiments.md` (pre-registration, power, duration, A/A, novelty),
`analysis.md` (Twyman's law, SRM gate, peeking, multiple comparisons, explicit inconclusive outcome), `privacy.md` (consent,
minimisation), `audit.md` (what is material).
