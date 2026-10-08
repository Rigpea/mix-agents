## Model routing and selection checklist (agent operations)

Sources: OpenRouter provider-routing docs (notes only), promptfoo model-comparison practice (MIT), Langfuse experiments (MIT),
fleet rules marked `[fleet]`. Principle: routing is a measured policy, not a preference; every rule has a benchmark row behind it.

### Policy (MUST)
- ROU-001 The routing policy is a versioned file (model per capability and task class, fallback order, excluded providers, cost
  ceilings) with the date and the benchmark run id that justified each entry. A routing change without a run id is rejected.
- ROU-002 Selection criterion per capability: the cheapest model whose benchmark pass rate meets the capability's bar, with cost
  per verified successful task as the tie-breaker; latency only where the task class is interactive. `[fleet]`
- ROU-003 Hierarchy is preserved: planning, evaluation and sign-off stay with the board models (Fable/Opus via Claude Code and
  GPT via Codex, chairs arbitrate, Fable last word); workers get implementation and mechanical tasks. A cheaper model may be
  promoted into a board role only through a lab record. `[fleet]`
- ROU-004 Adaptive routing learns only from measured outcomes (audit verdicts, test results, cost, latency), never from a model's
  self-reported confidence; learned weights are written to a file with the window they were computed from. `[fleet]`

### Provider controls (MUST)
- ROU-010 Every gateway request pins what matters: `data_collection: deny` (no training on fleet prompts), `sort: price` or an
  explicit `order`, `require_parameters` when the call depends on tool use or structured output, and `ignore` for hosts the
  telemetry measured as slow or failing. `[fleet]`
- ROU-011 `allow_fallbacks` is explicit per call class: on for implementation workers (any host of the same model), off for
  benchmark and lab calls (the served host must be the measured host).
- ROU-012 The served `provider`/`model` is read from the response and stored; a routing rule that assumed a host is checked
  against what was served, and persistent mismatches are a finding.
- ROU-013 Quantised or preview variants are allowed only when named in the policy (`quantizations` filter); a benchmark on one
  variant does not justify routing to another.

### Benchmarks that justify routing (MUST)
- ROU-020 A routing decision compares at least two candidates on the same dataset (evals.md EVAL-021), with repeats, and reports
  pass rate, cost per success, p95 latency and fallback rate; the table is stored with the decision.
- ROU-021 Benchmarks rerun on a schedule (monthly) and whenever a candidate model changes version or price; a routing entry older
  than its rerun window is marked stale in the status report.
- ROU-022 Drift guard: if a routed model's weekly success rate drops more than 10 points below its benchmark, or its cost per
  success rises more than 25%, the entry is flagged and the fallback candidate is re-benchmarked.

### Disagreement and change control (MUST)
- ROU-030 A routing disagreement between board members is resolved by the dispute lab (hypothesis, procedure, run, judge,
  result) and the record id is cited in the policy entry. `[fleet]`
- ROU-031 Routing changes ship like code: a diff, a reviewer, the benchmark row, and a rollback (the previous policy version is
  kept and can be restored by name).

### Hygiene (SHOULD)
- ROU-040 Model ids are exact strings from the provider catalogue with the date read; aliases such as `latest` or `auto` never
  appear in the policy file.
- ROU-041 Each capability has a documented minimum task cap (fleet `min_task_cap_usd`) and a maximum model price per token so a
  misrouted call cannot exceed the task budget in one shot.
