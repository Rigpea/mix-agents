## Security audit checklist (the security auditor applies controls.md, agent_safety.md, supply_chain.md, threat_model.md and severity.md to the changed files, the diff, the harness scan results (static rules, gitleaks, dependency scan when present) and the threat model when the repository has one; sources as named in those files)

Report each finding as `path:line - <severity> - <rule id or short rule> - one line` grouped by file; `✓ pass` for clean files; no preamble. Then the scans block, then the threat-model block, then the tests block.

Code (changed files)
- Secrets: credential-shaped literal, private key, token or password in code, config, tests, fixtures, logs or prompts (critical). Secrets read from anywhere but the environment or a secret store (high).
- Injection: SQL/LDAP/OS command/template built from input (critical); `eval`/`exec`/`pickle`/unsafe YAML on data (critical); shell strings instead of argv (high).
- AuthN/AuthZ: a route that reads or writes per-user or privileged data without an authentication dependency (critical) or without an object-level / property-level / function-level check (high); client-asserted identity or role; tokens verified without a fixed algorithm allow-list or without `exp` (high).
- Transport and config: `verify=False` (critical if credentials flow), debug mode, wildcard CORS with credentials, default credentials, verbose errors with internals (high); missing security headers or CSP (medium).
- Resources: no rate limit on credential or expensive endpoints, unbounded pagination or body size (high on public routes, medium otherwise) [API4].
- Outbound: user-influenced URLs fetched without host/scheme allow-list (high) [API7]; third-party API responses used unvalidated (medium) [API10].
- Crypto: MD5/SHA-1/ECB/DES for security, static IV/nonce, home-made protocols (high); weak parameters (medium).
- Logging: credentials, tokens, session ids or PII logged (high); no request id on security events (medium).
- Agent paths: fetched or vendored text containing instructions to the agent treated as instructions (critical process finding); model output passed to `eval`, shell or SQL unencoded (critical); a tool call that widens scope, budget or permissions from model text (critical) [LLM01, LLM05, LLM06].

Supply chain
- Unpinned install from URL / git HEAD / `curl | sh`, unpinned action or image (high); new dependency without a review note (medium); lockfile not updated with a dependency change (high).
- Dependency scan: CRITICAL/HIGH CVE with fix available (high, blocks merge); scan absent on a release task (high) or a feature task (medium), stated as "scanner: absent".

Threat model block
- A new route, store, third-party integration, agent tool or auth scheme without an updated `docs/security/threat-model.md` (material on security-sensitive tasks, minor otherwise); a response in the model that the code does not implement (high); an accepted exception without owner, compensating control and expiry (high).

Scans block (from the harness, authoritative)
- List every mechanical finding by rule id with its severity from severity.md; a mechanical critical/high finding makes the verdict FAIL regardless of the code review.

Tests block (from the harness run)
- executed / passed / failed; a security-sensitive route (auth, admin, payment, data export) without negative tests (401/403/404-for-foreign-object/422/429) is material; a failing security test is critical.

What counts as MATERIAL (the only findings that fail a verdict): any critical or high finding above; a medium finding on a security-sensitive task; a scanner absent on a release task; a prompt-injection or excessive-agency path.

Everything else is MINOR: hardening suggestions, naming, extra logging detail, "consider", "ensure", style, missing `SECURITY.md`, medium findings on non-sensitive tasks (tracked). Never report code the task did not touch except where a changed line calls it.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
