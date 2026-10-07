# Backend department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Fifteen resources, chosen by the owner. Every licence below was read from the repository's LICENSE file or the page footer
on 2026-10-07; every vendored copy is pinned to the commit read that day in `mix_agents/departments/backend/VENDORED.yaml`
and sits under `rubrics/vendor/<name>/` with its LICENSE and a SOURCE.txt. Four sources could not be copied (no licence, or a
NoDerivatives licence); each has a `NOTES.md` with the URL, the licence statement and a summary in our own words. Our own
distillations live in `rubrics/checklists/` and cite their sources; CC BY-SA material (OWASP) is restated, not quoted.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| zhanymkanov/fastapi-best-practices (`README.md`, `AGENTS.md`) | A practitioner's production conventions for FastAPI: domain-package project layout, async vs sync routes and the blocked event loop, Pydantic settings and validation at the edge, dependency injection for auth and validation, REST conventions, Alembic migrations, async tests from day one, plus an `AGENTS.md` restating the rules for coding agents | **No licence declared** (no LICENSE file, none in the text) | Read, not copied. Restated in our own words as `checklists/fastapi.md`: the FastAPI worker's conventions and the auditor's checks for structure, async misuse, settings and migrations |
| zalando/restful-api-guidelines (`chapters/*.adoc`, 19 chapters) | Zalando's API governance rules written as MUST / SHOULD / MAY with rule numbers: API-first and OpenAPI, naming and URLs, HTTP methods and status codes, JSON guidelines, pagination, problem-JSON errors, headers, compatibility and deprecation, performance, events | CC BY 4.0 | Vendored. The vocabulary and rule set of `checklists/api.md`: what a well-designed Mix-Agents backend API MUST look like; the auditor cites rule ids |
| OWASP ASVS 5.0 (`5.0/en`, 15 chapters) | Verification requirements with level 1-3 tags: encoding and sanitisation, validation and business logic, API and web services, file handling, authentication, sessions, authorization, self-contained tokens, cryptography, secure communication, configuration, data protection, secure coding, logging and error handling | CC BY-SA 4.0 | Vendored. Level-1 (and selected level-2) requirements become the mandatory `checklists/security.md`; every requirement the auditor flags carries its ASVS id. Share-alike: we cite and restate, never paste |
| OWASP Cheat Sheet Series (8 sheets) | Concrete how-to companions to ASVS: REST security, input validation, authentication, authorization, logging, secrets management, error handling, database security | CC BY-SA 4.0 | Vendored. The "how" behind the security checklist's "what": worker guidance for fixes, auditor guidance for what to look for |
| fastapi/full-stack-fastapi-template (README, development/deployment docs, `app/main.py`, `core/config.py`, `core/db.py`, `core/security.py`, `api/deps.py`, `tests/conftest.py`) | The official production-shaped reference: FastAPI + SQLModel + PostgreSQL + Alembic, JWT auth, settings from environment, Docker Compose, tests with a shared client fixture, CI | MIT | Vendored as reading examples (never imported or run). Shows how settings, dependencies, security and test fixtures fit together; the planner's default shape for a new service |
| donnemartin/system-design-primer (`README.md`, 110 KB) | A teaching text on architecture trade-offs: CAP, consistency and availability patterns, caching strategies, load balancing, scaling, databases (SQL vs NoSQL, sharding, replication), asynchronism, communication | CC BY 4.0 (code Apache 2.0) | Vendored. Read by the managers and the CEO when a plan or ADR weighs a trade-off; never pasted into worker prompts (`checklists/architecture.md` carries the short version) |
| adr/madr (templates, `docs/decisions/*`) | Markdown Architectural Decision Records: a template with context, decision drivers, considered options, outcome, consequences, confirmation, pros and cons; the project's own ADRs explain each field's rationale | MIT or CC0-1.0 (we take MIT) | Vendored. The exact format of `docs/adr/NNNN-*.md` that every architecture-level task must write; the auditor checks presence and completeness of the required sections |
| obra/superpowers (`skills/*/SKILL.md`, 9 skills) | Process skills for coding agents: test-driven development (red-green-refactor, no production code before a failing test), systematic debugging (reproduce, isolate, hypothesise, verify), verification before completion, requesting and receiving code review, brainstorming and writing plans, finishing a branch | MIT | Vendored. `checklists/testing.md` and the worker prompt's working method: tests first, evidence before claiming done, debugging as hypothesis testing (matches the board's dispute protocol) |
| stoplightio/spectral (getting-started, rulesets, OpenAPI rules reference) | An OpenAPI/AsyncAPI linter with a built-in `spectral:oas` ruleset and custom rules in YAML; CLI via `npx -y @stoplight/spectral-cli` (6.17.0 present on this machine) | Apache 2.0 | Vendored docs. The tool the harness runs on a repo's exported OpenAPI document; our ruleset encodes the Zalando MUSTs that are mechanically checkable |
| schemathesis/schemathesis (README, quick start, CLI and checks reference, Python apps guide) | Property-based API testing from an OpenAPI schema: generates valid and invalid requests, checks status codes, content types, schema conformance, server errors; runs against a URL or an ASGI app | MIT | Vendored docs. Opt-in contract testing for projects that export OpenAPI; not installed in the fleet venv yet (`uv run --with schemathesis`), so the harness skips it unless a task asks |
| testcontainers/testcontainers-python (README, postgres module doc) | Throwaway real databases and services in Docker for integration tests (`PostgresContainer`), with connection URLs handed to the test session | Apache 2.0 | Vendored docs. The pattern for integration tests against a real PostgreSQL when a project uses one; needs Docker (present); opt-in per project |
| Google SRE Workbook, "Implementing SLOs" and "Alerting on SLOs" | SLIs as good/valid ratios, SLOs and error budgets, choosing targets and windows, budget policy, burn-rate alerting with multiple windows | **CC BY-NC-ND 4.0: not vendorable** | Summarised in `rubrics/vendor/sre-workbook/NOTES.md`. `checklists/operations.md` asks each service for an SLI/SLO statement and burn-rate style alert thresholds when alerting is in scope |
| open-telemetry/opentelemetry.io (observability primer, signals, semantic conventions, Python getting started, instrumentation, libraries) | The vendor-neutral observability standard: traces, metrics, logs, context propagation, semantic conventions, Python SDK setup and auto-instrumentation | CC BY 4.0 (docs); Apache 2.0 (code) | Vendored docs. Instrumentation conventions in `checklists/operations.md`: trace every request, propagate context, name spans and attributes by the semantic conventions, structured logs correlated to traces |
| heroku/12factor (`content/en/*.md`, 13 pages) | The twelve factors for deployable services: codebase, dependencies, config in the environment, backing services, build/release/run, stateless processes, port binding, concurrency, disposability, dev/prod parity, logs as streams, admin processes | MIT | Vendored. Configuration and deployment rules in `checklists/operations.md`; the auditor rejects hard-coded config and secrets |
| Martin Fowler, "Monolith First" | Start as a modular monolith; split into services only once boundaries are understood and the premium is justified | **Copyright, not vendorable** | Summarised in `rubrics/vendor/fowler-monolith-first/NOTES.md`. The planner's default: one deployable with module boundaries; a new service, queue or store needs an ADR |
| Stripe, "Designing robust and predictable APIs with idempotency" | The `Idempotency-Key` protocol: key per operation, server stores and replays the first response, retries with exponential backoff and jitter, side effects exactly once | **Copyright, not vendorable** | Summarised in `rubrics/vendor/stripe-idempotency/NOTES.md`. Required behaviour for every mutating endpoint with external effect; the auditor checks header, store, replay, mismatch and in-flight handling |

What our fleet has today for backend work: the engineering department's `coding_worker` (Qwen coder, DeepSeek) and
`debug_worker` (DeepSeek reasoning) already implement and debug Python services, the Manager decomposes and reviews,
and the board (Opus + GPT-6.1 Sol) agrees on plans and verdicts. What is missing is everything that makes backend work
reviewable against a standard rather than against taste: no API design rules (naming, status codes, pagination, problem
JSON), no security requirements the auditor can cite, no contract or schema testing, no architecture decision records,
no observability or configuration conventions. The harness's only evidence is pytest: it runs the project's tests and
reports counts; it does not lint an OpenAPI document, does not run contract tests, does not check for secrets or missing
auth dependencies, and does not verify that an ADR exists for an architectural change. The benchmark has no backend
category; the closest measured classes are `feature_coding` (pipeline 1.0, cheap worker alone 0.93) and `bug_diagnosis`
(pipeline 0.97, cheap worker alone 0.62), which say the workers can write the code but say nothing about whether it would
pass an API or security review.

## 1. Same shape as the other departments

The backend department is a department pack like design: `roles.yaml`, role prompts with the distilled checklists appended,
vendored sources pinned in `VENDORED.yaml`, and evidence collected by the harness. The board (Opus + GPT-6.1 Sol as managers,
Fable + GPT-6 Astra as chairs) plans and evaluates exactly as for engineering and design; disputes are settled by experiment.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the backend plan rules and the pattern vocabulary; evaluate every task against the audit evidence |
| technical_ceo + codex_chair | Claude Code / Codex | plan arbitration, guidance on struggling tasks, dispute judge |
| **codex_builder** (default implementer) | Codex, GPT-6.1 Sol, effort high, working in the task worktree | endpoints, schemas, services, models, migrations and tests, test-first; owner's decision 2026-10-07 after suite backend1 (GPT alone 4/4 in ~90 s; cheap workers exceeded round caps) |
| backend.api | OpenRouter (qwen3-coder-next first) | small isolated pieces at the planner's discretion; runs `check_backend` before finishing |
| backend.data | OpenRouter | models, repositories, expand/contract migrations and their tests |
| backend.auditor | OpenRouter (DeepSeek reasoning, text only) | applies `audit.md` to the diff, the test run and the exported OpenAPI; VERDICT PASS/FAIL |
| debug_worker, senior_engineer | as in engineering | diagnosis; genuinely hard pieces |

## 2. What proves a backend task done (evidence the harness collects)

1. **pytest**, run by the harness in the worktree (executed / passed / failed, output tail).
2. **Static security scan** of the changed Python files: ten honest rules (string-built SQL, `shell=True`, `eval`/`exec`, credential
   literals, wildcard CORS with credentials, debug mode, swallowed exceptions, blocking sleep in async code, pickle on data, TLS
   verification off). Every hit is `file:line`, MATERIAL, authoritative.
3. **OpenAPI export** of the FastAPI app (in a subprocess, never imported into the fleet) + **Spectral** lint (`npx @stoplight/spectral-cli`,
   OAS ruleset; errors are material) + **Schemathesis** contract run through its pytest integration (`from_asgi` + `parametrize` +
   `call_and_validate`: undocumented status codes, schema and content-type mismatches, 5xx are material).
4. **ADR check**: a task whose prompt names an architecture-level choice must add `docs/adr/*.md` in MADR shape.
5. **The auditor** reads the numbered changed files plus the mechanical results and the checklists; a PASS with mechanical material
   findings becomes FAIL. The report is written to `state/local/backend_evidence/<objective>/<task>/attempt-N/audit.md`.

Workers get the same checks as a tool (`check_backend`) so they can fix findings before the harness sees them.

## 3. Rules the owner's resources gave us (where they live)

- API contract: `checklists/api.md` (Zalando, FastAPI Best Practices, Stripe). Fleet decisions: 400 for malformed requests and
  missing required headers, 422 for validation and for an Idempotency-Key reused with a different payload, cursor pagination with
  a capped `limit`, RFC 9457 problem details on every error.
- Security: `checklists/security.md` (ASVS 5.0 L1 + selected L2, OWASP cheat sheets), rule ids cited.
- Service conventions: `checklists/fastapi.md` (FastAPI Best Practices restated, the official template's `deps.py` / `config.py` /
  `security.py` patterns).
- Architecture: `checklists/architecture.md` (Monolith First, System Design Primer trade-offs, Twelve-Factor, MADR) and the
  pattern vocabulary `checklists/patterns.md` (16 named blocks the planner uses in task prompts).
- Testing: `checklists/testing.md` (Superpowers TDD / systematic debugging / verification before completion, Schemathesis,
  Testcontainers).
- Operations: `checklists/operations.md` (SRE Workbook SLO and burn-rate ideas in our own words, OpenTelemetry instrumentation
  and semantic conventions).

## 4. Measurement

Four hidden-test benchmark tasks (`config/bench_tasks/backend_*.yaml`, category `backend`, task class `backend_api`): cursor
pagination with problem details, Stripe-style idempotent POST, API-key auth with ownership isolation and no hard-coded keys,
health/readiness with request ids and an ADR in MADR shape. Suite `backend1` runs them through the board pipeline and GPT-6.1
Sol alone; results and allowance deltas go to the decision log as measured.

## 5. Status
2026-10-07 19:50: direct build is the backend mode (objective -> codex_builder whole -> harness audit -> board judgment); suite backend3 measuring.

2026-10-07 18:45: `codex_builder` is the default implementer; suite backend2 (pipeline with the builder) running for the comparison with backend1 (cheap workers) and GPT alone.


2026-10-07 evening: built, unit-tested (department, static scan, OpenAPI export, ADR check, auditor fallback, Schemathesis
through pytest), routed from the chat (`department: backend`) and the CLI (`--department backend`); first measurement running.
