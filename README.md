# Mix-Agents

A Google ADK-managed, multi-model software-development fleet. Expensive
frontier models (Claude Fable / Opus via Claude Code, optionally Codex) act as
Technical CEO and Technical Managers; cheaper API workers (Qwen, DeepSeek,
Gemini) do the token-heavy implementation, debugging and visual-QA work.

Long-term routing objective: **use the cheapest available worker that has a
sufficiently high demonstrated probability of completing the task correctly.**

## Status

Phase 0 (bootstrap) in progress. See `docs/ARCHITECTURE.md` for the living
decision record and `docs/PROVIDERS.md` for per-provider setup, budget-control
facts and verified model availability.

## Secrets

- Real credentials live only in `.env` (git-ignored). Template: `.env.example`.
- Never paste keys into chat, commits, logs or issues.
- Worker agents never receive `.env`; only the provider layer reads it.

## Quick start

```bash
uv sync --extra dev
uv run pytest                                   # unit tests, no network, no spend
MIX_LIVE=1 uv run pytest tests/test_live_smoke.py -s   # one tiny call per capability (< $0.001)
uv run python scripts/refresh_prices.py          # refresh config/prices_openrouter.json
uv run python scripts/openrouter_admin.py list   # per-role key caps and usage
```

Status: Phase 1 (OpenRouter) and Phase 2 (provider abstraction, budget guard,
telemetry schema, static routing) are done. Next: Phase 3, Google ADK control
plane.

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
    agents/ orchestrator/ state/ dashboard/   (later phases)
  config/          capabilities.yaml, prices_openrouter.json
  scripts/         secret store, OpenRouter admin, price refresh, checks
  docs/            ARCHITECTURE.md (decisions), PROVIDERS.md (verified facts)
  tests/           unit tests (fake transport) + opt-in live smoke
  state/local/     ledger + telemetry JSONL (git-ignored)
```
