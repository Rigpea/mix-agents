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

## Quick check

```bash
uv run scripts/check_qwen.py      # one minimal Qwen connectivity call
```

## Layout (target; created incrementally)

```
mix-agents/
  agents/        role definitions (ceo, manager, senior, workers)
  orchestrator/  ADK control plane: workflows, delegation, approval gates
  providers/     vendor adapters (qwen, deepseek, gemini, claude_code, codex)
  routing/       capability -> model mapping, adaptive routing
  budgets/       local hard-stop budget guard (provider-independent)
  telemetry/     structured per-execution records
  state/         task queue, runtime availability, reset timestamps
  dashboard/     command center (later)
  config/        capability maps, routing policy, budget policy
  scripts/       one-off checks and maintenance
  docs/          ARCHITECTURE.md, PROVIDERS.md
  tests/
```
