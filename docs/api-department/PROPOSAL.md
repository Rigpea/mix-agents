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
