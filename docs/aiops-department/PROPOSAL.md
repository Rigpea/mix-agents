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

## 1. Same shape as the other departments

The AI operations department is a YAML pack (`mix_agents/departments/aiops/department.yaml`). The lead is `technical_manager`,
oversight is `technical_ceo`, and the board plans and judges as for every other department. It is a direct-build department: the
objective becomes one task of class `aiops` for `codex_builder` (GPT via Codex, in the task worktree); the planner may add
`coding_worker` or `senior_engineer`; no review tasks. The auditor role `aiops.auditor` runs on the shared `dept.auditor` capability
with `checklists/audit.md` appended. Minimum task cap is $0.50 and the task gets at least 16 rounds.

The plan rules say the objective is to make model-backed behaviour measurable, traceable, bounded in cost and safe: versioned eval
datasets in the repository (items with id, input, expected or rubric, tags), deterministic assertions first and model graders only
with a written rubric and a different model, run records with dataset version, prompt or config sha, model id, parameters, cost and
latency, traces with GenAI semantic-convention attribute names and no raw secrets or personal data, a cost budget that stops work
before overspend, tool allowlists, and tool output and retrieved content treated as untrusted data. The worker preface repeats
four of those rules (deterministic before model-graded, complete run records, no secret or personal data anywhere, a budget guard
before the first call) and names the checks command to run before finishing.

## 2. What proves an aiops task done (evidence the harness collects)

The evidence kind is `checks:aiops`: pytest in the worktree, then the one tool, then the auditor.

| Tool | Command |
|---|---|
| aiops-checks | `python -m mix_agents.departments.aiops.checks .` |

The checks module reads datasets under `evals/` (YAML, JSON or JSONL; a mapping's `items`, `tests` or `cases` list), run records
under `evals/runs/`, and every text file in the tree.

| Rule | Fires when |
|---|---|
| AIOPS-DATASET-UNREADABLE | a dataset file does not parse |
| AIOPS-DATASET-EMPTY | a dataset has no items |
| AIOPS-ITEM-SHAPE | an item is not a mapping |
| AIOPS-ITEM-FIELDS | an item lacks an id or an input (`input`, `vars` or `prompt`) |
| AIOPS-ITEM-NO-ASSERTION | an item has no expected value, assertion or rubric |
| AIOPS-DUPLICATE-IDS | two items share an id |
| AIOPS-RUN-UNREADABLE | a run record does not parse |
| AIOPS-RUN-FIELDS | a run record lacks dataset, model, cost or date |
| AIOPS-SECRET | a secret-looking string (OpenAI, OpenRouter, AWS, GitHub, Slack keys or a private key block) in a prompt, dataset, config or trace |
| AIOPS-NO-BUDGET | source makes model calls but no budget or cost cap is declared anywhere |

Every rule is material: a hit fails the task regardless of the auditor. The auditor then reads the changed files with `audit.md`,
whose material set adds the things a scan cannot see: a model grading its own output as the only gate, a grader that is the same
role as the model under test, calls without a budget check, tools without an allowlist, and tool output treated as instructions.
Reports land in `state/local/aiops_evidence/<objective>/<task>/attempt-N/audit.md` with the tool output.

## 3. Rules the owner's resources gave us (where they live)

- Evals: `checklists/evals.md` (promptfoo configuration guide, reference and getting started, MIT; Langfuse evaluation overview,
  offline and online, datasets, experiments data model, scores, MIT). Rule ids EVAL-xxx.
- Telemetry: `checklists/telemetry.md` (OpenTelemetry GenAI semantic conventions for spans, agent spans, metrics, events,
  exceptions and MCP, Apache-2.0; Langfuse observability data model, sampling, token and cost tracking). Rule ids TEL-xxx.
- Budgets: `checklists/budgets.md` (OpenRouter limits and key docs in notes only; Langfuse token and cost tracking). Rule ids BUD-xxx.
- Safety: `checklists/safety.md` (OWASP Top 10 for LLM Applications 2025 through the security department's copy: injection, output
  handling, excessive agency, unbounded consumption). Rule ids SAF-xxx.
- Routing: `checklists/routing.md` (OpenRouter provider routing in notes only; promptfoo model comparison; Langfuse experiments).
  Rule ids ROU-xxx.
- Audit: `checklists/audit.md`.

Vendored under `rubrics/vendor/`: `otel-genai-semconv` (10 pages of `docs/gen-ai/`, Apache-2.0), `promptfoo` (README and six
`site/docs/` pages, MIT) and `langfuse-docs` (14 pages under `content/docs/`, MIT; the docs repository, not the server). A pointer
instead of a copy: `owasp-llm-top-10/POINTER.md` names the security department's vendored OWASP LLM Top 10 (CC BY-SA 4.0,
restated, never pasted). Notes only: `openrouter-docs/NOTES.md` restates the facts the fleet relies on (per-key caps, the 402 with
`limit_source`, `usage.cost`, provider routing fields) because the pages show no reuse licence.

## 4. Measurement

One benchmark task, `config/bench_tasks/aiops_eval_harness.yaml` (category `aiops`, task class `aiops`, scoring `hidden_tests`,
16 rounds, 50 direct turns). The fixture is a one-function summariser behind an `LLM` protocol with a `FakeLLM`. The task asks
for a versioned dataset with at least eight items including two prompt-injection items, a runner that evaluates deterministically,
stops before the budget is exceeded and writes a run record with dataset, config sha, model, parameters, date, cost and per-item
latency, a `BudgetGuard`, a trace emitter using `gen_ai.*` attribute names with prompts redacted by default, and tests that spend
nothing. The hidden tests check the dataset shape and injection items, the budget stopping calls, the run record fields, the
trace attribute names and a clean checks run.

Run it with `uv run python scripts/fleet.py bench --suite depts5 --categories aiops --arms fleet`. Live run pending tonight;
results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

2026-10-07: built and committed (pack, six checklists, checks module, vendored sources with licences and pins, benchmark task,
checks tests in `tests/test_yaml_departments.py`). Deliberately not done: the checker does not verify that a grader is a different
model from the one under test (the auditor does), does not validate trace attribute names in code, and the fleet's own telemetry
is not yet rewritten to the GenAI conventions the checklist asks for. Notes-only source: OpenRouter docs. Unreachable on
2026-10-07: the OpenRouter guardrails page the catalog linked and two alternate paths returned 404, so guardrail facts in the notes
come from the limits, quickstart, key-management and provider-selection pages only. Langfuse docs live under `content/docs/`, not
the `pages/docs/` path the catalog gave.
