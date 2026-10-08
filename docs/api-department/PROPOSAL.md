# API & Integration department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Seven references from the owner's catalog (D12). Every licence below was read from the repository's LICENSE file or the page
on 2026-10-07; vendored copies are pinned to the commit read that day in `mix_agents/departments/api/VENDORED.yaml` and sit
under `rubrics/vendor/<name>/` with LICENSE and SOURCE.txt. Sources the backend department already vendored are pointed at,
not duplicated (`rubrics/vendor/pointers/SOURCE.txt`). Our own distillations live in `rubrics/checklists/` and cite their sources.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| OpenAPI Specification (OAI/OpenAPI-Specification, `versions/3.2.1.md` and `3.1.2.md`, commit aebfd137) | The normative HTTP contract format: OpenAPI, Info, Servers, Paths, Operation, Parameter, Request Body, Responses, Components, Security Scheme and Security Requirement objects, path templating, examples | Apache-2.0 | Vendored both the latest (3.2.1) and the 3.1.x line FastAPI emits. The document rules in `contract.md`: operationId, tags, summaries, `responses` for every error, components reuse, declared security, examples that validate |
| AsyncAPI Specification 3.1.0 (asyncapi/spec `spec/asyncapi.md`, commit 1dd65fd2) | The event-driven contract format: servers with protocols, channels with addresses and messages, operations with `send`/`receive` and replies, message payload schemas, correlation ids, bindings | Apache-2.0 | Vendored. Used only when a system has queues or events; the event rules in `contract.md` and the consumer-idempotency rule in `resilience.md` |
| Zalando RESTful API Guidelines | MUST/SHOULD/MAY API governance rules with numbered ids: compatibility (106-108, 112-115), deprecation (185-193), common headers, rate limits (153), security (104, 105), errors (176) | CC BY 4.0 | Pointer to the backend copy (commit 19a1905a). The compatibility and deprecation chapters become `compatibility.md`; the headers and 429 rules feed `resilience.md` |
| Spectral | OpenAPI linter (`spectral:oas` ruleset, custom rules) run by the backend harness via `npx @stoplight/spectral-cli` | Apache-2.0 | Pointer to the backend copy. `error` findings are material in `audit.md` |
| Schemathesis | Property-based API testing from the app's own OpenAPI document; the backend harness runs the conformance checks through its pytest integration (`from_asgi` + `parametrize` + `call_and_validate`) | MIT | Pointer to the backend copy. "Undocumented status / schema / content-type mismatch / 5xx" are the contract violations `audit.md` treats as material |
| Pact docs (pact-foundation/docs.pact.io `website/docs/`, 11 pages, commit 774f355e) | Consumer-driven contract testing: a pact is recorded by unit tests of the consumer's API client, verified by the provider against a local instance in CI, published to a broker, `can-i-deploy` answers whether a version is safe to deploy; provider states; matching rules; what not to test | MIT (`website/docs/LICENSE`, Pact Foundation 2015; the repo has no root LICENSE) | Vendored. The consumer-contract section of `compatibility.md` and the adapter-test rule in `review.md` |
| Stripe idempotent requests (API reference) + Stripe idempotency post | The `Idempotency-Key` header protocol: POST only, client-generated keys up to 255 chars, first result (even a 500) stored once execution starts and replayed, parameter mismatch rejected, keys pruned after at least 24 hours, validation failures and concurrent conflicts not stored | copyright, no reuse licence (both) | Notes only (`stripe-idempotent-requests/NOTES.md`; the post's notes are the backend copy). The idempotency rules in `resilience.md`; the 409-while-in-flight rule is marked as ours |
| RFC 9457 Problem Details for HTTP APIs (rfc-editor.org, July 2023, obsoletes 7807) | The machine-readable error object: `type`, `status`, `title`, `detail`, `instance`, extension members, defining new problem types, `about:blank`, security considerations (no internals in `detail`) | IETF Trust Legal Provisions (BCP 78): verbatim reproduction permitted with the copyright notice; no derivatives | Vendored verbatim (`rfc9457/rfc9457.txt`, unmodified, notice retained). The error-contract rules in `contract.md`, `resilience.md` and `audit.md` |

Where sources disagree or stay silent: Zalando prefers 400 over 422 for validation while FastAPI (and the fleet, decided
2026-10-07 in the backend department) uses 422; the API checklists keep the fleet rule. Stripe's reference describes a
"conflict" with a concurrent request for the same key but gives no status code; the fleet's 409 is our choice and is labelled
as such. Zalando's rate-limit header names (`X-RateLimit-*`) predate the IETF `RateLimit-*` draft; the checklist allows either
and requires documentation.

What our fleet has today for APIs: the backend department exports the FastAPI app's OpenAPI document after every attempt, lints
it with Spectral and runs the Schemathesis conformance checks against the ASGI app; its `api.md` checklist already covers naming,
status codes, problem details, cursor pagination, the Idempotency-Key semantics and compatibility basics, and the Codex builder
implements against it with the board judging the audited output. What is missing, and what this department adds as knowledge
and checks: event contracts (AsyncAPI) for queues and webhooks, consumer-driven contracts (Pact) between services the fleet
builds, breaking-change detection by diffing the exported document against the last merged one, webhook signing and replay
rules on both sides, and outbound resilience rules (timeouts, bounded jittered retries on idempotent calls only, circuit
breakers, dead letters) with the negative tests that prove them.

## 1. Same shape as the other departments

The API department is a YAML-defined pack (`mix_agents/departments/api/department.yaml`): roles with the distilled checklists
appended, vendored sources pinned in `VENDORED.yaml`, evidence collected by the shared `checks` collector. The board plans and
evaluates exactly as for backend; disputes are settled by experiment.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the API plan rules; evaluate against the audit evidence |
| technical_ceo + codex_chair | Claude Code / Codex | plan arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, GPT-6.1 Sol, in the task worktree | contracts (OpenAPI 3.1, AsyncAPI), FastAPI implementation, versioning with Sunset/Deprecation headers, outbound adapters with timeouts and bounded jittered retries on idempotent calls only, webhook signature validation with replay protection, consumer-contract and negative tests |
| api.auditor | `dept.auditor` (DeepSeek v4.1 flash, no reasoning; Qwen3 coder fallback), text only | applies `audit.md` to the diff plus the exported OpenAPI, Spectral and Schemathesis output; VERDICT PASS/FAIL |
| backend.api, debug_worker, senior_engineer | as in backend / engineering | small isolated pieces at the planner's discretion |

Plan rules in one paragraph: the objective is treated as an API & integration objective (task class `api_integration`); the
contract is the product when external consumers depend on it; every error is documented as problem details; changes are
additive or versioned; authz at every boundary; timeouts on every outbound call; retries only for idempotent calls;
Idempotency-Key for POST; webhook signatures validated with replay protection; no review or lint tasks. The worker preface
tells the builder to read the contract, compatibility, resilience and security checklists first, document every response code,
validate signatures in constant time, ship negative tests, and run the suite and `python -m mix_agents.departments.api.checks .`
before finishing. The planner sees `compatibility.md` and `review.md`.

## 2. What proves an API task done (evidence the harness collects)

1. **pytest**, run by the harness in the worktree (executed / passed / failed, output tail).
2. **Tool `api-contract-checks`** (`python -m mix_agents.departments.api.checks .`, runs only when a changed file matches `*.py`,
   timeout 300 s, not advisory: a non-zero exit is MATERIAL). It reuses the backend department's runner: exports the FastAPI
   app's OpenAPI document in a subprocess (no app found: nothing to check), lints it with Spectral via `npx` (errors are
   material; npx missing or Spectral failing is recorded as skipped), runs Schemathesis conformance checks through the pytest
   integration (violations are material; not installed or timed out is recorded as skipped), and flags undocumented error
   responses: any `HTTPException(NNN)` raised in app code when no operation documents an `NNN` response (422 excluded).
3. **The auditor** reads the changed files, the mechanical results and `audit.md`. Mechanical material findings are
   authoritative: a PASS from the auditor with mechanical material findings becomes FAIL; if the auditor is unavailable the
   verdict is mechanical-only. The report is written to `state/local/api_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources (licence, handling) |
|---|---|
| `contract.md` | OpenAPI 3.2.1 and 3.1.2 (Apache-2.0, vendored), AsyncAPI 3.1.0 (Apache-2.0, vendored), Zalando guidelines (CC BY 4.0, backend copy), RFC 9457 (IETF Trust, copied verbatim with its notice), Spectral docs (backend copy) |
| `compatibility.md` | Zalando compatibility and deprecation chapters (backend copy), OpenAPI 3.2.1, Pact docs (MIT, vendored) |
| `resilience.md` | Stripe idempotent-requests reference and idempotency post (copyright, notes only in `NOTES.md`), Zalando http chapters, RFC 9457 |
| `security.md` | Zalando security chapter, OWASP ASVS 5.0 V4/V8 and REST Security cheat sheet (CC BY-SA 4.0, backend copies, restated), OpenAPI security objects |
| `review.md` | the four files above, ordered as a review skill |
| `audit.md` | the auditor's instruction with the material/minor split and the verdict format |

Pointers rather than copies: Zalando, Spectral, Schemathesis and the Stripe notes live in the backend department's vendor tree.

## 4. Measurement

One hidden-test benchmark task, `config/bench_tasks/api_signed_webhook.yaml` (category `api`, task class `api_integration`,
scoring `hidden_tests`, max 16 rounds, 40 direct turns): a FastAPI webhook endpoint with HMAC-SHA256 over timestamp and raw
body, secret from the environment, constant-time comparison, replay protection and negative tests. Run it with
`uv run python scripts/fleet.py bench --suite depts3 --categories api --arms fleet`. Live run pending tonight; results recorded in
`docs/overnight-2026-10-07.md`.

## 5. Status

2026-10-07 (wave 3, committed): pack, checks module, checklists, vendored sources, benchmark task, tests. Deliberately not done:
breaking-change detection by diffing against the last merged document (the checks lint the current document only); Pact
consumer tests are a checklist rule, not a harness tool; Stripe material is notes only.
