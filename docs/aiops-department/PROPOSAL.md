# AI / Agent Operations department: proposal

## 0. Resources and what the fleet already has

The catalog (D17 in `remaining_deparment.md`) names six sources. Three are open-licensed and vendored at pinned commits under
`mix_agents/departments/aiops/rubrics/vendor/` (37 files, 488 KB, each with LICENSE and SOURCE.txt; manifest
`mix_agents/departments/aiops/VENDORED.yaml`, script `scripts/vendor_aiops_assets.py`). One is already vendored by the security
department and is pointed to rather than copied. One is copyright documentation and is restated as notes. Nothing under
`vendor/` is executed; the department's own rules are the six checklists in `rubrics/checklists/` (evals, telemetry, budgets,
safety, routing, audit), each citing its sources and marking fleet-specific rules `[fleet]`.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| OpenTelemetry GenAI semantic conventions (`open-telemetry/semantic-conventions`, `docs/gen-ai/`, pinned 68e8918) | The standard names for LLM and agent spans, metrics and events: `gen_ai.provider.name`, `gen_ai.request.model` vs `gen_ai.response.model`, `gen_ai.usage.*_tokens`, `gen_ai.tool.*`, `gen_ai.client.token.usage` and `gen_ai.client.operation.duration` histograms, content capture opt-in, MCP and OpenAI/Anthropic specifics | Apache-2.0 | The trace schema in telemetry.md: span naming, required attributes per model and tool call, error typing, content off by default |
| promptfoo docs (`promptfoo/promptfoo`, README + `site/docs/` getting-started, configuration guide and reference, red-team index/quickstart/configuration, pinned 2dbf3ec) | A file-driven eval and red-team harness: prompts x providers x test cases with deterministic and model-graded assertions, weights, thresholds, and adversarial plugin/strategy sets | MIT | The evaluation rubric and model-comparison template in evals.md: datasets as files, deterministic assertions first, weighted assertions, repeats, red-team sets per agent |
| Langfuse docs (`langfuse/langfuse-docs`, `content/docs/` observability overview/get-started/data-model/sampling/token-and-cost-tracking, evaluation overview/offline/online/datasets/experiments data model/CI-CD, scores overview/data-model, metrics overview, pinned 542dc4a) | A tracing and evaluation product's data model: traces, observations, sessions, scores (numeric/boolean/categorical) attached to traces or dataset runs, dataset items with expected output, experiments, token and cost tracking with model price tables, sampling | MIT | Score typing and naming, dataset/experiment data model, offline-vs-online evaluation split, cost attribution from usage plus price tables (budgets.md BUD-011) |
| OWASP Top 10 for LLM Applications 2025 | Eleven short papers on LLM application risks; we use LLM01 Prompt Injection, LLM05 Improper Output Handling, LLM06 Excessive Agency, LLM10 Unbounded Consumption | CC BY-SA 4.0 (pointer to the security department's copy; restated, never pasted) | The separation of system and untrusted context, tool permission table, output handling and bounded consumption rules in safety.md and budgets.md |
| OpenRouter API docs (quickstart, limits, provider selection, key management) | One example of a model gateway: per-key spending caps with `limit_reset`, `GET /api/v1/key` for `limit_remaining`, 402 with `error.metadata.limit_source`, 429 with rate-limit headers, `provider` routing object (`order`, `allow_fallbacks`, `data_collection`, `sort`, `ignore`, `require_parameters`), `usage.cost` in responses | Copyright OpenRouter, no reuse licence; notes only (`rubrics/vendor/openrouter-docs/NOTES.md`). The catalog's guardrails page returned 404 on 2026-10-07 | The two-guard budget model (local hard cap plus provider cap), the limit-source reporting rule, the provider controls in routing.md |
| Fleet's own records (`docs/PROVIDERS.md`, `docs/KPI-REPORT.md`, `state/local/board_decisions.jsonl`, `state/local/disputes.jsonl`) | What has been measured on this fleet: served provider/model per call, charged cost, timeouts, the budget guard and key caps, benchmark arms, lab records | Ours | The `[fleet]` rules and the KPI definition (cost per verified successful task) |

**What our fleet has today for agent ops.** The fleet already runs most of what this department would formalise, which is why
D17 is a policy-and-measurement department rather than a tooling build. Spend control is two-layered: a local monthly hard cap
(`MIX_BUDGET_HARD_CAP_USD`, raised by the owner to $30.00 on 2026-10-07) with per-task and per-objective caps that fail closed,
plus OpenRouter per-key caps (coding $15, debug $8, visual $8, eval $6) read through `limit_remaining` before dispatch, with 402
refusals surfaced with their `limit_source`. Telemetry is per call: charged cost, prompt/completion tokens, requested vs served
model and provider, latency and timeout, written append-only under `state/`. Routing is adaptive from measured outcomes, with
provider health exclusion after repeated failures, a four-arm benchmark and a learned policy, and the hierarchy fixed (board
models plan, evaluate and sign off; workers implement). Failure handling is bounded by guarded calls (20 minutes reasoning, 60
minutes implementation, diagnose then repair then retry once), paid API fallbacks are off by policy, and subscription runtimes
report service-supplied resets through `RuntimeAvailability` with Codex held to 80% of the weekly window and banked resets never
consumed automatically. Governance is on record: board decisions in `state/local/board_decisions.jsonl`, disagreements settled
by hypothesis-driven lab records in `state/local/disputes.jsonl`. What is missing, and what the checklists demand: a written
trace schema aligned to OTel GenAI names, versioned eval datasets per capability with a non-self grader, the cost-per-verified-
success KPI as the routing criterion with run ids behind every policy entry, a per-department tool permission table, the
failure-mode taxonomy on every failed task, content-capture and retention policy for telemetry, and checkpoint-based recovery
that never re-pays for evidenced steps.
