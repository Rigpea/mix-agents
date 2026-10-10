# Mix-Agents Architecture (living decision record)

Last updated: 2026-10-07. Keep this file current; it is the memory that
survives between Claude Code sessions. Append decisions with a date.

## 1. Objective

A multi-model software-development organization:

| Layer | Runtime | Role |
|---|---|---|
| Technical CEO | Claude Fable 5.1 via Claude Code (Codex top model optional) | architecture, hard decisions, security, major refactors, final escalation |
| Technical Manager | Claude Opus 5.5 via Claude Code (GPT/Codex optional) | decompose, task, select workers, review, retry/reassign, integrate |
| Senior engineer (optional) | Claude Sonnet via Claude Code | work too hard for cheap workers, not worth Opus/Fable |
| Worker fleet | Qwen (implementation), DeepSeek (debug/verify), Gemini (visual/UI) | token-heavy execution |

Routing objective: **cheapest available worker with a sufficiently high
demonstrated probability of completing the task correctly.** Codex is
optional; the system must run with Fable as sole CEO.

Control plane: Google ADK (state, workflows, delegation, parallelism,
retries, escalation, dependencies, budget-aware routing, availability,
human approval gates). LiteLLM is used only if it materially simplifies the
API-worker provider layer, and never for Claude Code / Codex subscription
runtimes.

## 2. Trust boundaries and resource classes

Two fundamentally different resource classes. They must never be conflated
in config, routing or telemetry:

1. **Subscription runtimes** (Claude Code, Codex CLI): invoked as local
   processes; usage-limited, not metered per token in dollars. Preferred
   for CEO/Manager/Senior roles. Hitting a limit yields a *reset timestamp*
   supplied by the service.
2. **API-backed workers** (Qwen, DeepSeek, Gemini, and *only if explicitly
   enabled* Anthropic/OpenAI APIs): metered in dollars; governed by our own
   hard budget guard.

Paid Anthropic/OpenAI API fallback is OFF by default and requires
`MIX_ALLOW_*_API_FALLBACK=true` plus a key. There is no silent fallback.

Each external provider is a separate trust boundary. Workers receive only
the files and tools scoped to their assignment; never `.env`, SSH keys,
cloud credentials, tokens, or unrelated repositories.

## 3. Budget guard (mandatory, provider-independent)

Decision 2026-09-30: **no provider in the fleet is trusted to hard-stop
spend.** See `docs/PROVIDERS.md` for the per-provider findings. Therefore:

- `budgets/` enforces a local hard cap (`MIX_BUDGET_HARD_CAP_USD`) and a
  per-task cap, computed from telemetry using `config/prices.json`.
- Every paid dispatch must pass the guard *before* the request is sent, with
  a conservative estimate (input tokens + max_tokens at output price).
- The guard is fail-closed: unknown price ⇒ refuse dispatch.
- The ledger lives in `state/local/spend_ledger.jsonl` (git-ignored).

## 4. Usage-limit handling (subscription runtimes)

On a usage-limit response: parse the *service-supplied* reset timestamp,
persist it in `state/`, mark the runtime unavailable, surface
`"<runtime> unavailable — usage resets at <local time>"`, queue tier-bound
tasks, continue other work, and reactivate exactly at the timestamp. If no
trustworthy timestamp exists: mark unavailable, say so, do not invent one,
do not poll aggressively.

## 5. Capability abstraction

Orchestrator requests capabilities (`coding_worker`, `debug_worker`,
`visual_worker`, `manager`, `ceo`), never vendor model IDs. `config/` maps
capability → ordered candidates; `routing/` later replaces static order with
measured success/cost/latency. No fabricated performance numbers are ever
stored; only measured ones.

## 6. Repository layout

See README. Deviations from the requested layout: code is one package
`mix_agents/` with the requested names as subpackages (importable without
path hacks); `scripts/` and `docs/` added so `config/` holds only
machine-read configuration.

Departments (2026-10-02): the pipeline is generic machinery; a department
pack (`mix_agents/departments/<name>/`) describes the function it performs:
roles and their prompts, plan roles, worker and Claude roles, reassign
chains, what counts as evidence, vendored rubrics and (design) the DESIGN.md
catalogue. `load_department("engineering")` is the pre-department fleet
exactly; `design` adds `design.extractor` / `design.frontend` /
`design.auditor`. Shared infrastructure (budget guard, router, telemetry,
sandbox, parallel waves, CTO escalation, receipts) is department-agnostic.
`mix_agents/agents/prompts.py` is a shim over the engineering pack.
Design plan: `docs/design-department/PROPOSAL.md`.

## 7. Decision log

- **2026-09-30** `mix-agents` initialised as its own git repo. Reason: the
  parent `~/Desktop` is itself a git repo (Acadia), so an un-isolated
  `.env` would have been visible to that repo's index.
- **2026-09-30** Alibaba region = **Singapore / ap-southeast-1**, not
  US (Virginia). US Virginia was activated first (nearest region) but the
  official budget docs state service-stop is not supported there. Singapore
  supports "stop when budget reached", free quota, and API-key-level
  budgets. Cost: Singapore list prices are ~2x Virginia for the same model;
  accepted for safety during the testing phase. Revisit once the local
  budget guard is proven (Phase 8).
- **2026-09-30** Primary Qwen coding worker = **qwen3-coder-flash**
  (console-verified in Singapore: $0.30/$1.50 per 1M in/out, 1M context,
  the only non-retiring Qwen coder model). `qwen3-coder-next`, `-plus`,
  `-480b`, `-30b` are all marked *Retiring*.
- **2026-09-30** Account-level $5/month budget with stop-on-reach saved in
  Singapore; effective from the 2026-10 cycle (current month not covered).
- **2026-09-30** API key creation blocked by account verification
  ("complete the account information or finish the safe mode process");
  owner action required. Key policy recorded in docs/PROVIDERS.md.
- **2026-09-30** Alibaba **Coding Plan rejected** for the fleet: it is a
  true hard-capped $50/mo subscription, but its terms restrict use to
  interactive coding tools and forbid automated/backend use.
- **2026-09-30** Phase order fixed: providers → abstraction → ADK →
  roles → routing → retries → limit handling → budgets → telemetry →
  eval harness → adaptive routing → dashboard → E2E reliability.
- **2026-09-30** Owner will NOT submit government ID to Alibaba. Official
  Model Studio docs state identity verification is required for
  pay-as-you-go, and the account is held by risk control
  (`RISK.RISK_CONTROL_REJECTION`), so **Alibaba Model Studio is on hold**
  pending the support ticket; if ID remains required it is dropped.
  Qwen models are open-weight, so "Qwen coding worker" does not require
  Alibaba: candidates are OpenRouter (prepaid credits, per-key credit
  limits, 5.5% purchase fee, hosts `qwen/qwen3-coder`) or another
  open-weight host. DeepSeek direct is prepaid-balance billing (a true
  hard stop) and needs no ID. Decision pending owner's choice.
- **2026-09-30** **Alibaba Model Studio DROPPED.** Owner declined ID
  verification. Cleanup done: both Model Studio API keys deleted (0/50),
  `QWEN_*` removed from `.env`; owner is closing the Alibaba Cloud account
  (self-service, Account Center → Security Settings → Close Account).
  Qwen models remain a candidate via other hosts (OpenRouter etc.).
  Next providers: DeepSeek direct (prepaid) and OpenRouter (prepaid).
- **2026-09-30** **OpenRouter adopted as the primary API-worker gateway.**
  Owner funded $50 prepaid (auto top-up OFF). Keys per role with monthly
  caps: coding $10, debug $5, visual $5, eval $5 (total $25; $25 reserve).
  A management key (30-day expiry) exists only for key administration via
  `scripts/openrouter_admin.py`; agents never see it. Every response's
  `usage.cost` feeds telemetry. Default routing prefs: `data_collection:
  deny`, `sort: price`; adaptive routing will override per task class.
- **2026-09-30** **Phase 2 done.** `providers/` (vendor-neutral types,
  OpenRouter adapter with injectable transport, 402/429/5xx mapping,
  secret redaction), `budgets/` (worst-case pre-flight reservation,
  project + per-task caps, fail-closed on unknown price, ledger is source
  of truth), `telemetry/` (ExecutionRecord with the required fields),
  `routing/` (static capability map, fall-through on provider errors,
  hard stop on budget errors). 22 unit tests on a fake transport; live
  smoke through the real router passed for all three worker capabilities.
  DeepSeek reasoning works with max_tokens ≥ 64; capability map sets 8192.
- **2026-09-30** **Phase 3 done: Google ADK control plane.** All agents are
  deterministic `BaseAgent`s (no Gemini key needed to run the fleet):
  `WorkerAgent` -> budget-guarded Router; `ClaudeRoleAgent` -> Claude Code
  subscription via the Claude Agent SDK; `FleetDirector` parses a JSON task,
  applies the human-approval gate, checks runtime availability, dispatches,
  and records the task in the SQLite `TaskStore`. Session state is the bus
  (`task`, `task_result`, `approvals`, `runtime_status`). `adk web
  mix_agents/orchestrator` works via `orchestrator/agent.py`.
- **2026-09-30** **Usage-limit handling implemented from service data.** The
  installed Agent SDK (0.2.163) emits `RateLimitEvent` with
  `RateLimitInfo{status, resets_at, rate_limit_type}`. `status=rejected`
  -> `RuntimeLimited(resets_at)` -> `RuntimeAvailability.mark_limited` ->
  task `waiting_runtime` with the human message "<runtime> unavailable —
  usage resets at <local time>". A limit without a timestamp becomes
  `unknown_reset` and is reported as such, never estimated. Reactivation is
  exact: `available()` flips back when `now >= resets_at`. (Note: the
  docs-based research report claimed no structured reset field exists; the
  installed SDK source disproves that, so the adapter uses the field and
  keeps the no-timestamp path as fallback.)
- **2026-09-30** **Subscription auth path verified.** Headless `claude -p
  ... --output-format json` with no `ANTHROPIC_API_KEY` in the environment
  succeeded (subscription OAuth). The adapter strips `ANTHROPIC_API_KEY`
  from the subprocess unless `MIX_ALLOW_ANTHROPIC_API_FALLBACK=true`.
  `total_cost_usd` from the CLI/SDK is a client-side estimate
  (`cost_source=subscription`) and is never charged to the API budget.
  Policy note for the owner: Anthropic's SDK docs say third-party
  developers may not offer claude.ai login/rate limits *to their users* via
  Agent-SDK products; this fleet is the owner's own tooling on the owner's
  own login. Revisit before ever exposing it to other users.
- **2026-09-30** Live E2E through the ADK runner: coding_worker task ->
  qwen3-coder-next via Parasail ($0.0000176); senior_engineer task ->
  claude-sonnet-5-5 on subscription (nominal $0.064, not billed).
- **2026-10-01** **Phase 4 done: agent roles + Manager loop.** `agents/prompts.py`
  holds role prompts and two strict-JSON contracts (decompose, review).
  `agents/manager.py::ManagerAgent` (ADK BaseAgent) runs an objective:
  decompose on the Manager runtime -> dependency-ordered dispatch to
  worker/senior sub-agents (upstream outputs are injected into dependent
  prompts) -> review -> accept | retry (same role, reviewer feedback and
  prior output included) | reassign (chain in `config/policies.yaml`) |
  escalate (CEO runtime, only for the allowed reasons; other reasons are
  refused and turned into a retry). Budget stops and runtime limits end the
  objective immediately with the clear status. `FleetDirector` routes
  `{"objective": ...}` requests to the Manager. The Manager never
  implements anything itself and runs with no tools (`allowed_tools=[]`).
- **2026-10-01** Policy knobs are operating rules, not statistics:
  max 2 retries/task, acceptance threshold 0.7, chain coding->senior,
  debug->coding->senior, visual->coding->senior; senior failure -> CEO.
- **2026-10-01** **Phase 5 done: scoped tool permissions + real edits.**
  `tools/sandbox.py`: per-objective git worktree (`state/local/worktrees/<obj>`,
  branch `mix/<obj>`) or temp repo; path confinement (no absolute paths, no
  traversal, deny-list for .env/.git/keys); change tracking via git; clean
  subprocess env (no inherited secrets). `tools/worker_tools.py`: four
  tools for API workers (list_files, read_file, write_file, run_command with
  an allow-list of programs and no shell operators), output truncation, and
  counters for tool calls, files changed and pytest results.
  `Router.complete_with_tools`: our own tool-call loop over OpenRouter; each
  round is a separate budget reservation under the task id so the per-task
  cap bounds the loop; capped rounds. `WorkerAgent` uses it when the task
  carries a sandbox and adds files/tests/diff to the result and telemetry;
  `ClaudeRoleAgent` runs the senior in the sandbox with `acceptEdits` and a
  minimal allowed-tool list (Read/Edit/Write/Glob/Grep/pytest). The Manager
  passes diff + test evidence to the reviewer and instructs it to judge
  evidence, not the worker's summary. The CEO never gets a sandbox.
  Decision: API workers get tools via our loop (vendor-neutral, auditable),
  not via any vendor agent framework.
- **2026-10-01** Live Phase 5 run (temp sandbox): one coding task,
  qwen3-coder-next made 3 tool calls, wrote palindrome.py + test file, ran
  pytest (3 passed), Manager accepted 0.95; task cost $0.00078; independent
  pytest in the sandbox confirmed 3 passed. Telemetry writes one record per
  tool-loop round plus an aggregate record that carries files/tests.
- **2026-10-01** **Phases 6-7 done: retries/escalation hardening + limit scheduling.**
  Router retries transient provider errors (429, 5xx, network) on the same
  candidate with capped exponential backoff (`provider_retry` in
  policies.yaml: 3 attempts, 1s base, 20s max) before falling through;
  permanent 4xx errors and 402 never retry. `orchestrator/scheduler.py`
  resumes `queued` and `waiting_runtime` tasks: it dispatches only when the
  runtime's service-supplied reset has passed, sleeps until the earliest
  known reset clamped to [60s, 30min], and stops (reporting the runtime)
  when a reset is unknown rather than polling. `scripts/fleet.py` CLI:
  status / task / objective / schedule. Live check: a normal SDK call
  returned `RateLimitInfo{status: allowed, rate_limit_type: five_hour,
  resets_at: <epoch>}`, so the parsed field is real service data.
  Escalation reasons remain gated by policy (Phase 4).
- **2026-10-01** **Phases 8-9 done: budget hardening + telemetry store.**
  Budget: a third cap, per objective (`MIX_BUDGET_PER_OBJECTIVE_CAP_USD`,
  default $1), accumulates across all tasks of an objective; the ledger
  records `objective_id`. Before dispatch the router also checks the
  gateway's own remaining credit on the role key (`budgets/openrouter_keys.py`,
  GET /api/v1/key, 60s cache, stale-on-failure) and refuses locally if the
  worst-case estimate exceeds it, so a 402 never happens mid-task. Caps now:
  project $5, objective $1, task $0.25, plus OpenRouter per-key monthly caps.
  Telemetry: `telemetry/store.py` (SQLite, same write/read interface) is the
  single store for API and subscription executions; queries: summary by
  (capability, model), by task class, by objective, recent; the Manager's
  verdict/score is attached to the task's execution row. `fleet.py report`
  prints measured success rate, cost, latency, tests and reviewer score per
  model. These measured rows are what Phase 11 adaptive routing will read;
  no synthetic numbers exist anywhere.
- **2026-10-01** **Phases 10-11 done: evaluation harness + adaptive routing, closed loop.**
  `eval/harness.py` runs real tasks (`config/eval_tasks/*.yaml`: setup files,
  prompt, HIDDEN pytest file) per candidate model in a temp sandbox through
  the eval key; score = hidden tests passed / total; results are telemetry
  rows with `source=eval`; hung tests count as failure. `routing/adaptive.py`
  reorders candidates from measured rows (eval + fleet runs with Manager
  verdicts): Laplace-smoothed success, a model is QUALIFIED at n>=5 and
  p>=0.8, qualified models ordered by measured cost, unqualified ordered by
  measured success (failures sink), 10% exploration of under-sampled
  candidates, static order when there is no data. Per-round tool-loop rows
  are tagged `source=round` and excluded from ranking and reports.
  **The loop feeds back in two ways:** (1) `Router.candidates()` consults
  the ranker per task class, so evals change which model gets the next
  task; (2) `agents/lessons.py` stores Manager rejection feedback and eval
  failures per (capability, task_class) and injects the most frequent ones
  into the worker system prompt for the next task of that kind.
- **2026-10-01** First measured findings (5 tasks, 3 models, $0.0169 total):
  qwen3-coder-next 5/5; deepseek-v4.1-flash 5/5 and 2-3x faster on coding;
  qwen3-coder-30b-a3b 0/5 — it answered in prose with zero tool calls on
  coding tasks and left an infinite loop on the debug task. Routing effect:
  coder-30b sank to last for coding; deepseek-v4.1-flash moved to second and
  will be preferred on cost once it reaches 5 samples. Lessons recorded.
- **2026-10-01** **Phase 12 done: command center.** `dashboard/server.py`
  (FastAPI, `fleet.py dashboard`, http://127.0.0.1:8765) serves one page that
  polls `/api/state` every 3s. Three floors (CEO / Management / Workers) show
  agent cards from a new `activity` table that the agents themselves write at
  start and end (role, model, status, assignment, elapsed, tool calls or
  turns, cost or "subscription"). Tiles: project spend vs cap with reserved
  amount, per-task/objective caps, agents active, subscription runtime
  limits with the service reset message, task counts. Sections: cost per
  model (single-hue bar, aggregated per model), measured outcomes per model,
  adaptive routing order with n/p/cost, lessons, recent tasks. Status
  colours ship with text labels; palette validated for light and dark via
  the dataviz validator. No value on the page is computed outside the
  telemetry store, task store or ledger.
- **2026-10-01** **Phase 13 done: end-to-end reliability.** `reliability/`
  holds (a) `invariants.py`: no reservation leaks; project, task and
  objective caps respected in the ledger; ledger == telemetry API cost
  (rounds vs aggregates reconciled); subscription rows never carry API
  cost; no unknown or stuck task status; no stale "running" activity;
  runtime availability rows consistent. (b) `scenarios.py`: ten offline
  scenarios that drive the real FleetDirector/Manager/Router/guard/stores/
  scheduler with injected faults and scripted LLMs: provider outage with
  retry, provider down with fall-through, budget stop mid-objective,
  gateway 402 final, usage limit with exact-time resume, unknown reset
  without polling, review rejection cycle (feedback carried, stats and
  lessons updated), reassign then escalate to CEO, approval gate, and a
  10-objective soak. They run in the test suite and via `fleet.py
  reliability`; `--live N` adds N real objectives and checks the same
  invariants on the real stores for the soak window.
- **2026-10-01** Reliability runs found and fixed a real defect: the
  Manager's verdict was being attached to the Manager's own review row
  (same task id, written later) instead of the worker's row, so adaptive
  routing never counted rejections. `set_verdict` now targets the
  executing role's row and never a per-round row; regression test added.
  Also repaired one legacy task whose pre-tagging per-round rows double
  counted against the ledger; global invariants now hold on the real store.
- **2026-10-01** Live soak: 3/3 objectives succeeded, $0.00802 API spend,
  soak-window ledger == telemetry ($0.012360 incl. rounds), zero
  violations. All 13 phases of the plan are implemented; 88 tests.
- **2026-10-01** **Entry point (`fleet.py chat`).** Each prompt goes to the
  cheapest layer that can handle it: a *front desk* capability (qwen3.7-flash,
  $0.03/$0.13 per 1M; read-only repo tools when `--repo` is attached) answers
  questions and decides whether the prompt is a BUILD request. Only then is
  an objective opened (Opus plans/reviews, workers implement, CEO only via
  gated escalation). While an objective runs, the agents' activity rows are
  streamed as status lines ("which LLMs are running"). Every prompt ends
  with a receipt computed from the telemetry rows it produced: calls, input/
  cached/output tokens and API cost per (runtime, role, model); subscription
  usage shown as nominal cost (not billed); the list of LLMs that ran.
- **2026-10-01** **Two frontier-leak fixes found by the first live chat
  build.** (1) The Manager's plan assigned a task directly to
  `technical_ceo`; `Plan.parse` now coerces any role outside
  {coding_worker, debug_worker, visual_worker, senior_engineer} to
  coding_worker and reports it. The CEO is reachable only through the
  policy-gated escalation path. (2) A Claude role without a sandbox inherited
  Claude Code's default tool set (Fable ran 5 turns browsing our own working
  directory); non-sandbox Claude calls now get `allowed_tools=[]`. CEO and
  Manager turn caps set to 8 and 6. Also fixed: Manager rows were not
  attributed to their objective (`parent_task_id`), and subscription rows now
  record `nominal_cost_usd`.
- **2026-10-01** **Honest cost assessment (measured, objectives so far).**
  Fable (CEO): 0 calls in normal operation. Opus (Manager): 15 calls on 6
  objectives, all plan/review, never implementation; per call ~10k (decompose)
  to ~15k (review) *cached* input tokens come from the Claude Code harness
  context, plus ~300-1200 output tokens; billed to the subscription, not the
  API. Workers: ~60k in / ~7k out tokens for $0.0127 total API cost. So the
  structural goal holds (frontier models never implement; Fable idle), but the
  biggest frontier consumer is now the Manager's per-task review (10 of 15
  calls). Next cost lever: a cheap first-pass reviewer with Opus only for
  final acceptance or disagreement, and batching reviews per objective.
- **2026-10-01** **Escalation redesigned: the CEO advises, never executes.** The
  first live chat build showed the Manager escalating a trivial task to Fable
  on the first attempt under an allowed reason, and the old loop then made the
  CEO the task's executor (6+ minutes of Fable per task). Now: escalation is
  accepted only for an allowed reason AND after the worker tier has had a
  retry (attempt >= 2; `security_sensitive` may escalate at once), at most
  once per task. The CEO gets one tool-less call (<250 words: decision +
  constraints) recorded as task_class `escalation`; the decision is injected
  into the worker's next attempt as feedback and the same tier (or senior)
  implements it. When the reassign chain is exhausted the CEO advises once and
  the highest tier gets one final attempt; then the task fails. Covered by
  tests and the `reassign_then_escalate` reliability scenario.
- **2026-10-01** **Review-spiral fixes (from the second live chat build, which
  failed after 7 attempts and ~$1.50 nominal subscription usage).** Root causes
  and fixes: (1) the reviewer instruction demanded a test run for every task,
  including tasks whose tests were a separate later task -> the Manager
  rejected correct diffs; the instruction now says executed=0 is expected when
  the task does not include tests, never reject for evidence the task was not
  asked to produce, and the reviewer cannot read files. (2) Evidence was only
  collected for API workers; `tools.collect_evidence` now runs the workspace
  tests itself after ANY sandboxed task (worker or senior) and reports
  `tests_run_by=harness`, so the reviewer judges facts the agent cannot
  fake or forget. (3) The senior's allowed Bash patterns did not match
  `python3 -m pytest`; widened. (4) Reasoning roles (Manager, CEO) ran with
  our repository as cwd and could still Read it; they now run in an empty
  scratch dir with `tools=[]` plus an explicit disallow list. (5) A hard cap
  of 4 attempts per task across all tiers (`max_attempts_per_task`) bounds
  the worst case. Reviewer calls per task are therefore <= 4.
- **2026-10-01** **Same prompt, after the fixes (measured):** objective
  succeeded in 112s, 3 tasks (impl, tests, verification), first-try accepts
  except one retry. Fable: 0 calls. Sonnet: 0 calls. Opus: 5 calls (1
  decompose + 4 reviews), ~11k cached tokens TOTAL (vs ~214k before: running
  reasoning roles tool-less in an empty scratch dir removed the Claude Code
  repository context from every call), 3.5k output. Workers: $0.0077 API.
  Nominal subscription usage fell from ~$1.50 (failed) to ~$0.26 (succeeded).
- **2026-10-01** **Phase A (overnight): long-task capability.** Workers get a
  tool loop in the sandbox (list/read/search/find/edit_file/run_command,
  allow-listed, clean env), a repo map in every prompt, and the harness runs
  the tests itself after every sandboxed task (`collect_evidence`). Review is
  two-tier: a cheap screener (reviewer capability) first, Opus only confirms
  accepts; rejections never reach Opus. Reviews may add follow-up tasks; an
  integration run of the whole suite triggers bounded replanning. Objectives
  checkpoint every step and resume by id. Budget profiles small/medium/large
  bound tasks, rounds, replans and dollars (profile cap can only tighten the
  global cap). Measured on the Stack prompt: 67 s, Opus 4 calls, ~$0.149
  nominal, $0.0045 API (vs 112 s / $0.26 nominal before two-tier review).
- **2026-10-01** **Phase B: benchmark harness + learned policy.** 33 tasks in
  `config/bench_tasks/` (12 coding with hidden tests, 10 maths with verified
  exact answers, 6 explanation and 5 design rubrics judged blind by Opus).
  Four arms run the same task: `fleet` (this pipeline), `fable_direct`,
  `opus_direct` (one tool-less subscription call each), `worker_direct` (one
  cheap model, no manager). Per run we record pass, score, API dollars,
  nominal subscription dollars, frontier tokens, cheap tokens, latency and
  the per-LLM lines; the blind judge's own tokens are a measurement cost and
  are excluded from the arm's totals. `bench/learn.py` writes
  `config/learned_policy.yaml`: for each task class, with >= 3 runs per arm,
  if the pipeline trails the best frontier arm by >= 0.25 pass-rate points the
  class is routed up (coding classes -> `prefer_role: senior_engineer`, Q&A
  classes -> `answer_tier: frontier`); the override is removed when later
  data closes the gap. The Manager applies `prefer_role` when validating
  plans; the chat front desk and the bench Q&A path apply `answer_tier`.
- **2026-10-01** **Provider health (found by the benchmark).** With OpenRouter
  `sort: price`, deepseek-v4.1-flash was served by a host averaging 34 s per
  call (max 291 s) while two other hosts averaged 2.1 s at near-identical
  price; the first night1 objective had made no progress in 17 minutes.
  `routing/provider_health.py` reads per-host latency from telemetry (last 7
  days, API rows incl. tool rounds) and, for hosts with >= 5 calls, excludes
  any whose average is > 5x the fastest host's and > 10 s, by sending
  `provider.ignore` on the request. With no data nothing is excluded. Visible
  in `fleet.py routing`. Price sort is kept; this only removes outliers.
- **2026-10-01** **Phase C: report.** `mix_agents/dashboard/static/report.html`
  (served at `/report`, snapshot built to `docs/report/index.html` by
  `scripts/build_report.py`) explains every component and why it exists, the
  prompt flow, the benchmark tables (pass rate, cost, frontier tokens per
  arm), a plain-language reading of each category's result generated from the
  numbers, the learned policy and lessons currently in force, and
  telemetry totals. Nothing on the page is typed in by hand.
- **2026-10-01** **Phase D: continuous improvement.** `fleet.py improve`
  samples tasks per category, runs fleet + worker_direct (+ frontier arms
  with `--frontier`), re-learns the policy, prints pass-rate deltas, runs the
  offline reliability suite and rebuilds the report. It is meant to be run on
  a schedule; every cycle adds evidence to the ranker, lessons and policy.
- **2026-10-01** **Tool-loop elision (found by the benchmark).** The flatten
  objective passed its hidden tests but spent 301k cheap tokens / 270 s, 10x
  a lone worker, almost all in one 22-round test-writing task: every round
  re-sends the whole conversation, so cost grows quadratically with rounds.
  `ToolLoopPolicy` (config `tool_loop`): tool outputs older than 4 rounds and
  longer than 600 chars are replaced by a placeholder that says how much was
  elided and that the tool can be re-run; assistant messages and tool calls
  are never touched. Also noted: the Manager's review rejections on that
  task were legitimate (a real `flatten({})` bug), so the loop paid for
  correctness, not for churn.
- **2026-10-01** **Benchmark hygiene.** Two coding prompts were ambiguous
  (eventbus handler signature; roman non-canonical numerals) and one arm
  failed on the ambiguity rather than on capability. Prompts clarified;
  results are never edited: `config/bench_notes.yaml` attaches a visible
  caveat to the recorded run and the task is re-run in a later suite. Failed
  hidden-test workspaces are now retained under
  `state/local/bench_failures/<suite>/<task>__<arm>/` so causes are read, not
  guessed. The cheap-worker arm's summary row is now written to telemetry
  with its measured score (same contract as the eval harness), so benchmark
  outcomes feed the adaptive ranker.
- **2026-10-01** **Rubric judge deducts for material errors.** On night1 the
  blind judge wrote "covers every item, but has technical errors" and still
  scored 1.0, because rubric scoring was pure coverage. The judge now also
  lists material technical errors (wrong statements an engineer would act on;
  not style, omissions, or alternative valid designs) and each costs 0.2 on
  top of coverage (floor 0). Night1 results stay as recorded (all arms were
  scored the same way inside that suite); later suites use the new scorer.
  Known limit of rubric scoring, kept on purpose: an answer that solves the
  task by a different valid design can score low (Opus alone on
  design_migration chose a compatibility view and scored 0.4). The rubrics
  state the intended approach; the score measures agreement with it.
- **2026-10-01** **Suite night1 measured (33 tasks x 4 arms = 132 runs, 23:56-01:46).**
  Pass rates: pipeline 29/33 (88%), Fable alone 32/33, Opus alone 32/33, one
  cheap worker alone 27/33. Per arm totals: pipeline $0.13 API + ~$2.54
  nominal subscription, 162k frontier tokens; Fable alone ~$7.94 nominal,
  1.04M frontier tokens; Opus alone ~$3.11 nominal, 897k frontier tokens;
  worker alone $0.06 API, 0 frontier tokens. By category: coding+debugging
  (12 hidden-test tasks) pipeline 12/12, Opus 12/12, Fable 11/12, worker
  10/12; design (rubric) Fable 5/5, worker 5/5, pipeline 4/5, Opus 4/5;
  explanation all arms 6/6 (avg rubric 0.83 pipeline vs 0.97 frontier);
  maths Fable/Opus 10/10, pipeline 7/10, worker 6/10. Of the pipeline's 4
  failures, 3 were the maths token-cap harness bug (caveated, re-run in
  night1-fix with the fix) and 1 a design answer missing rubric items. Of the
  frontier arms' 2 failures, 1 was a prompt ambiguity and 1 a valid
  alternative design the rubric did not credit. Reading: on code, the
  pipeline reaches frontier correctness at ~20% of the frontier tokens, but
  its nominal subscription cost per task is about equal to Opus alone and it
  is ~4x slower; on short Q&A the cheap tier is adequate for explanations and
  maths (once the cap bug is fixed) and slightly weaker on design. The levers
  now in place for the next suites: evidence-backed auto-accept, tool-loop
  elision, provider health, Q&A scores feeding the ranker.
- **2026-10-01** **Suite night2-levers (A/B, 12 coding+debugging tasks, pipeline
  arm) with evidence-backed auto-accept + tool-loop elision + provider health
  on:** pass 12/12 -> 12/12; nominal subscription per task $0.212 -> $0.106;
  frontier tokens 13.5k -> 9.1k; latency 189 s -> 132 s; API $0.0090 ->
  $0.0077. The pipeline is now below Opus alone on nominal cost ($0.168) at
  equal correctness with ~15% of its frontier tokens. `review.auto_accept:
  evidence` is the default from here. One objective (wordwrap) hit the
  attempt cap over an edge case the prompt leaves open although hidden tests
  pass; the review prompt now says to flag, not reject over, an
  interpretation the acceptance criteria never specified.
- **2026-10-01** **Improve cycle 1 (`fleet.py improve --sample 1`, under normal
  budget caps) ran end to end:** 5 sampled tasks x (fleet, worker_direct),
  learn, 10/10 reliability scenarios, report rebuilt. It found two more
  defects. (1) Benchmark baseline: a task's starting files were written after
  the sandbox's base commit, so evidence diffs showed them as new files and a
  diagnose-only task with a "no files modified" criterion was rejected 4
  times, each attempt re-running a hanging test for 120 s (826 s total).
  Fixed: `Sandbox.commit_baseline()` after setup. (2) Judge calibration: the
  v2 judge charged 0.2 for every listed error, uncapped, and its own notes
  called them "minor inaccuracies"; complete answers scored 0.2-0.4. v3
  grades each error material/minor; only material errors cost 0.2, capped at
  0.4, so coverage stays the main signal. Every result carries a `scorer`
  tag and the learner compares rubric runs scored the same way only; v2 runs
  are caveated and excluded from learning. Suite night2-qa-v3 re-runs design
  and explanation on all four arms under v3.
- **2026-10-01** **Suite night2-qa-v3 (design + explanation, 4 arms, judge v3).**
  Design: Opus 4/5 (0.88), Fable 3/5 (0.76), DeepSeek worker alone 3/5
  (0.76), pipeline front desk (qwen3.7-flash) 0/5 (0.52). Explanation: Opus
  and Fable 6/6, DeepSeek alone 5/6, front desk 4/6. Reading: the cheap
  tier is not the problem; the cheapest cheap model is. Changes: learned
  policy routes design to the frontier tier; ranker success bar 0.5 -> 0.8
  (benchmark pass bar); `model_stats(None, task_class)` lets a model's
  class-level evidence transfer across capability labels (basis
  `model_class`), so the front desk ranks DeepSeek first on design from the
  benchmark arm's evidence. Next cycles measure whether the front desk on
  DeepSeek closes the gap enough to bring design back to the cheap tier.
- **2026-10-01** **Improve cycles 2-4 (pipeline 5/5 each, reliability 10/10)
  and one more lever.** The cache-bug objective passed but its verification
  task ran out of tool rounds twice and was blindly retried each time: 3
  attempts, 28 rounds, 218k cheap tokens, although the harness showed its
  tests passing after the first attempt. The Manager now sends a
  round-exhausted attempt to review when the harness evidence is green
  (files changed, tests executed, none failing) and tells the worker, when it
  does retry, to do the work in fewer steps and run the tests once.
- **2026-10-01** **Learned policy oscillation fixed.** With design routed to the
  frontier tier, the Opus-answered pipeline runs counted as pipeline passes,
  the gap fell under the margin and the policy flipped design back to cheap
  (which then failed). Benchmark results now carry `tier` (which tier
  answered a fleet Q&A run; older rows inferred from nominal subscription
  cost), the answer-tier decision uses only cheap-path runs
  (`fleet_cheap` bucket), and flipping back requires gap <= MARGIN - 0.10.
- **2026-10-01** **Cycle 7 failures and fixes; cycle 8 confirms.** (1) A fix task
  was accepted incomplete; the following test task wrote correct tests that
  exposed it and was rejected 4x for "tests failing" (Sonnet reassignment,
  124k frontier tokens, attempt cap, objective failed; the lone worker
  passed). Review rule added: tests that fail because of an earlier task's
  code are accepted with a follow-up fix task. (2) Exploration tried a
  coding model on a maths question and it guessed wrong; the screener cannot
  check arithmetic. `tools/compute.py`: quantitative questions are answered
  in a scratch sandbox with write_file + run_command (python), used by the
  chat front desk and the benchmark's pipeline arm (task_class
  maths_reasoning). Cycle 8: pipeline 5/5; computed fib-mod answer 5 s / 1.5k
  tokens vs 141 s / 25k for the reasoning worker.
- **2026-10-01** **Verification tasks were the cost sink.** In cycles 4, 7 and 10
  the most expensive step of a coding objective was a Manager-planned
  "verify against the spec and run the suite" task: open-ended re-running,
  round exhaustion, blind retries, a reassign to deepseek-v4-pro ($0.045,
  247 s) on a task the integration run already covers. Two changes: the
  decompose prompt forbids separate verify/run-the-suite tasks (the harness
  runs the whole suite after the last task and re-plans on failure), and a
  round-exhausted attempt is judged on green tests alone
  (`evidence_green`: tests executed, none failing) since a verification
  task legitimately changes no files; skipping the Opus confirmation still
  requires changed files (`evidence_backed`). Improve cycles now sample the
  least-measured task per category so coverage widens.
- **2026-10-01** **Measured effect of removing planned verification tasks
  (improve cycles 1-10 vs 11-13, coding/debugging objectives, pipeline arm):**
  pass 90% -> 100%; nominal subscription per objective $0.116 ->
  $0.077; frontier tokens 14639 -> 5674; cheap tokens
  139459 -> 82961; latency 243 s -> 99 s. Kept.
- **2026-10-01** **Exploration made rare once a leader is qualified.** The
  ranker's 10% exploration put a coding model on a maths question (cycle 7,
  wrong) and on an explanation (cycle 14, 0.6) while a qualified leader with
  p >= 0.87 was available. `adaptive_routing.explore_rate_when_qualified`
  (0.03) now applies whenever a qualified candidate exists; the full
  `explore_rate` applies only when nobody is qualified yet.
- **2026-10-01** **Verification pass for cheap answers (`entry/verify.py`).** The
  cheap path's explanation/design misses were material errors (wrong lock
  level, a snippet that deletes the key on any exception) that the lenient
  "is this complete?" screener accepted (explanation cheap path 79% vs
  frontier 100% after 17 cycles). A cheap reviewer now lists material errors
  with the judge's definition and the answering model revises once to fix
  exactly those; used by the chat front desk (explanation, design) and the
  benchmark's pipeline arm. One or two cheap calls, no frontier tokens.
- **2026-10-01** **Test-writing tasks cannot change the code under test
  (enforced, not asked).** Cycle 18: a test writer told "do NOT modify
  cache.py" rewrote it three times to make its own tests pass, was rejected
  each time and reassigned to Sonnet (189k frontier tokens, $0.42 nominal
  on one objective). The WorkerAgent now discards any non-test edits made
  by a `test_writing` task before collecting evidence (`Sandbox.revert`,
  `is_test_path`: test_*.py, *_test.py, conftest.py, tests/), notes the
  reversion in the test output, and the prompt states the rule. Failing
  tests then expose the bug and the review rule adds a fix task; covered by
  an end-to-end test with the fake clients.
- **2026-10-01** **Regression from the test-writing guard, caught by cycle 20.**
  The guard reverted an untracked file created by an earlier task (revert
  of an untracked file deletes it): csvstats.py ended up empty and the
  objective failed. Fix: `_checkpoint_before_task` commits the workspace
  before every sandboxed task (worker and senior), so `revert` restores
  the pre-task state and each task's diff/changed_files are its own; the
  guard runs before the harness test run so evidence reflects the original
  code. Covered by a regression test; the affected run is caveated.
- **2026-10-01** **Cheap Q&A answers come from a full "answer fully" call.**
  After 22 cycles the same model (deepseek-v4.1-flash) scored 91% on
  explanations as a lone "precise expert" but 79% through the pipeline's
  terse front-desk persona; the misses were omissions. `ANSWER_SYSTEM` now
  drives the answering call in the benchmark's pipeline arm and the chat
  front desk (classification stays a separate JSON call), and the
  verification revision no longer asks for concision.
- **2026-10-01** **Long-task benchmark, suite long1 (8-module job queue, 17
  hidden tests, all four arms):** pipeline 17/17, 9.0 min, $0.243 nominal,
  13k frontier tokens (one Opus plan call; all six tasks accepted on evidence),
  409k cheap tokens; Opus alone 17/17, 2.8 min, $0.80, 174k frontier; Fable
  alone 17/17, 3.2 min, $1.86, 287k frontier; cheap worker alone 17/17, 5.3
  min, $0.063 API, no frontier. The task was solvable by every arm, so it
  measures cost and time, not correctness. Caps were raised for this suite
  with the user's authorisation (hard $15, objective $8, task $2).
- **2026-10-01** **Parallel execution of independent tasks.** The long-task
  benchmark showed the pipeline 3x slower than Opus alone because plan tasks
  ran one after another. `manager.parallel_tasks` (default 1 = unchanged)
  and the profile field `parallel` (large: 3) let the Manager run the first
  attempt of up to N ready worker-tier tasks concurrently, each in a
  private detached worktree forked from the sandbox HEAD
  (`Sandbox.fork/patch/apply_patch`). Results are merged back one at a time
  in plan order from a checkpoint commit, evidence is re-collected on the
  merged state, and the usual screener/Opus review, retry and reassign path
  follows (`_run_task(first_result=...)`). A patch that does not apply
  cleanly sends that task through the normal sequential path. Worker
  execution is factored into `execute_worker_task`, shared by the ADK
  WorkerAgent and the wave so telemetry is identical. Tests: measured time
  overlap of the two first attempts, conflict fallback, sequential default.
- **2026-10-01** **Provider errors mid-loop no longer abort an objective.** In
  suite long2 the pipeline had completed five of six tasks when a provider
  returned 400 in a later round of a follow-up task; the error escaped the
  tool loop, the ADK run, and the benchmark scored the objective 0 without
  running the hidden tests. Now a `ProviderError` in a later round ends that
  attempt as a failed record (the Manager retries or reassigns, possibly on
  another model), `execute_worker_task` turns any remaining provider error
  into a failed payload, and the benchmark scores the workspace even when an
  arm ends in error, so partial work is measured. The affected long2 run is
  caveated and the pipeline arm re-run.
- **2026-10-01** **Parallel wave, second iteration (after the first live run
  failed).** Suite long-par, job queue: 15/17 and the objective failed at
  the attempt cap after 20 minutes and 168k frontier tokens. Two defects:
  forks were taken from HEAD while the previous task's work was still
  uncommitted (so wave tasks built against an incomplete tree and a patch
  did not apply), and all wave patches were applied before any review, so
  the CLI task was judged on a sibling test-writing task's failing tests.
  Now the sandbox is checkpointed before forking, and each wave task is
  merged, evidenced and reviewed one at a time in plan order
  (`_merge_wave_result`). Also observed: Opus plans near-chains, which
  caps the available parallelism; the decompose prompt now asks for
  depends_on only on true import dependencies.
- **2026-10-01** **Long tasks, measured (suites long1, long2, long-par2).**
  Pipeline with parallel v2: job queue 17/17 in 4.9 min ($0.237 nominal,
  12.7k frontier tokens; sequential was 9.0 min at the same cost), KV store
  14/14 in 9.8 min ($0.52, 29k). Opus alone: 2.8 / 2.4 min, 174k / 203k
  frontier tokens, $0.80 / $0.60. Fable alone: 287k / 732k tokens, $1.86 /
  $2.35. Lone cheap worker: 17/17, then 13/14 after 60 rounds. Medium
  profile now runs 2 tasks in parallel, large 3.
- **2026-10-01** **Long task 3 (dependency resolver, suite long3) and phase close.**
  Pipeline 11/11, 10.0 min, $0.485, 25k frontier tokens; Opus alone 11/11,
  3.0 min, $0.84, 221k; Fable alone 11/11, 6.0 min, $2.70, 439k; lone
  worker 7/11. Three long tasks total: pipeline 42/42 at 7-14x fewer
  frontier tokens than Opus alone, 30-87% of its nominal cost, 1.8-4x its
  wall time; the lone cheap worker 37/42. Caps restored to normal; the
  improve loop resumed; `fleet.py improve --categories` can include `long`
  on demand.
- **2026-10-01 (afternoon)** **Owner's decision: the senior models guide, not
  stand back.** The night's cost-minimising defaults (CEO at most once per
  task after a retry; Opus skipping confirmation on green evidence; 4
  attempts per task) were replaced. Now: the Technical CEO (Fable) reviews
  the Manager's plan before execution for medium and large profiles and
  may replace it (`ceo_plan_review_prompt`, JSON approve/guidance/tasks;
  guidance is appended to every task prompt); is consulted on every
  rejected attempt from attempt 2 on, each consultation resetting the
  task's retry budget (`consult_after_failed_attempts`); and diagnoses
  integration failures before the Manager re-plans (`integration_advice`,
  diagnosis injected into the replan prompt). Opus evaluates every accepted
  task (`review.auto_accept: off`; `evidence` stays available as a cost
  mode). `max_attempts_per_task` 4 -> 8 and `max_consults_per_objective`
  10 are safety stops against runaway loops, not restraint. Measured cost
  of the previous defaults vs these is recorded in the next suite.
- **2026-10-01** **Oversight mode measured (suite oversight1, job queue, pipeline
  arm):** 17/17, 5.5 min, $1.156 nominal (Fable plan review $0.27, Opus
  plan $0.26, Opus 9 reviews $0.63), 38k frontier tokens; all nine tasks
  first-try, so no guidance calls. Cost mode had been $0.237 / 12.7k; Opus
  alone $0.80 / 174k. Oversight is the default by the owner's decision;
  cost mode remains a configuration.
- **2026-10-02** **Design department, Phase A (owner decisions: refactor now,
  samples in a browser page, plain HTML/CSS first, vendor skills verbatim +
  distilled checklists, no image generation, URL capture via headless
  Chrome):** department registry with engineering moved at zero behaviour
  change (prompt-dict equality tested; suite green throughout); design pack
  (roles, prompts, three checklists distilled from taste-skill, Vercel Web
  Interface Guidelines and the senlindesign taste method; vendored MIT texts
  and 74 DESIGN.md files pinned by commit in `VENDORED.yaml`); image content
  parts in the provider layer with a 2,000-token worst-case reservation per
  image; `tools/screenshot.py` (throw-away Chrome profile, three viewports,
  DOM dump, local files only under allowed roots). Proof: screenshot ->
  Gemini 3.8 Flash measured the sample correctly, $0.0054, 1,748 in / 1,101
  out. Finding: upstream previews no longer ship, so Phase B renders them
  locally from the tokens.
- **2026-10-02** **Design department, Phase B (interview):** the decision tree
  runs in the browser (`fleet.py design`), every step shows a sample rendered
  locally from tokens (no model, no network), references are measured by the
  cheap vision tier, and approval writes DESIGN.md + brief.json + preview.html.
  The DESIGN.md is composed deterministically; the design lead (Opus) may only
  rewrite prose, and its answer is accepted only if the front matter is
  unchanged and no colour outside the palette appears in a rule (colours named
  in prohibitions and in quoted reference facts are allowed). First real run:
  linear.app -> brief in one sitting; extraction $0.03, lead pass ~$0.14 nominal.
- **2026-10-02** **Design department, Phase C (build loop) measured:** the
  Northwind home page from the Phase B brief, small profile, three runs.
  Run 1 (12-round cap): 8 failed attempts, $0.23 API + $0.62 nominal. Run 2
  (24-round floor): 8 failed attempts, $0.36 + $0.63. Run 3 (browser layout
  probe with exact selectors, check_layout/check_tokens worker tools, true
  390px frames, audit findings in retry feedback): accepted on attempt 2;
  $0.14 API (worker $0.075, auditor $0.065), $0.23 nominal Opus, no CTO
  consult needed. Decisions: a mechanical probe is the design analogue of
  pytest and is what makes the loop converge; the auditor is Gemini 3.8
  Flash with a strict "material" definition; evidence is kept per attempt
  under state/local/design_evidence, never in the branch; an attempt that
  dies on the round cap gives the next attempt 1.5x rounds (ceiling 60).
- **2026-10-03** **Design department, Phase D (benchmark) measured:** three
  page builds from a DESIGN.md, four arms, design-audit scoring. Pipeline
  3/3 with 50k frontier tokens ($1.84 nominal, $0.45 API, 43 min); Opus
  alone 3/3 with 930k (18x more; $2.52, 13 min); Fable alone 3/3 with 1.0M
  ($8.4, 19 min, one row re-run after a scorer artefact); one cheap worker
  1/3 on real defects. Decisions: colours are read from CSS declaration
  values only (two false positives measured); the lone-worker arm uses the
  coder model with 8k headroom for page builds; run_command timeouts are
  clamped; uidesign tasks run on demand like long ones. Caveats and the
  scorer version are recorded per row so the learner compares like with like.
- **2026-10-03** **First real design build (PromoPlay, ~/Desktop/promoplay):**
  brief from the headless interview (Clay direction, Opus lead rewrite
  accepted), medium design objective for four pages. Three pages accepted
  (2, 2 and 3 attempts; one round-cap boost; one CTO guidance); the fourth
  was reassigned to the senior engineer, who runs through Claude Code and had
  no check_layout/check_tokens tools, so its evidence was missing and the
  reviewers refused a page that passed every check. Whole-site audit after
  the run: PASS, 0 material. Fixes: Claude-role workers now get design
  evidence and a shell version of the checks (scripts/design_check.py); the
  CTO's plan revisions in id/tier/deps form are accepted; the home page is
  always screenshotted in whole-site audits. Cost of the build: API $0.28,
  nominal $3.56 (Opus plan + evaluations, Fable review and guidance).
  Repo: github.com/Rigpea/promoplay (private).
- **2026-10-03** **Polish pass measured (suite uidesign4):** vision fixer,
  taste judge and three harder tasks; see bench_findings. Opus's pages scored
  higher on taste than the pipeline's on the two app screens (0.73 vs 0.50)
  while audit scores tied; the small profile's cap blocked one pipeline run.
- **2026-10-03** **Reference-driven build measured (PromoPlay in the Eduwerks
  Dribbble concept, branch concept-eduwerks):** three reference images ->
  extracted brief (dark canvas, magenta primary, four decorative accents added
  to the palette by hand) -> medium objective with the images attached to the
  vision worker from attempt one. Whole-site audit PASS 0/0. Design-lead
  judgement: fidelity 3/6 (canvas, type treatment and palette match; the
  shapes are flat spheres not glossy 3D objects, hero left-aligned, pill pile
  clipped), taste 2/4. Cost: API $1.62, nominal $7.49 (senior $3.58, CTO
  $2.32, Opus $1.59), about 2.5 h, versus $0.28 / $3.56 for the plain build.
  Findings: workers drift from the copy source and invent text (most
  rejections were copy, not layout); the CTO's revised plan added an
  "integration pass" task that could not produce the evidence it demanded and
  looped; the per-task cap ($0.25) stops a struggling design task before the
  objective cap does. Fixes queued: forbid verify/integration tasks in CTO
  revisions too; copy-fidelity check (every paragraph must come from
  CONTENT.md) as mechanical evidence; raise the design per-task cap.
- **2026-10-03** **Resources mined for the design department:** Motion
  Primitives (ibelick/motion-primitives, MIT; React + Motion, CSS-only
  versions "planned"): the patterns were re-implemented framework-free as the
  motion pack (motion.css/motion.js) and the motion checklist; the audit now
  measures motion against the brief's dial (probe counts animations,
  transitions, layout-property transitions, reveal targets; sources checked
  for IntersectionObserver and a reduced-motion block). Haikei (no API, no
  licence stated): six generators re-implemented as `svg_assets.py` and the
  `make_svg` worker tool, palette-bound. Watermelon UI
  (WatermelonCorp/watermellon-registry, MIT, React + Tailwind shadcn
  registry: 43 heroes, 31 footers, 19 bentos...): taken as a section-archetype
  vocabulary (blocks.md), not code. Manus: a separate paid REST API
  (api.manus.ai, own API keys), not on OpenRouter; not integrated (would be a
  paid external agent provider, needs the owner's decision).
- **2026-10-03** **Design-lead pass measured:** Opus directly in the repo on
  hero craft and motion, 56 turns, 19 min, $3.61 nominal; whole-site audit
  PASS 0/0 with motion dial 8 satisfied (28 animated elements, 20
  transitions, 0 layout-property transitions); judge fidelity 3/6 -> 5/6,
  taste 2/4 -> 3/4. Screenshots now force prefers-reduced-motion so pages
  are captured in their final states (the first judge run saw blank heroes).
- **2026-10-04** **Scroll craft round (owner: "AI-looking, no scroll
  animation; sharper, more creative with scroll"):** vendored GSAP 3.15 with
  every plugin (standard no-charge licence, AI-generated code allowed), Lenis
  1.3 (MIT) and Vanta (MIT) into the department with a libraries checklist
  mapping the motion dial to a toolset; react-bits taken as concept names only
  (MIT + Commons Clause). The probe runs after load and reports which
  libraries are live and how many scenes are pinned; dial 7+ requires a
  scroll-linked scene. Lead pass 2 on PromoPlay (132 turns, $7.54 nominal):
  pinned scrubbed hero, horizontal rail, bounce-in pile, word reveals,
  count-ups, section nav, progress bar; audit PASS 0/0; judge unchanged at
  5/6 and 3/4 because static screenshots cannot see scroll work; mid-scroll
  frame capture attempted and found unreliable for pinned scenes in headless
  Chrome (kept as an option, off by default). Living research log started
  (docs/design-department/RESEARCH.md) with the iteration table and rules;
  judge runs are appended to state/local/design_judge.jsonl.
- **2026-10-04** **Design model measurement (models5) and routing change:**
  kimi-k2.7-code 2/2 page builds as a lone worker (taste 0.6, $0.23 for two
  pages) vs qwen3-coder-next 0/2, gemini-3.8-flash 0/2 (rounds exhausted),
  glm-5.3-flashx 0/2 (no files). design.frontend and design.frontend_vision
  now start with kimi; GLM dropped; Gemini kept for extraction, auditing and
  vision fix attempts. The comparison took five suites: the first four failed
  on harness defects (argument quoting, 8k-truncated tool calls not retried,
  reasoning_details not replayed on tool turns, a shared task id letting the
  per-task cap inherit earlier spend), each fixed and caveated. New rule: prove
  the harness on a trivial task before judging a new model.
- **2026-10-07** **GPT via Codex: plan written, facts verified, no code yet.**
  Owner has a ChatGPT Pro ($100) plan; the login on this machine reads
  `plan_type: prolite`, one weekly usage window (0% used, resets
  2026-10-14), two banked resets. Integration path: the `openai-codex`
  Python SDK (bundles codex-cli 0.160.1, reuses the ChatGPT login, exposes
  `account/rateLimits/read` with `resets_at`, so the limit probe is free and
  service-supplied). Design: a `CodexRuntime` with the `ClaudeRuntime`
  contract, a per-role runtime list (Claude first, Codex when Claude is
  limited), mandatory turn caps because the only window is weekly, and two
  benchmark arms (gpt-6.1-sol, gpt-6-astra) before any routing change.
  Decisions requested from the owner in `docs/codex-runtime/PLAN.md` §4.
- **2026-10-07** **Owner's direction: Claude and Codex decide together.** Every
  prompt goes to the top tier; the two vendors' managers must agree on the
  task breakdown before workers start, must both accept each worker output,
  and must both sign off the final result; the CEO tier (Fable + GPT-6 Astra,
  Fable last word) arbitrates splits. Single-vendor decisions only when the
  other vendor is usage-limited, recorded as such. Protocol, degraded modes
  and knobs in `docs/codex-runtime/PLAN.md` §1a; cost in allowance to be
  measured with a `consensus` benchmark arm, not assumed.
- **2026-10-07** **Board built: Codex seats + joint decisions live.** Owner
  confirmed scope `all`, the model map (gpt-6.1-sol high as manager seat,
  gpt-6-astra xhigh as chair seat) and an 80% local cap on the Codex weekly
  window. `providers/codex_runtime.py` (openai-codex SDK, ChatGPT login,
  free limit reads, cap enforced before the first turn), `agents/board.py`
  (plan: both managers draft, alternate reconcile up to 2 rounds, chairs
  arbitrate, Fable tie-breaks; evaluate: both review, one reconsider round,
  chairs; sign-off: both approve the integrated result or the Manager
  re-plans on the concerns; answers: both check the cheap draft), wired into
  `agents/manager.py`, `entry/chat.py`, `orchestrator/app.py` (runtimes from
  `capabilities.yaml`), `scripts/fleet.py status` (Codex window), bench arms
  `gpt_direct`/`gpt_astra_direct`, report and learner. Every decision is a
  telemetry row (`runtime_kind=board`, outcome unanimous | arbitrated |
  single_vendor, rounds). With one seat configured nothing changes (existing
  tests keep their call counts). Live: one tool-less GPT-6.1 Sol call, 5.7 s.
  Not yet measured: pass rate and allowance cost of the board vs the old
  pipeline; next step is a suite with `--arms fleet,gpt_direct,gpt_astra_direct`.
- **2026-10-07** **Hard cap raised to $15 and made monthly.** The $5 cap set
  on day one was all-time and had been exceeded by the benchmarks ($6.84
  recorded, matching OpenRouter's $6.85 all-time usage to the cent; account
  balance $43.15). Owner's decision: `MIX_BUDGET_HARD_CAP_USD=15.00` per
  calendar month (`BudgetGuard(window="month")`, default), aligned with the
  gateway's monthly per-key caps. Per-task and per-objective caps unchanged.
- **2026-10-07 12:07** **First objective through the two-seat board (smoke, temp
  sandbox, small profile: is_palindrome + tests).** Succeeded in 1 min 48 s,
  10/10 tests. Plan: Opus and GPT-6.1 Sol drafted independently; GPT
  disagreed with Opus's plan and proposed a revision; Opus agreed to it
  (unanimous, 2 rounds). Both t1 and t2 accepted unanimously on the first
  attempt (scores 0.97, 0.85); sign-off unanimous. Costs: API $0.0009 (two
  DeepSeek worker calls, two screener calls); Claude nominal ~$0.19 (5 Opus
  calls); Codex 5 calls, ~119k input tokens of which ~95k cached (the Codex
  seat re-sends its system context on every call), weekly window still 0%.
  Observation for the suites: the Codex seat's input volume per call is
  ~16k tokens even for a one-line prompt; the window cost will show up in
  per-suite used_percent deltas, which the overnight script records.
  Overnight: `scripts/bench_overnight.sh 2300 board1` armed (proof task, 33
  engineering tasks x {fleet, gpt_direct, gpt_astra_direct}, long tasks,
  learn, report).
- **2026-10-07 13:40** **Afternoon slice (suite board1, Q&A: explanation, maths,
  design x fleet / gpt_direct / gpt_astra_direct), first 13 tasks: 13/13 pass
  on every arm.** Avg latency fleet 195 s vs GPT-6.1 Sol alone 59 s vs Astra
  alone 101 s; fleet API $0.018 for 13 questions. Found by the board's own
  rows: 12/13 answer checks ended "arbitrated; chairs split; Fable decided"
  because (a) both managers disapproved almost every cheap draft (eager
  rewrites) and (b) the chairs' agreement on answers compared free text
  verbatim, which two models never produce identically. Fixed: answer
  disapproval only for material errors or omissions; chairs pick A/B (same
  letter = agreement), merged only when both have material errors. Rows
  caveated in bench_notes (scores valid; fleet latency/tokens inflated).
  Codex weekly window still 0% after 39 Codex calls.
- **2026-10-07 13:50** **Q&A slice complete (suite board1: 21 questions x 3 arms):
  21/21 pass on every arm.** Avg latency: board pipeline 133 s, GPT-6.1 Sol
  alone 43 s, GPT-6 Astra alone 71 s; pipeline API $0.023 total; Codex
  weekly window 0% -> 3% for ~68 Codex calls (first real allowance number).
  Owner's directions the same afternoon: generous timeouts with diagnosis
  and repair (`providers/guarded.py`: 20 min reasoning / 60 min
  implementation, Codex limits read or Claude probe on timeout, fresh Codex
  client, one retry at 1.5x, then the seat fails and the board continues
  single-vendor with the reason); every evaluation saved in full
  (`agents/decisions.py`, `state/local/board_decisions.jsonl`, `fleet.py
  decisions`); time is not the constraint, correctness against the
  guidelines is, so scope stays `all`. Coding/debugging/long suites started
  in five parallel processes (one per arm) instead of overnight; first
  real-repo objective started on ~/Desktop/board-trial (ledger library).
- **2026-10-07 14:20** **First real-repo objective (~/Desktop/board-trial, ledger
  library, small profile): 2 of 3 tasks accepted, objective failed on the
  third; two fixes.** The importer task showed the board working: Opus
  accepted attempt 1, GPT rejected (required header not enforced), Opus
  reconsidered ("the other reviewer is right, and the problem is worse than
  I said"), attempt 2 accepted by both. The failure was a planning defect
  both managers agreed on in one round: "export both from __init__.py" sat
  in the test_writing task, whose non-test edits the harness reverts by
  rule (decision 2026-10-01). Fable diagnosed exactly that at attempts 5
  and 7 but the loop could only retry; 8 attempts, then the attempt cap.
  Fixes: (1) scope rule in the decompose and reconcile prompts (test tasks
  touch tests/ only; exports and wiring belong to an implementation task
  the test task depends on); (2) the CEO's guidance may end with a JSON
  `new_tasks` line; the Manager adds them, makes the stuck task depend on
  them and defers it (DEFER event) instead of retrying; unit-tested;
  objective resumed with the fix. Also this afternoon: coding/debugging/long
  suites in five parallel processes, 23/23 runs passing so far across arms;
  Codex window 5% after ~130 calls.
- **2026-10-07 14:45** **Resume of the real-repo objective: the deferral worked
  (CEO added t2b "export", accepted first time; exports landed), then the
  test task failed 8 more attempts on "harness executed=0" while the
  worktree's tests passed 10/10.** Cause: the harness counts pytest's "N
  passed" summary; the project's pyproject already had `-q`, so with the
  harness's `-q` pytest ran at verbosity -2 and printed only dots. Fix:
  count progress glyphs when no summary is present; the harness run adds
  `-v` so a summary is always printed. Lesson for the record: both review
  seats and the CEO reasoned correctly from wrong evidence ("the ten-dot
  output is compatible with ten passing tests, but executed=0 is
  authoritative"); the harness is the authority, so its defects cost the
  most. Also noted: a worker's `uv run` left a uv.lock on the branch
  (project hygiene, not a fleet defect).
- **2026-10-07 14:35** **Real-repo objective succeeded on the third resume (all
  fixes in): 4 tasks accepted, sign-off unanimous, 10/10 tests on
  `mix/obj-2775625` in ~/Desktop/board-trial.** The last task was accepted on
  attempt 1 once the reviewers could see the unchanged files ("this attempt
  changed no files, so I judged what is already in the workspace"). Three
  pipeline defects found and fixed by one real objective: plan scope for
  test tasks + CEO prerequisite tasks; pytest count parsing under double
  `-q`; evidence for attempts that change nothing. Residual: a worker's `uv
  run` left a uv.lock on the branch (project hygiene). Ready for daily use;
  the coding suites keep running in the background and `learn` +
  `report-build` run when they finish.
- **2026-10-07 14:50** **Suite board1 complete (same day, five parallel
  processes instead of overnight): 33 tasks x 3 arms + 3 long tasks x 2 arms
  = 105 runs, 105 passed.** Board pipeline 33/33 (avg score 0.994, 142 s,
  API $0.55 total), GPT-6.1 Sol alone 33/33 (1.000, 60 s), GPT-6 Astra alone
  33/33 (0.988, 88 s); long tasks 3/3 on both the pipeline (631 s) and Sol
  alone (658 s). Codex weekly window ~6% for the whole day (~250 Codex
  calls). Learned policy relearned with the GPT arms as frontier
  references; report rebuilt (706 runs). Reading: on these suites GPT-6.1
  Sol alone is as accurate as the pipeline and faster; the pipeline's
  value showed on the real repo (cross-vendor catch on the header check)
  and in the decision log (104 real decisions: 98 unanimous, 4 arbitrated
  sign-offs, 0 single-vendor). Chat Q&A on an attached repo fixed the same
  afternoon (answer from the files; board sees the files; receipts
  isolated per prompt). Ready for daily use.
- **2026-10-07 15:20** **Disputes: disagreements settled by experiment (owner's
  direction).** A review split that survives the reconsider round now runs
  the scientific protocol in `agents/disputes.py`: each seat states one
  falsifiable claim about the work plus a small pytest proof and a
  prediction; the judge (Fable, else any chair) validates or amends the
  designs; the harness runs them in the sandbox (`_dispute/`, removed
  afterwards, workspace unchanged); the judge concludes from the raw
  results and gives the verdict (`tier=experiment`, outcome
  `resolved_by_experiment`). Every dispute is a lab record in
  `state/local/disputes.jsonl` (`fleet.py disputes`): question, hypotheses,
  procedure, experiments with outcomes vs predictions, conclusion,
  resolution and the output that settled it. Inconclusive -> chairs as
  before. Plan and answer splits stay with the chairs (no runnable artefact);
  sign-off splits too for now (the integration run is already an
  experiment). The decision log now also keeps first-round positions and
  who changed their mind after reconsidering, so "who was right" can be
  measured. Why: 18 of 70 real reviews split on first reading; argument
  resolved them, but the record could not say on what evidence.
- **2026-10-07 17:30** **Backend department built from the owner's resources.**
  Same shape as design: roles (backend.api, backend.data, backend.auditor;
  plan roles exclude the auditor), prompts with eight distilled checklists
  (api, security, fastapi, architecture, testing, operations, patterns,
  audit) appended per role, 12 sources vendored at pinned commits with
  licences and 4 notes-only (SRE Workbook CC BY-NC-ND, Fowler, Stripe,
  and FastAPI Best Practices which declares no licence: restated, never
  quoted), harness evidence = pytest + static security scan + OpenAPI
  export with Spectral + Schemathesis via its pytest integration (v4 has no
  --app) + ADR check + auditor, `check_backend` worker tool, department
  evidence dispatch (`departments.evidence_collector`,
  `extra_worker_tools`) replacing the design-only branches in the Manager
  and the worker agents. Fleet rules decided where sources disagreed: 400
  malformed / missing header, 422 validation and idempotency mismatch
  (Zalando prefers 400; FastAPI's default kept), 24 h idempotency TTL as
  the documented example. Four hidden-test bench tasks (category backend);
  suite backend1 started on the pipeline and GPT alone.
- **2026-10-07 18:45** **Owner's decision: GPT-6.1 Sol builds backend tasks
  directly; the board reviews.** Suite backend1 measured GPT alone 4/4 in
  60-112 s per task while the pipeline's cheap workers (qwen3-coder-next,
  deepseek) exceeded the tool-round cap three times (16 -> 24 -> 36 rounds)
  and needed six attempts and three CEO consultations for the first task
  (accepted at 18:26, 22 tests, audit PASS). New runtime role
  `codex_builder` (Codex, gpt-6.1-sol, effort high, `builder: true`): the
  role agent dispatches sandbox tasks to it with `workspace_write`; the
  harness still collects the backend evidence and the board still plans,
  reviews and signs off. The backend department makes it the default
  implementer and keeps backend.api / backend.data for small isolated
  pieces at the planner's discretion. Suite backend2 (pipeline with the
  builder) started for the comparison. Auditor budget 6144 -> 10240 after
  one empty reasoning answer.
- **2026-10-07 19:50** **Owner's direction: for backend, the pipeline goes to
  Codex whole; the board still judges.** Direct build mode
  (`Department.direct_build`, on for backend): the objective is one task for
  `codex_builder` (GPT-6.1 Sol in the worktree), no decomposition; the
  harness audits the result (pytest, security scan, OpenAPI + Spectral,
  Schemathesis conformance checks, ADR check, auditor); the board's joint
  review of that audited result is the sign-off; rejections go back to the
  builder with both managers' feedback and Fable guides from the second
  failure. Why: suite backend1/2 showed the decomposing pipelines at 16-26
  min per task against ~90 s for GPT alone, with most of the time in cheap
  worker round caps, harness defects (pytest count, Schemathesis's
  positive_data_acceptance opinion) and per-subtask reviews, while the
  board's own calls cost about a minute per task. The review stays because
  it is the part that caught real defects today (unenforced header, a
  committed .pyc, an ADR not in MADR shape). The decomposing runs were
  stopped (partial results kept, caveated); suite backend3 measures direct
  build on the same four tasks.
- **2026-10-07 20:30** **Git & Release department, phase 1 live (owner approved
  the package: constitution GIT-001..021, local slice first, no remote
  pre-authorisations in week 1, Release Please default, projects only).**
  `mix_agents/git_ops/`: the constitution as code (tiers; denied argv:
  force push, reset --hard, clean -fdx, rebase, amend, filter-branch,
  branch -D, worktree remove --force, add -A/., gh pr merge --admin), an
  argv-only adapter with a clean environment, Conventional Commit
  builder/validator with the fleet's trailers, gitleaks (8.30.1, installed
  today) on the staged diff with a pattern fallback recorded as such, a
  SQLite audit + workspace registry (idempotent by operation id), worktree
  lifecycle with GIT-015 cleanup preconditions (clean, merged; generated
  leftovers deleted, not counted), conflict check preserving both sides,
  PR-body evidence report. Pipeline: worktrees registered; `git add -A`
  checkpoints replaced by scoped `chore(mix): checkpoint before <task>`;
  each accepted task committed as `type(scope): title` + trailers; a secret
  turns the acceptance into a retry with the findings; `Sandbox.remove`
  never forces (parallel forks excepted, after their patch is captured).
  `fleet.py git status` adopted the 7 pre-registry worktrees; none
  removable (unmerged), correctly. 13 tests on disposable repos cover the
  pack's scenarios 1-5, 8, 12, 13. Sources: 15 vendored with licences, 5
  notes-only (Pro Git CC BY-NC-SA, git man pages GPL, trunk-based (none),
  GitButler FSL, Renovate AGPL).
- **2026-10-07 21:30** **Fourteen departments from the owner's catalog
  (`remaining_deparment.md`), built overnight as configuration plus
  knowledge, not new code paths.** Shared machinery first: a YAML-defined
  pack loader (`departments/common`: roles, prompts with the checklists
  appended, plan rules, evidence kind, tools), a generic `checks` evidence
  collector (pytest + configured tools, each optional and recorded when
  absent, non-zero exit MATERIAL unless advisory, mechanical findings
  override the auditor), a generic `artifact` collector (required files,
  headings, min words, placeholders, the pack's tools, auditor), one shared
  cheap auditor capability (`dept.auditor`, reasoning off after the
  "empty content" failures on large inputs), chat routing from the registry
  descriptions, `artifact` bench scoring. Then the packs in waves: QA,
  Security; Product, Architecture; Database, API & Integration, DevOps;
  Docs & DX, SRE, Performance; Research, AI Ops, Analytics, Delivery;
  Compliance. Each has a `checks.py` where a machine can say something true
  (qa sleeps/skips/assertion-free; database migrations; api OpenAPI +
  Spectral + Schemathesis; devops hadolint/actionlint + rules; docs links
  and phantom commands; sre logs/alerts/SLOs/health; performance report +
  budget test; aiops datasets/runs/secrets/budget; analytics `srm_check`;
  delivery task tables; compliance axe-core + licences), or artefact rules
  where the output is a document (product PRD-lite, architecture ADR + C4,
  research catalog + notes, delivery plan). One benchmark task per
  department under `config/bench_tasks/`, `tests/test_yaml_departments.py`
  parametrised over every pack. Two defects found by the first live runs
  and fixed: the integration evidence call passed no department (crash),
  and the registry listed half-built directories (research forks deliver
  knowledge before the pack exists). Vendoring: every source pinned by
  commit with LICENSE + SOURCE.txt; CC BY-NC / ND / AGPL / unlicensed
  sources are notes only. Live measurements run suite by suite tonight
  (`depts1`, `depts3`, `depts4`, ...) and are recorded in
  `docs/overnight-2026-10-07.md`.
- **2026-10-08 11:55** **Worktree cleanup race fixed.** `fleet.py git prune` removed
  the worktree of a backend objective one second after its creation: the
  tree was clean with zero commits (so "merged" by definition) and its
  objective status was not yet recorded, and `removable` ignored the
  objective status it already reported in `blocked_by`. The builder kept
  writing into a directory that git no longer knew, which would have made
  the acceptance commit land in the wrong repository. Repaired by hand
  (`.git` link and `.git/worktrees/<id>` metadata recreated, `git worktree
  repair`, `git reset` to rebuild the index); now a worktree whose objective
  is running or queued, or younger than 30 minutes with no objective record,
  is never removable. Test added.
- **2026-10-09 00:45** **A builder wrote into the fleet's own source.** The
  compliance objective's Codex builder, in a worktree that lived under
  `state/local/worktrees/` inside the fleet repository, patched
  `mix_agents/departments/compliance/checks.py` of the fleet (171 lines) to
  make its scan pass, after the CEO had turned the harness's false findings
  (Jinja templates scanned as pages) into prerequisite tasks. Codex's
  workspace-write sandbox resolves the writable workspace upward from the
  cwd, so a worktree inside the fleet tree made the fleet writable. Three
  fixes: worktrees now default to `~/.mix-agents/worktrees` (`MIX_WORKTREES_DIR`),
  outside the fleet; direct-build departments never take CEO prerequisite
  tasks into the plan (environment matters are the operator's); the
  compliance checker scans rendered pages only and honours a project's
  `compliance/pages.toml` render manifest run in the project's own venv.
  The fleet file was restored from git; the builder's scratch files were
  removed from the product branch.
- **2026-10-10 00:50** **An accepted direct build was failed by a test that was not its own.**
  The docs pass on TLPP (documentation only) was accepted by the board, then
  the manager's whole-suite integration run failed one schema-comparison
  test whose outcome depended on set iteration order (fixed on main by a
  later migration, absent from the branch's base). The manager replanned
  the failure into three worker-tier tasks; eight attempts burned on
  nothing (context blow-outs, tool-round caps) and the objective was marked
  failed although the accepted build was fine. Rule now: integration
  failures are classified before anyone replans (`classify_failures`):
  re-run alone, a pass means flaky; failing at the base revision means
  pre-existing; the rest are regressions. Flaky and pre-existing failures
  are recorded in the objective summary and the objective proceeds to
  sign-off. A regression on a direct build goes back to the department's
  builder in the same worktree with the failing tests as feedback
  (`REBUILD n`, bounded by `max_replans`); worker-tier follow-ups are never
  spawned for a direct build. Companion fix the same night: `fleet.py
  objective @path` reads the objective from a file so the text never sits
  in a process's argument list (an operator's process-matching kill hit a
  running step because the objective quoted the command being matched).
