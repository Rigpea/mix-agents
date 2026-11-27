# Mix-Agents

New here? `CONTEXT.md` is the one-page orientation; `tlpp-build/STATUS.md` is the current product build.

A Google ADK-managed, multi-model software-development fleet. Expensive
frontier models (Claude Fable / Opus via Claude Code, optionally Codex) act as
Technical CEO and Technical Managers; cheaper API workers (Qwen, DeepSeek,
Gemini) do the token-heavy implementation, debugging and visual-QA work.

Long-term routing objective: **use the cheapest available worker that has a
sufficiently high demonstrated probability of completing the task correctly.**

## Status

Phases 0-13 built and tested (providers, budget guard, ADK control plane, Manager
loop, sandboxed workers, usage-limit scheduling, telemetry, evals, adaptive
routing, dashboard, reliability suite). Overnight phases: A (long-task
capability: tool-using workers, harness-run evidence, two-tier review,
checkpoints/resume, budget profiles), B (4-arm benchmark harness + learned
policy), C (report page + provider health), D (continuous `improve` loop).

- `docs/USAGE.md`: how to set up, run, watch, measure and improve the fleet (start here).
- `docs/ARCHITECTURE.md`: living decision record (read the decision log first).
- `docs/PROVIDERS.md`: per-provider setup, budget-control facts, verified models.
- `docs/report/index.html` (also `/report` on the dashboard): what was built,
  why, benchmark results with costs and tokens, what they mean, what changed.
- `uv run python scripts/fleet.py bench|learn|improve|report-build`: measure,
  turn results into policy, repeat.

## The board (2026-10-07)

Two model families decide every prompt: Claude (Opus, Fable via Claude Code) and GPT (GPT-6.1 Sol, GPT-6 Astra via Codex on
the owner's ChatGPT plan). Managers must agree on the plan, both must accept each worker output, both sign off the result;
chairs arbitrate, Fable last. See `docs/codex-runtime/PLAN.md` and `docs/USAGE.md` §1b.

## Secrets

- Real credentials live only in `.env` (git-ignored). Template: `.env.example`.
- Never paste keys into chat, commits, logs or issues.
- Worker agents never receive `.env`; only the provider layer reads it.

## Talk to it

```bash
uv run python scripts/fleet.py chat --repo /path/to/project
you> what does the budget guard do when a model has no price?     # answered by the cheap front desk
you> add a Stack class in stack.py with tests                      # opens an objective: Opus plans, workers build
```

Each prompt prints a receipt: calls, tokens and API cost per LLM, subscription
usage as nominal cost, and which LLMs ran. Status lines show agents as they run.

## Quick start

```bash
uv sync --extra dev
uv run pytest                                   # unit tests, no network, no spend
MIX_LIVE=1 uv run pytest tests/test_live_smoke.py -s   # one tiny call per capability (< $0.001)
uv run python scripts/refresh_prices.py          # refresh config/prices_openrouter.json
uv run python scripts/openrouter_admin.py list   # per-role key caps and usage
```

```bash
uv run adk web mix_agents/orchestrator            # ADK dev UI; send a JSON task request
```

Task request shape (send as the user message):

```json
{"title": "add fn", "required_role": "coding_worker", "task_class": "feature_coding",
 "prompt": "Write add(a, b).", "requires_approval": false}
```

`required_role` is one of `coding_worker | debug_worker | visual_worker |
eval_worker` (API, budget-guarded, OpenRouter) or `technical_ceo |
technical_manager | senior_engineer` (Claude Code subscription runtime).

Or hand the Manager an objective and let it decompose, dispatch, review,
retry, reassign and escalate per `config/policies.yaml`:

```json
{"objective": "Add is_palindrome(s) with tests", "context": "optional repo notes",
 "repo": "/abs/path/to/target/repo"}
```

With `repo`, work happens in a git worktree on branch `mix/<objective-id>`
under `state/local/worktrees/`; workers only get path-confined tools
(list/read/write files, allow-listed commands) and the reviewer sees the
diff and pytest results. Use `"sandbox_temp": true` instead of `repo` for a
throwaway workspace.

CLI:

```bash
uv run python scripts/fleet.py status
uv run python scripts/fleet.py objective "Add is_palindrome with tests" --temp
uv run python scripts/fleet.py schedule --once     # resume queued / limit-blocked work
uv run python scripts/fleet.py report              # measured success / cost / latency per model
uv run python scripts/fleet.py eval --capability coding_worker --models a,b   # hidden-test evals via the eval key
uv run python scripts/fleet.py routing             # adaptive candidate order and the measurements behind it
uv run python scripts/fleet.py lessons             # what reviews and evals taught the workers
uv run python scripts/fleet.py dashboard           # command center at http://127.0.0.1:8765
uv run python scripts/fleet.py reliability --live 3  # 10 offline fault scenarios + live soak with invariant checks
uv run python scripts/fleet.py chat [--repo PATH] [-p "prompt"]   # entry point with per-LLM receipts
```

Status: all 13 phases done. Evaluations and Manager verdicts are not idle
data: adaptive routing reorders candidates per task class from measured
success and cost (`fleet.py routing` shows the order and the numbers), and
lessons from rejections/failed hidden tests are injected into the next
worker prompt of that kind (`fleet.py lessons`). The command center (`fleet.py dashboard`) shows the
three floors live from the activity the agents record. `fleet.py
reliability` drives the real control plane through its failure paths
offline and checks system invariants after live runs.

## Layout

Code lives in one importable package, `mix_agents/`, with the requested
module names as subpackages (so `from mix_agents.routing import Router`
works without path hacks). Machine-read config stays at top level.

```
mix-agents/
  mix_agents/
    settings.py    paths + strict .env loader (only place secrets are read)
    fleet.py       composition root: build_router()
    providers/     vendor-neutral types + openrouter adapter
    budgets/       local hard-stop guard + price table (fail-closed)
    routing/       capability map + static router with fall-through
    telemetry/     ExecutionRecord schema + JSONL sink
    orchestrator/  ADK agents: FleetDirector, WorkerAgent, ClaudeRoleAgent; app.py; agent.py (adk web entry)
    state/         SQLite TaskStore + RuntimeAvailability (service-supplied reset timestamps)
    providers/claude_runtime.py  Claude Code subscription adapter (Agent SDK), limit detection
    agents/        role prompts + ManagerAgent (decompose/review/retry/reassign/escalate); board.py (Claude + Codex decide together); disputes.py
    departments/   engineering, design (DESIGN.md brief, audits, screenshots), backend (API/security checklists, OpenAPI + Spectral + Schemathesis evidence, ADRs), vcs (Git Manager role + checklists)
    git_ops/       the policy-enforced git service: constitution as code, argv adapter, Conventional Commits + trailers, gitleaks gate, audit + workspace registry
    tools/         Sandbox (git worktree, path confinement) + confined worker tools
    eval/          hidden-test evaluation harness (config/eval_tasks/)
    routing/adaptive.py  measured-outcome candidate ranking
    dashboard/     FastAPI server + static page: floors, budget, routing, lessons (live)
    reliability/   invariants + fault-injection scenarios (offline) and live soak
    entry/         chat entry point: front desk -> objective, per-prompt receipts
    bench/         4-arm benchmark harness (fleet / Fable / Opus / cheap worker) + learn.py (results -> learned_policy.yaml)
    routing/provider_health.py  exclude hosts telemetry shows are far slower than the fastest host for a model
  config/          capabilities.yaml, policies.yaml, learned_policy.yaml (written by bench), prices_openrouter.json, bench_tasks/, eval_tasks/
  scripts/         fleet.py (CLI), secret store, OpenRouter admin, price refresh, build_report.py
  docs/            ARCHITECTURE.md (decisions), PROVIDERS.md (verified facts)
  tests/           unit tests (fake transport) + opt-in live smoke
  state/local/     ledger + telemetry JSONL (git-ignored)
```

## License

Mix Agents is available under the [MIT License](LICENSE). Bundled third-party
materials carry their own license notices in their respective directories.
