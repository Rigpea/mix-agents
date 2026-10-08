## Budgets and spend-control checklist (agent operations)

Sources: OpenRouter limits/key docs (notes only, rubrics/vendor/openrouter-docs/NOTES.md), Langfuse token-and-cost tracking
(MIT), OWASP LLM10 Unbounded Consumption (pointer), fleet rules marked `[fleet]`. Principle: two independent guards, both
fail-closed; the cheapest model that passes the quality bar; every dollar attributable to a task.

### Caps (MUST)
- BUD-001 A local hard cap exists at three levels: per task, per objective, per month (`MIX_BUDGET_HARD_CAP_USD`, today $30.00).
  The guard runs before every dispatch and fails closed: unknown spend counts as spent, a missing ledger refuses dispatch. `[fleet]`
- BUD-002 A second, provider-side cap exists per key (gateway per-key limit with `limit_reset`, one key per role); the local cap is
  always below the sum of key caps so the provider cap is the backstop, not the operating limit. `[fleet]`
- BUD-003 Raising any cap is an owner action recorded in the board decision log with date and amount; the fleet never raises a
  cap for itself, and banked resets or free tiers are never consumed automatically. `[fleet]`
- BUD-004 Subscription runtimes (Claude Code, Codex) have usage windows, not dollars: the fleet tracks their service-supplied
  resets (`RuntimeAvailability`), keeps Codex at or below the owner's 80% share of the weekly window, and stops dispatching when
  a window is reported exhausted. `[fleet]`

### Attribution (MUST)
- BUD-010 Every call's cost is attributed to task id, objective id, capability, role, model, provider and key; cost without a task
  id is attributed to `overhead` and reported separately (planning, routing, audits are tasks too).
- BUD-011 Cost source is recorded per row: `gateway` (charged amount in the response), `computed` (tokens x published price, with
  the price table version), or `unknown`. Reports show the share of each; `unknown` above 1% of spend is a MATERIAL finding.
- BUD-012 The headline KPI is **cost per verified successful task** per capability and per model, with the success definition
  from evals.md; raw spend and token totals are secondary. Reports also show cost of failures (spend on tasks that ended FAIL).
- BUD-013 Retries, fallbacks, repairs and re-audits are attributed to the originating task so their cost appears in its total;
  the ratio retry-cost / first-attempt-cost is reported per model.

### Bounds on consumption (MUST)
- BUD-020 Every call has a `max_tokens` and a timeout appropriate to its class (fleet: 20 min reasoning, 60 min implementation);
  every task has a maximum number of model calls and tool calls; every loop has a maximum iteration count. None of these is
  unbounded or "until done". `[fleet]`
- BUD-021 Retries are bounded (fleet: diagnose, repair, retry once) and never retry a 402/limit refusal, an auth error or a
  validation error; retries on 429/5xx use backoff and respect `Retry-After`/`X-RateLimit-*` when present. `[fleet]`
- BUD-022 Input size is bounded before the call (context truncation with a recorded `truncated: true`), so a large repository or
  tool output cannot turn one task into an unbounded prompt (LLM10).
- BUD-023 A task that reaches 80% of its cap at any level emits a warning row; at 100% it stops with status `budget_exhausted`,
  its partial work is kept and the reason (which cap, which `limit_source`) is in the task record.

### Reporting (SHOULD)
- BUD-030 A daily spend summary (per key, per capability, per model, cost per success, unknown share, refusal count) is written
  under `state/` and surfaced in the overnight/morning report; a month-to-date line sits next to the cap.
- BUD-031 Price tables used for `computed` costs are versioned files with the date read; a price change is a commit, not an edit
  in place.
- BUD-032 Model choice is justified by evidence: a routing change that raises cost per success without raising the success rate
  is reverted (see routing.md).
