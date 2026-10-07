# GPT via Codex: integration plan (2026-10-07, for decision)

The owner now has a ChatGPT Pro plan ($100/month tier). The architecture always reserved a slot for
it: "Codex is optional; the system must run with Fable as sole CEO" (ARCHITECTURE §1, §2). This plan
turns that option into a second **subscription runtime** next to Claude Code. Nothing here is an API
key: GPT is used through Codex on the ChatGPT login, usage-limited, never metered in dollars, and never
charged to the local budget guard (resource class 1, ARCHITECTURE §2).

Every fact below was read live on 2026-10-07 from the owner's machine (see `docs/PROVIDERS.md`,
"Codex"); nothing is assumed from memory.

## 0. What exists today (measured)

| Fact | Value |
|---|---|
| Login | `~/.codex/auth.json`, `auth_mode: chatgpt`, no OpenAI API key stored. `account/read` -> `plan_type: prolite`, `type: chatgpt`, `ordinary_usage_allowed: true`. (`PlanType` enum: `pro`, `prolite`, `promax`; `prolite` is the $100 Pro 5x tier.) |
| Rate limits | `account/rateLimits/read`: one window, `window_duration_mins: 10080` (weekly), `used_percent: 0`, `resets_at: 1791991669` (2026-10-14 11:27 local). No five-hour window on this plan. `spend_control_reached: false`, credits balance 0. Two banked "Full reset" credits available (expire late Oct / early Nov). |
| Models (Codex catalogue, fetched 2026-10-07) | `gpt-6.1-sol` "latest workhorse" (default effort low), `gpt-6-astra` "frontier intelligence" (default medium), `gpt-6-sol` previous workhorse, `gpt-6-luna` "fast and affordable", `gpt-5.6-*` older; `gpt-5.5` retires 2026-10-14. Efforts: low / medium / high / xhigh / max (/ ultra on some). Context 272k. |
| Local CLI | Was removed by macOS XProtect (stale build whose certificate OpenAI revoked after the Axios incident; false positive). Reinstalled 2026-10-07: `npm install -g @openai/codex@latest` -> `codex-cli 0.160.1`, signed by OpenAI OpCo, LLC, logged in with ChatGPT. The Python SDK ships its own copy of the same binary, so the fleet does not depend on the global install. `~/.codex/config.toml` still names `gpt-5.4` (stale; we pass the model explicitly). |
| SDK | `openai-codex` 0.160.1 (PyPI, Python >= 3.10) bundles `codex-cli 0.160.1` (`openai_codex_cli_bin`). It launches `codex app-server` over stdio JSON-RPC and "reuses your existing Codex authentication". Verified locally: `Codex().account()` and `account/rateLimits/read` work with the ChatGPT login, no model call needed. |
| SDK surface we use | `Codex(CodexConfig(cwd, env, config_overrides))`; `thread_start(model, cwd, sandbox, approval_mode, ephemeral, developer_instructions)`; `Thread.run(input, effort, model, sandbox, output_schema)` -> `TurnResult{status: completed|failed|interrupted, error{message, codex_error_info}, final_response, items, usage.total{input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens}}`. `Sandbox`: `read_only | workspace_write | full_access`. `ApprovalMode`: `deny_all | auto_review`. Error codes: `usageLimitExceeded`, `rateLimitExceeded`, `serverOverloaded`, `contextWindowExceeded`, `unauthorized`, ... |

Two consequences shape the design:

1. **Reset timestamps are first-class.** `account/rateLimits/read` returns `resets_at` per window, and
   `account/rateLimits/updated` is pushed as limits change. This is *better* than the Claude path, where
   the probe has to make a tiny real call: the Codex probe is free.
2. **The only window is weekly.** There is no five-hour buffer: a runaway loop could spend the week's
   allowance in an afternoon. A local turn cap per objective is mandatory for this runtime (like the
   dollar caps for API workers), and "wait for reset" is not an acceptable fallback; GPT must be used
   where a second runtime *adds* capacity, not where the fleet would stall on it.

## 1. Where GPT fits in the organisation (recommendation)

Keep the shape. Do not replace Opus or Fable; add a second frontier pool and measure before routing.

| Use | Runtime | Why | When |
|---|---|---|---|
| **A. Overflow for the Claude roles** (recommended first) | per role: `[claude_code, codex]`; the Manager takes the first *available* runtime | Today a Claude limit puts the objective in `waiting_runtime` and the scheduler sleeps until Anthropic's reset. With a second pool the objective continues. This is the direct conversion of the $100 into throughput. | Phase 2 |
| **B. Benchmark arms** `gpt_direct` (gpt-6.1-sol, high) and `gpt_astra_direct` (gpt-6-astra, xhigh) | `ClaudeRuntime`-style direct arms in `bench/harness.py` | The repo's rule: no routing from unmeasured numbers. The 4-arm harness already compares Fable/Opus/cheap/fleet; GPT gets the same tasks, same judge, same costs recorded. | Phase 3 |
| **C. Cross-vendor second opinion** on CEO plan review and on `escalate` verdicts | `codex:gpt-6-astra`, tool-less, read-only, one call | Independent model family catches different mistakes; the Manager already consults the CEO on plans (medium/large) and on struggling tasks. Opt-in policy knob. | after B |
| **D. Implementation role** `codex_senior` in the reassign chain between `coding_worker` and `senior_engineer` | `codex:gpt-6.1-sol`, `workspace_write` in the task worktree | Only if B shows it beats the cheap workers on `long_coding` / `frontend` at acceptable allowance use. Codex has no per-tool allow-list like `Bash(pytest*)`; confinement is the sandbox + the worktree, so this role gets the least trust. | after B, owner decision |

Proposed model / effort map (to be confirmed by B):

| Fleet role | Claude today | Codex counterpart | Effort |
|---|---|---|---|
| technical_ceo | claude-fable-5-1 | gpt-6-astra | xhigh |
| technical_manager | claude-opus-5-5 | gpt-6.1-sol | high |
| senior_engineer | claude-sonnet-5-5 | gpt-6.1-sol | medium |
| cheap tool-less screener (optional) | API models | gpt-6-luna | low |

## 1a. Owner's direction (2026-10-07): joint decisions, not a fallback pool

The owner's intent, in their words: every prompt goes through the higher-ups; they decide which tasks
the smaller models work on once they have reached an agreement; the small models' outputs are evaluated
by the higher-ups; Codex and Claude reach an agreement and only then is the output returned.

So GPT is a **peer on a board**, not a stand-in. Option A above survives only as the degraded mode when
one vendor is usage-limited. The hierarchy stays: workers never decide, managers decide together, the
CEO tier breaks ties.

### The board

| Tier | Claude seat | Codex seat | Decides |
|---|---|---|---|
| Chairs (CEO tier) | claude-fable-5-1 | gpt-6-astra (xhigh) | tie-breaks, architecture/security escalations, final sign-off on disagreement |
| Managers | claude-opus-5-5 | gpt-6.1-sol (high) | task breakdown, worker selection, per-task evaluation, integration |
| Workers | the API fleet as today (Qwen, DeepSeek, Gemini, Kimi; cheap screener stays) | | nothing; they execute |

### The protocol (per prompt)

1. **Intake and plan.** Both managers independently produce a plan in the existing plan JSON (same
   `decompose_prompt`, same schema). This replaces the single `_manager_call` at the decompose step.
2. **Reconcile.** Each manager receives the other's plan and returns `{agree: bool, plan, objections}`.
   Agreement = both say `agree` on the same normalised plan (task titles, roles, acceptance criteria,
   dependencies). At most `max_rounds` (default 2) exchanges. Still split -> the chairs arbitrate: each
   chair picks or merges; if the chairs also split, Fable decides (ARCHITECTURE §1: the system must run
   with Fable as sole CEO). The agreed plan is what the worker loop executes. This replaces the
   profile-gated CEO plan review (`plan_review_profiles`), which becomes the arbitration path.
3. **Execute.** Unchanged: workers in worktrees, harness evidence (diff, tests or design audit), cheap
   screener first.
4. **Joint evaluation.** `_review`'s final tier becomes the board: both managers review the attempt
   with the evidence, same `REVIEW_SCHEMA`. Accept only when both accept (score >= threshold). Split ->
   one exchange round (each sees the other's verdict and reasons) -> still split -> chairs arbitrate.
   Rejection feedback to the worker is the union of both managers' objections (the retry prompt gets
   stronger, not longer: deduplicated, capped).
5. **Final sign-off.** Integration evidence and the full suite go to both managers; both sign off ->
   branch and receipt. Split -> chairs; a rejected integration goes back to step 1 as a re-plan with the
   objections attached (existing `replan_prompt`).

Questions (non-build prompts) also go through the board when `consensus.scope: all`: the cheap front
desk still drafts the answer with the repo tools as today, then both managers evaluate and correct it in
one tool-less call each; a split goes to the chairs. This keeps the cheap draft (measured 0.86-0.95 pass
on explanation/maths) and adds the joint check the owner asked for, at two frontier calls instead of
four. `scope: builds` keeps today's cheap Q&A path untouched.

### Degraded modes (never stall on one vendor)

- One vendor usage-limited: the board shrinks to the other vendor for that decision; the receipt and the
  telemetry row say `agreement: single_vendor (codex limited until <reset>)`. `consensus.strict: true`
  makes the objective wait instead (default off: a weekly Codex window would stall the fleet for days).
- Both limited: `waiting_runtime` as today, scheduler resumes at the earliest service-supplied reset.
- Per-decision agreement outcome is recorded: `unanimous | arbitrated | single_vendor`, with the round
  count, so the report can show how often the two vendors disagree and who was right (judge scores).

### What this costs in allowance (to be measured, not assumed)

Per prompt: at least 4 frontier calls for the plan (2 plans + 2 reconciles), 2 per task attempt for
evaluation, 2 for the final sign-off, plus arbitration calls on splits. Today's pipeline spends about 1
Opus call per attempt plus the CEO consultations. Claude has 5-hour and 7-day windows; Codex has one
weekly window with no 5-hour buffer. Phase 3 adds a `consensus` benchmark arm next to `fleet`, so the
decision log gets the real numbers: pass rate, frontier tokens per vendor, and `used_percent` delta of
the Codex window per suite. The owner has said capability matters more than frontier cost (decision
2026-10-01, "the senior models guide"); this measurement is to size the turn caps, not to argue against
the workflow.

### Policy knobs (`config/policies.yaml`)

```yaml
consensus:
  enabled: true
  scope: all            # all | builds
  seats:
    managers: [technical_manager, codex_manager]
    chairs:   [technical_ceo, codex_chair]
  max_rounds: 2         # reconcile exchanges before arbitration
  strict: false         # true = wait for a limited vendor instead of deciding single-vendor
  codex_turns_per_objective: 30   # hard local cap; weekly window has no buffer
```

## 2. Build phases

### Phase 1: `providers/codex_runtime.py` (adapter), ~250 lines + tests

Same contract as `ClaudeRuntime` so the Manager, scheduler, bench and dashboard need no new concepts:
`run_async(prompt, system_prompt, allowed_tools, add_dirs) -> RuntimeResult`, `run()`, `probe_limits()`,
`name`, `model`, `role`; raises `RuntimeLimited(resets_at, limit_type)` and `RuntimeError_`.

- Dependency: `uv add openai-codex` (pins the bundled CLI; no npm, no global install).
- One long-lived `Codex()` client per runtime (it is a subprocess); reconnect on `TransportClosedError`.
- `thread_start(cwd=..., model=..., sandbox=read_only, approval_mode=deny_all, ephemeral=True,
  developer_instructions=system_prompt)`; `thread.run(prompt, effort=...)`. Reasoning roles run in the
  neutral empty cwd exactly like the Claude roles (`state/local/runtime_cwd`). `allowed_tools=[]` maps to
  `read_only`; a non-empty list maps to `workspace_write` with cwd = task sandbox (used only by role D).
- Limits: `status == failed` with `codex_error_info in {usageLimitExceeded, rateLimitExceeded}` ->
  call `account/rateLimits/read`, take the window with `used_percent >= 100` (else the earliest
  `resets_at`), raise `RuntimeLimited(name, resets_at, "weekly"|"five_hour" from
  `window_duration_mins`, detail)`. `serverOverloaded` -> retry with the existing `provider_retry`
  backoff, then `RuntimeError_` (never recorded as a limit). `unauthorized` -> `RuntimeError_` with the
  instruction to run `codex login`.
- `probe_limits()` = `account/rateLimits/read` mapped to the Claude-shaped dict
  `{status: allowed|allowed_warning|rejected, resets_at, rate_limit_type, utilization}` so
  `RuntimeAvailability.refresh_from_service` and the scheduler work unchanged. Zero allowance cost.
- Secrets: strip `OPENAI_API_KEY` / `CODEX_API_KEY` from the subprocess env unless
  `MIX_ALLOW_OPENAI_API_FALLBACK=true` (mirrors the Anthropic rule). `.env` is never passed.
- Telemetry: `provider="codex"`, `runtime_kind="subscription"`, `cost_source="subscription"`, tokens from
  `usage.total` (reasoning tokens counted in output). `nominal_cost_usd=None` at first: Codex reports no
  cost estimate. Optional later: `config/prices_codex.json` with API list prices for a nominal figure,
  clearly labelled.
- Tests: `tests/test_codex_runtime.py` with a scripted fake client (success, usage-limit with reset,
  overload retry, unauthorized, transport closed), mirroring `test_claude_runtime.py`. Live smoke gated by
  `MIX_LIVE_CODEX=1`: one tool-less "Reply with exactly: OK" turn plus a rate-limit read before and after
  (it consumes a sliver of the weekly window; the test prints the `used_percent` delta).

### Phase 2: runtime registry, board abstraction and degraded modes, ~250 lines

- `config/capabilities.yaml` already has an unread `runtimes:` block. Make `build_fleet_context` read it
  and construct by kind (`runtime: claude_code | codex`), allowing a list per role:
  ```yaml
  runtimes:
    technical_manager:
      - {runtime: claude_code, model: claude-opus-5-5}
      - {runtime: codex, model: gpt-6.1-sol, effort: high}
  ```
- `FleetContext.runtimes: dict[role, ClaudeRuntime]` becomes `dict[role, list[Runtime]]` behind a
  `fleet.runtime_for(role)` that returns the first runtime `availability.available(rt.name)` says is up;
  `_runtime_call` in `agents/manager.py`, `ClaudeRoleAgent`, `entry/chat.py`, `bench/harness.py` and the
  design interview call that instead of indexing the dict. `ScriptedRuntime` (reliability fakes) keeps
  working; add one scenario "Claude limited, Codex takes over, Claude reactivates at its reset".
- `agents/board.py`: `Board(seats, chairs, policy)` with `decide_plan(objective)`, `evaluate(task, output, evidence)`,
  `sign_off(objective, evidence)`; each returns `(result, Agreement{outcome, rounds, objections})`. Pure protocol over
  `fleet.runtime_for(role)` calls; unit-tested with `ScriptedRuntime` seats (unanimous, split-then-agree, arbitrated,
  single-vendor, both-limited).
- Turn cap: `consensus.codex_turns_per_objective` enforced where the Codex seat is called; exceeding it ends the
  objective with a resumable stop, like a budget stop.
- `fleet.py status` prints the Codex window (`used 0% of weekly, resets 2026-10-14 11:27`) and the number
  of banked resets; banked resets are **never consumed automatically** (owner's action only).
- Receipts and the dashboard already group by `(runtime_kind, role, model)`; GPT appears as its own line
  with `sub (tokens only)`.

### Phase 3: wire the board into the Manager loop, then measure, ~200 lines + report

- `agents/manager.py`: decompose step -> `board.decide_plan`; `_review` final tier -> `board.evaluate`; integration ->
  `board.sign_off`; `entry/chat.py` Q&A path -> board check of the front-desk draft when `scope: all`. Receipts print the
  agreement outcome per decision.
- `bench/harness.py`: `ARMS += ("consensus", "gpt_direct", "gpt_astra_direct")`, `ARM_MODELS` entries built on
  `CodexRuntime`; `learn.py` frontier set includes the new arms; `report.html` `ARMS`/`ARM_LABEL`.
- Follow the repo's rule from models5: prove the harness on one trivial task per arm first, then run
  the existing suites (night1 33 tasks; long1-3; uidesign). Record `used_percent` before and after each
  suite so the allowance cost per task is a measured number, not a guess.
- Decide C and D from the results in the decision log; re-run `fleet.py learn` and `report-build`.

### Phase 4: docs

`docs/PROVIDERS.md` (done: verified facts), `ARCHITECTURE.md` decision log (entry added; decisions from
B appended as they are measured), `USAGE.md` setup (`codex login` once; `uv sync`), `.env.example`
comment for `MIX_ALLOW_OPENAI_API_FALLBACK` (already present), guide PDF regenerated.

## 3. Risks and how the plan handles them

- **Weekly-only window.** Turn caps per objective/task (Phase 2); GPT is an overflow pool, never the only
  runtime for a role; `status` shows the window.
- **SDK churn.** `experimental_api=True` is the SDK default; pin `openai-codex==0.160.1`, keep the fake
  client tests as the contract, upgrade deliberately.
- **Coarser confinement than Claude Code.** No per-tool allow-list; reasoning roles are `read_only` in an
  empty cwd; the implementation role (D) is optional and gets only the worktree with `workspace_write`
  (network off by default in that mode).
- **Terms.** The SDK documents reusing the ChatGPT login; this remains the owner's own tooling on the
  owner's own login (same note as for Claude Code in the decision log). Revisit before any multi-user use.
- **Model retirement.** `gpt-5.5` goes 2026-10-14; the map above uses GPT-6 models only. The catalogue
  is read from the SDK (`codex.models()`), so a retired slug can be caught at startup, not mid-run.
- **Concurrency.** Parallel tasks each start their own thread on the same app-server client; verified
  pattern in the SDK (one process, many threads). Add a reliability scenario.

## 4. Decisions needed from the owner

1. ~~Role of GPT~~ Decided by the owner 2026-10-07: a peer seat on the board (§1a); single-vendor only when the
   other vendor is limited. Remaining sub-question: `scope: all` (questions too, as stated) or `scope: builds`.
2. The model/effort map in §1 (defaults: Sol-high for Manager-class work, Astra-xhigh for CEO-class).
3. Allowance budget for Phase 3 measurement (suggest: stop the suites if the weekly window passes 40%).
4. Banked resets stay manual (recommended).

## 5. Status
2026-10-07 15:20: disputes by experiment live (hypothesis, judge-validated proof, harness run, judged conclusion, lab
record in state/local/disputes.jsonl, `fleet.py disputes`).

2026-10-07 14:35: in daily use. Board live (plan / evaluate / sign-off / answers), timeouts with diagnosis and repair,
every evaluation logged (`fleet.py decisions`), first real-repo objective succeeded after three pipeline fixes, Q&A suite 21/21 on
all arms, coding suites 37/37 so far across arms, Codex window 6% used. Remaining measurement: finish the coding/long suites,
`learn`, `report-build` (automated when the processes end).

2026-10-07 (evening): owner confirmed scope `all`, the model map and an 80% weekly-window cap. Phases 1-3 built: adapter
(+9 unit tests, live smoke 5.7 s), board (+16 tests incl. one objective through the Manager loop with two seats), wiring
(Manager, chat, runtime registry, status, bench arms, report, learner). Full suite green. Not yet measured: board vs old
pipeline on the benchmark suites (next). 12:07: first live objective through the board succeeded (plan unanimous after 2
rounds, reviews and sign-off unanimous, 10/10 tests, API $0.0009, Codex window still 0%). Overnight suite `board1` armed for 23:00.

Earlier:

2026-10-07: plan written; facts verified live (login, plan, limits, SDK, models); Codex CLI reinstalled after the
XProtect removal; owner's direction recorded (joint decisions, §1a); no fleet code changed.
