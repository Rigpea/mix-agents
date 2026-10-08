## Telemetry and trace checklist (agent operations)

Sources: OpenTelemetry GenAI semantic conventions (spans, agent spans, metrics, events, exceptions, MCP; Apache-2.0), Langfuse
observability docs (data model, sampling, token and cost tracking; MIT), fleet rules marked `[fleet]`. Telemetry must be
*truthful*: it records what the provider returned, not what the caller expected. Field names follow OTel GenAI where one exists.

### Trace schema (MUST)
- TEL-001 One trace per task (or objective) with `trace_id`; one span per model call, per tool call and per agent step; spans nest
  under the task. Span names follow the convention `{operation} {model}` (e.g. `chat gpt-5-mini`, `invoke_agent reviewer`,
  `execute_tool run_tests`).
- TEL-002 Every model-call span records: `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model` (the model
  actually served), `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, cached-token counts when supplied,
  `gen_ai.response.finish_reasons`, latency, and the fleet's `cost_usd` + `cost_source` (`gateway` | `computed` | `unknown`).
  `[fleet]` Missing usage is recorded as `unknown`, never estimated silently.
- TEL-003 Every tool-call span records `gen_ai.tool.name`, `gen_ai.tool.call.id`, argument size, result size, exit status and
  duration; arguments and results are stored only under the capture policy below.
- TEL-004 Errors use `error.type` (HTTP status, exception class, or `limit:<limit_source>` for gateway budget refusals), the span
  status is `error`, and retries are separate child spans linked to the original (never overwritten).
- TEL-005 Every span carries the routing context: capability, role, task class, task id, objective id, routing policy version,
  and whether the call was a fallback (`fallback_from`). Benchmark and lab calls carry `bench_id` / `dispute_id`. `[fleet]`

### Metrics (MUST)
- TEL-010 Emit at least: `gen_ai.client.token.usage` (histogram, by model/provider/token type), `gen_ai.client.operation.duration`
  (histogram), cost per call, and the fleet's derived metrics: cost per verified successful task, success rate, fallback rate,
  limit-refusal count by `limit_source`, timeout count, retry count. Per capability, per model, per day.
- TEL-011 Budget position (spent / cap, per key and per month) is a gauge the Manager reads before dispatch, derived from the same
  rows as the spend ledger, so the dashboard and the guard can never disagree. `[fleet]`

### Capture policy and privacy (MUST)
- TEL-020 Prompt and completion content is **opt-in** per environment (`MIX_TELEMETRY_CONTENT=off|hashed|full`); default `off`
  records sizes and hashes only. OTel keeps content out of spans by default; the fleet does the same.
- TEL-021 When content is captured, secrets are redacted before write (gitleaks-style patterns + known env names), and
  personal data in user-supplied inputs is masked or the row is sampled out. The redactor runs in the provider layer, which is the
  only layer that sees keys. `[fleet]`
- TEL-022 Sampling is declared and recorded on the trace (`sampling.rate`); error, timeout and budget-refusal traces are always
  kept (tail-based keep on error). Sampled-out traces still contribute cost and token counts to the ledger.
- TEL-023 Retention is finite and written down: raw traces N days, aggregated metrics longer; deleting a trace never deletes the
  spend row it produced.

### Truthfulness (MUST)
- TEL-030 Counts come from the response (`usage`), never from the request's estimate; when the provider omits `usage` the row is
  marked `usage_source: missing` and flagged in the run summary.
- TEL-031 A call that times out, is cancelled or is refused is still a row (with its partial cost if the gateway charged it);
  "no row" never means "no cost".
- TEL-032 The served `provider`/`model` from the response is what the row stores; the requested model is a separate field. A
  mismatch is normal (gateway routing) and is reported, not hidden. `[fleet]`
- TEL-033 Telemetry writes are append-only JSONL/SQLite under `state/`; a crash mid-task leaves the rows written so far, and
  recovery (see safety.md) reads them to avoid re-paying for finished steps.
