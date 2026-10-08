# OpenRouter API documentation — notes only (copyright OpenRouter; no reuse licence displayed; read 2026-10-07)

URLs read: https://openrouter.ai/docs/quickstart, https://openrouter.ai/docs/api/reference/limits,
https://openrouter.ai/docs/guides/routing/provider-selection, https://openrouter.ai/docs/api/api-reference/api-keys/create-keys.
Not reachable on 2026-10-07 (HTTP 404): https://openrouter.ai/docs/guides/features/guardrails/overview (the catalog's
"guardrails" link), /docs/features/guardrails, /docs/guides/guardrails. Guardrail facts below are therefore limited to what the
limits and key-management pages state; the fleet's own verified facts (docs/PROVIDERS.md, 2026-09-30) are marked [fleet].

OpenRouter is ONE example of a model gateway (the catalog's words). The fleet uses it as its API-worker gateway today; nothing
in the agent-operations rules requires it.

## Facts the fleet relies on (in our words)

1. Endpoint `POST https://openrouter.ai/api/v1/chat/completions`, OpenAI-compatible body; `Authorization: Bearer <key>`;
   optional `HTTP-Referer` and `X-OpenRouter-Title` headers identify the app on the leaderboard (the fleet sends `X-Title`,
   which the gateway accepted on 2026-09-30 [fleet]).
2. Credit limits act through three mechanisms: the account balance, per-key spending caps, and an in-flight spending budget.
   When any is exhausted the gateway answers **402 Payment Required** with `error.metadata.limit_source` set to
   `openrouter_credits`, `openrouter_key_limit` or `openrouter_in_flight_budget`. Rate-limit violations answer **429** with
   `X-RateLimit-*` headers. (limits page)
3. `GET /api/v1/key` returns `limit` (credit cap or null), `limit_remaining` (or null), `limit_reset` (`daily` | `weekly` |
   `monthly` | null), `usage` (all-time credits used), `is_free_tier`, and `free_model_daily_requests {used, limit, remaining}`.
   (limits page) The fleet's `KeyCredit.remaining()` reads `limit_remaining` before every dispatch [fleet].
4. Key management (`POST /keys`, management key required, never an ordinary key): request `name` (required), optional
   `limit` (USD), `limit_reset` (`daily` | `weekly` | `monthly` | null), `expires_at` (ISO 8601 UTC with seconds),
   `include_byok_in_limit`, `workspace_id`; the response's `data` carries `hash`, `limit`, `limit_remaining`, `limit_reset`,
   `usage`, `usage_daily`, `usage_weekly`, `usage_monthly`, `disabled`, `expires_at`, timestamps; the plaintext `key` is
   returned once and cannot be retrieved later. (create-keys page) The fleet keeps one key per role with a monthly cap and a
   separate management key that cannot call models [fleet].
5. Free-model request limits: 20 requests/minute; 50 requests/day with fewer than 10 credits purchased, 1,000/day with 10 or
   more. (limits page) The fleet uses paid models only; these limits do not apply to its workers [fleet].
6. Provider routing: the request's `provider` object accepts `order` (slugs to try in order), `allow_fallbacks` (default
   true), `require_parameters`, `data_collection` (`allow` | `deny`), `only`, `ignore`, `quantizations`, `sort` (`price` |
   `throughput` | `latency`), `max_price`, `zdr`. (provider-selection page) The fleet sends `data_collection: deny` and
   `sort: price` on every request and `ignore` for hosts its telemetry measured as slow [fleet].
7. Every response carries `usage.cost` (USD charged), `prompt_tokens`, `completion_tokens` and cached-token details, and the
   top-level `provider` and `model` fields name the host and model actually served; the fleet records all of them per call
   as `cost_source: gateway` [fleet, verified 2026-09-30]. The provider-selection page itself does not document the response
   fields; this fact comes from live responses.

## What this means for the department's rules

- "Spend guard" = local hard cap (fail-closed, per task/objective/month) AND gateway per-key caps; neither alone (budgets.md).
- A 402 is final for that key; it is never retried; the `limit_source` is recorded and surfaced (safety.md, budgets.md).
- The served `provider` and `model` are recorded on every row; benchmark rows never rely on `auto` selection without them
  (routing.md, telemetry.md).
