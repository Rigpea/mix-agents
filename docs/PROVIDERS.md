# Provider facts (verified, dated)

> **Alibaba Model Studio: DROPPED 2026-09-30** (ID verification required; owner declined). Keys deleted, account being closed. Section kept for the record.

Every claim here was checked against the official docs or the live console
on the date shown. Re-verify before relying on it for budget enforcement.

## Alibaba Cloud Model Studio (Qwen) — verified 2026-09-30

### Region decision: Singapore (`ap-southeast-1`)

Both US (Virginia) and Singapore were activated (default workspaces auto-
created on first console visit). Singapore is the working region because it
is the only one of the two with a provider-side hard stop.

| Fact | US (Virginia) `us-east-1` | Singapore `ap-southeast-1` |
|---|---|---|
| Budget "stop service when reached" | **not supported** (docs, verbatim: "Service stop is currently not supported in the US (Virginia) region") | supported |
| New-user free quota (90 days) | none | yes (Singapore-only); not yet visible in console at setup time |
| `qwen3-coder-flash` price (per 1M in/out) | $0.144 / $0.574 | $0.30 / $1.50 |
| `qwen3-coder-next` | not offered | offered, marked *Retiring* |
| Batch / alerting / fine-tuning | not available | available |
| Workspace | 默认业务空间 (default) | 默认业务空间, id `ws-nsv829v7or7q7itk` |

Keys, models and endpoints are strictly per region. A key from one region
does not work in another.

### Endpoint

Workspace-dedicated domain (the legacy `dashscope-intl.aliyuncs.com` host
enters maintenance mode 2026-09-30 per console banner):

```
https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1
```

The exact "API Host" is shown in the Create API Key dialog. Copy it from
there into `QWEN_API_BASE`; the expected value for our workspace is
`https://ws-nsv829v7or7q7itk.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1`.

### Coding models available in Singapore (console, 2026-09-30)

| Model id | Input / Output per 1M | Context | Status |
|---|---|---|---|
| `qwen3-coder-flash` | $0.30 / $1.50 | 1M | active — **primary coding worker** |
| `qwen3-coder-next` | $0.30 / $1.50 | 256K | Retiring |
| `qwen3-coder-plus` (2025-09-23) | $1.00 / $5.00 | 1M | Retiring |
| `qwen3-coder-480b-a35b-instruct` | $1.50 / $7.50 | 256K | Retiring |
| `qwen3-coder-30b-a3b-instruct` | $0.45 / $2.25 | 256K | Retiring |
| `deepseek-v4.1-flash` (sold by Alibaba) | $0.15 / $0.60 | 1M | active, third-party |

`qwen3-coder-flash` is the only non-retiring Qwen coder model and the
cheapest, so it is the primary coding worker. Tiered pricing may apply for
very large inputs; check the model card's "More" link before large jobs.

### Budget controls — what exists and what does not

| Question | Answer |
|---|---|
| Real hard spending limit? | **Yes, in Singapore only**: Model Studio → Usage & Billing → Budget Management, "Stop immediately when budget is reached". Enforcement is delayed; charges during the delay are still billed. Not supported for PTU overflow or application calls. |
| Alerts only? | Alibaba Cloud account-level Budgets and Cost Alerts are alerts only (T+2 lag, no restriction). |
| Prepaid balance? | Not for pay-as-you-go API use. Prepaid products exist (Coding Plan $50/mo, Token Plan $6–68/mo, Singapore-only) but their terms forbid automated/backend use, so they are **rejected** for the fleet. |
| Per-key / per-workspace budgets? | Yes (Singapore): budget levels are account, workspace and API key. Account-level must be enabled first; API-key level needs an existing key. |
| Model access restriction? | Yes: Create API Key → Permission: Custom → Model Access Scope (up to 30 models) + IPv4 whitelist. |
| Rate limits lowerable? | No. Limits are fixed per account/model; only raises via business contact. |
| Local hard stop required? | **Yes, mandatory.** Provider stop is delayed, region-limited, and the current billing month is not covered (see below). |

### Current state (2026-09-30, account "RC", Chrome profile rigpeasoftwaresystems)

- Singapore already active; default workspace id `ws-nsv829v7or7q7itk`.
- Account-level budget rule **saved**: `ThresholdAmount 5.0 USD`,
  `AlertThresholdAmount 80%`, `Status active`, `AlertStatus active`
  (verified via the console's `QueryPayAsYouGoQuotaRule`). Stored for the
  **2026-10 billing cycle**; the 2026-09 query returns no rule, so today
  only the local guard protects spend.
- Alert notification channel not configured (Message Center). The stop rule
  does not depend on it.
- **API key created** 2026-09-30 15:43: description "mix-agents coding
  worker (orchestrator only; budget-guarded)", Permission Custom, Model
  Access Scope = Qwen3-Coder-Flash only, IPv4 whitelist default. Stored in
  `.env` via `scripts/store_secret.sh` (never displayed). An older key
  "mix-agents-qwen-worker" (14:36, scope unknown) also exists; its
  plaintext cannot be recovered. Recommend deleting it unless it is stored
  somewhere.
- **Connectivity test FAILED: HTTP 403 `AccessDenied.Unpurchased`**
  ("Access to model denied. Please make sure you are eligible for using the
  model."). Docs: cause = Model Studio service not activated. Console
  sidebar shows "Some Features Restricted — Error code:
  RISK.RISK_CONTROL_REJECTION — System Exception — Refresh / Contact CS".
  Free quota on the model page: "Not Supported, 0/0". The account is held
  by Alibaba risk control; owner must resolve (complete sign-up info /
  contact customer service). No spend has occurred ($0 on Cost Overview).
- A *different* Alibaba account (avatar "RM", first Chrome profile) was
  touched earlier by mistake: Model Studio activated in us-east-1 and
  ap-southeast-1, a $5 stop-budget saved for 2026-10, no key created.
  Harmless; can be left or removed.

### Key policy for the Mix-Agents key

- Workspace: default Singapore workspace.
- Permission: Custom; Model Access Scope = `Qwen3-Coder-Flash` only.
- IP whitelist: default `0.0.0.0/0` (home IP is dynamic); tighten later if
  the fleet runs from a fixed egress.
- Description: `mix-agents coding worker (orchestrator only; budget-guarded)`.
- After creation: click Copy, then run `scripts/store_secret.sh QWEN_API_KEY sk-`
  (reads clipboard → `.env`, clears clipboard, prints nothing secret).
- Then set an **API-key-level** budget in Budget Management as a second cap.

### Status 2026-09-30 (evening): ON HOLD
Owner declines ID verification. Docs: "Users must complete identity
verification and top up their account to switch to pay-as-you-go billing
for Alibaba Cloud Model Studio." Support ticket submitted. If ID stays
required: delete both Model Studio API keys, remove `QWEN_*` from `.env`,
and source Qwen via an alternative host (see ARCHITECTURE decision log).

## DeepSeek — not started (billing is prepaid balance; no ID; verified pricing 2026-09-30: deepseek-flash $0.15–0.30 in / $0.60–1.20 out per 1M, deepseek-v4-pro $0.66–1.32 / $1.98–3.96, 1M context, off-peak discounts)
## Gemini — not started

## Qwen without Alibaba — host options (verified 2026-09-30)

| Host | Billing / hard stop | ID needed | Qwen coder models & price (in/out per 1M) | Notes |
|---|---|---|---|---|
| **OpenRouter** | Prepaid credits (min $5, 5.5% fee); per-key credit limits; 402 when empty | No (card or crypto) | qwen3-coder-next $0.12/$0.80 (Parasail; also StreamLake, Novita, Alibaba Int.); qwen3-coder-480b $0.22/$1.80; qwen3-coder-30b-a3b $0.07/$0.27; Alibaba's proprietary qwen3-coder-flash $0.195/$0.975 and coder-plus $0.65/$3.25 served via "Alibaba Cloud Int." endpoint without an Alibaba account | One OpenAI-compatible endpoint also covers DeepSeek and Gemini; routing modes Floor/Nitro/Exacto |
| **AWS Bedrock** | Postpaid; AWS Budgets *actions* can auto-attach an IAM deny policy (delayed, budget data refreshes a few times/day) | No (existing AWS account) | Qwen3-Coder-480B, Coder-30B, Qwen3-Coder-Next ($0.50/$1.20), Qwen3-32B ($0.15/$0.60); regions vary (480B: us-west-2) | Owner already has AWS; no new vendor |
| **Fireworks AI** | Prepaid credits; usage pauses at zero; separate monthly spend limit | Not stated | qwen3-coder-480b $0.90/$0.90 | Verified from docs |
| **DeepInfra** | Pay per token, "no minimums"; hard-stop behaviour not verified | Not stated | qwen3-coder-480b $0.30/$1.00 (cache $0.10) | Cheapest direct host; verify billing before use |
| **Together AI** | $5 min credit purchase; no hard cap found | Not stated | coder-next $0.50/$1.20; 480b $2/$2 | |
| **Cerebras** | Postpaid tiers | Not stated | 480b $2/$2, very high tok/s | Speed, not cost |
| **Local (Ollama/LM Studio)** | Free | No | qwen3-coder-30b-a3b (needs ~20 GB RAM) | Zero budget risk; slower; good for eval harness |

Recommendation: OpenRouter as the primary API-worker gateway (prepaid, per-key caps, all three worker families), Bedrock as the second Qwen source using the existing AWS account.

## OpenRouter — verified 2026-09-30 (account funded $50 by owner)

Facts (docs + live /api/v1/models):
- Prepaid credits only. 402 when balance ≤ 0 or a key's cap is hit; `metadata.limit_source` says which. Auto top-up is optional → keep OFF.
- Per-key credit limit with daily/weekly/monthly reset; `GET /api/v1/key` returns `limit_remaining` + usage (daily/weekly/monthly).
- Every response carries `usage.cost` (USD charged), tokens, cached tokens → telemetry gets exact cost, no price table needed.
- Per-request routing: `provider.order/only/ignore`, `sort: price|throughput|latency`, `max_price`, `require_parameters`, `data_collection: "deny"`, `zdr: true`.
- Paid model variants have no platform request caps.

Fleet-relevant models (USD per 1M in/out, ctx):
- coding_worker: qwen/qwen3-coder-next 0.12/0.80 (262K); qwen/qwen3-coder-30b-a3b-instruct 0.07/0.28 (262K); qwen/qwen3-coder-flash 0.195/0.975 (1M, Alibaba-hosted); qwen/qwen3-coder 0.30/1.00 (480B); qwen/qwen3-coder-plus 0.65/3.25 (1M)
- debug_worker: deepseek/deepseek-v4.1-flash 0.02/0.396 (1M); deepseek/deepseek-v4-pro 0.78/1.57 (1M); deepseek/deepseek-v3.2 0.28/0.42
- visual_worker: google/gemini-3.1-flash-lite 0.25/1.50; google/gemini-3.8-flash 0.75/3.75; google/gemini-2.5-flash 0.30/2.50 (all 1M, vision)
- alt cheap workers to benchmark: z-ai/glm-5.3-flash 0.15/0.50; minimax/minimax-m2.7 0.21/0.84; moonshotai/kimi-k2.5 0.45/2.25; mistralai/devstral-2512 0.40/2.00; qwen/qwen3.7-flash 0.03/0.13 (general)

### OpenRouter state (2026-09-30 evening) — LIVE
- Keys (all monthly reset, created via management API except coding via UI; UI key expires 2026-12-30, API-created keys have no expiry — rotate manually):
  mix-agents-coding $10 → OPENROUTER_KEY_CODING; mix-agents-debug $5 → OPENROUTER_KEY_DEBUG;
  mix-agents-visual $5 → OPENROUTER_KEY_VISUAL; mix-agents-eval $5 → OPENROUTER_KEY_EVAL.
- Management key mix-agents-admin (expires 2026-10-30) → OPENROUTER_MANAGEMENT_KEY; admin only.
- Owner's "Default key" ($100 cap, no reset, expires 2027-03) also exists and is in .env as OPENROUTER_API_KEY — recommend deleting both (not used by the fleet).
- Connectivity checks PASSED (one call each, data_collection=deny, sort=price):
  qwen/qwen3-coder-next via Parasail 13 in / 2 out, $0.00000316, 0.41 s;
  deepseek/deepseek-v4.1-flash via AtlasCloud 35 in / 16 out, $0.0000140, 1.21 s (content empty at max_tokens=16: reasoning model spends tokens thinking — set reasoning off or larger max_tokens for workers);
  google/gemini-3.1-flash-lite via Google AI Studio 6 in / 1 out, $0.000003, 0.76 s.
- Account balance $50 prepaid; auto top-up OFF (owner-confirmed).

## Claude Code (subscription runtime) — verified 2026-09-30

- CLI 2.1.286 at ~/.local/bin/claude; `claude-agent-sdk` 0.2.163 drives it.
- Auth: subscription OAuth is used when no `ANTHROPIC_API_KEY` /
  `ANTHROPIC_AUTH_TOKEN` is present (precedence: API key > auth token > cloud
  provider vars > apiKeyHelper > OAuth). Verified live with the env var absent.
- Models: aliases `fable`, `opus`, `sonnet` or full ids `claude-fable-5-1`,
  `claude-opus-5-5`, `claude-sonnet-5-5`.
- Usage limits: SDK `RateLimitEvent.rate_limit_info` = `{status:
  allowed|allowed_warning|rejected, resets_at: epoch|None, rate_limit_type:
  five_hour|seven_day|seven_day_opus|seven_day_sonnet|overage, utilization}`.
  `AssistantMessage.error` may also be `rate_limit` (no timestamp).
- Headless: `permission_mode="dontAsk"` never prompts (denies anything that
  would); `acceptEdits` for implementation work inside a scoped `cwd`.
- Result fields: `result`, `usage{input_tokens, output_tokens,
  cache_read_input_tokens, cache_creation_input_tokens}`, `total_cost_usd`
  (client estimate), `model_usage`, `session_id`, `num_turns`, `is_error`,
  `api_error_status`.
