## Security controls checklist (distilled from OWASP ASVS 5.0 (CC BY-SA 4.0; ids in brackets, L1 unless marked L2), OWASP API Security Top 10 2023 (API ids), and the OWASP Cheat Sheets: Session Management, Cryptographic Storage, Key Management, Injection Prevention, Deserialization, File Upload, CSRF Prevention, Content Security Policy, Transport Layer Security, Vulnerable Dependency Management (CC BY-SA 4.0, restated). The backend department's security.md covers input validation, passwords, JWTs and secrets in detail; this list is the department-wide superset the auditor applies to any diff.)

Deny by default
- MUST deny every request that is not explicitly allowed: authentication and authorization dependencies on every route except the documented public ones; administrative functions behind a separate, explicit role check [ASVS 8.1.1; API5].
- MUST authorize at the object level on every per-object route (`owner_id == caller` or tenant match, server-side, on read AND write AND delete) and return 404 rather than reveal existence to a non-owner [ASVS 8.2.1; API1].
- MUST authorize at the property level: response models list the fields a caller may see; write models reject unknown fields and never bind `id`, `owner`, `role`, `is_admin`, `balance` from the client [ASVS 15.3.3 L2; API3].
- MUST enforce business-flow order and limits on the server (state machine, idempotency, quotas), never trusting the client to sequence or throttle steps [ASVS 2.3.1; API6].

Authentication and sessions
- MUST authenticate every non-public request with a verified credential (API key hash compared in constant time, or a signed token verified with a server-fixed algorithm allow-list and `exp`/`nbf`/`aud`), never with a client-asserted identity [ASVS 6, 9; API2].
- MUST store sessions server-side or in signed tokens with short lifetime and rotation on privilege change; MUST invalidate on logout and password change; cookies carry `Secure`, `HttpOnly`, `SameSite` [ASVS 7.2, 7.4; Session Management CS].
- MUST rate-limit credential endpoints and sensitive flows (login, reset, OTP, payment) and MUST NOT ship default credentials [ASVS 6.3.1, 6.3.2; API4].
- MUST require CSRF protection for cookie-authenticated state-changing requests (synchroniser token or double-submit plus `SameSite`), not for bearer-token APIs [CSRF Prevention CS].

Input, output and injection
- MUST validate all input at the boundary against a schema with allow-lists, lengths and ranges; MUST treat path, query, headers, cookies, file names and third-party API responses as input [ASVS 2.2; API10].
- MUST use parameterised queries / bound parameters for every database, LDAP, OS or template operation; string building with user data into a command or query is a material finding [Injection Prevention CS; ASVS 5.3].
- MUST NOT deserialise untrusted data with `pickle`, `yaml.load` (without SafeLoader), `marshal` or language-native serialisers; use JSON with schema validation [Deserialization CS; ASVS 5.5].
- MUST encode output for its context (HTML, attribute, JS, URL, SQL) and set a Content Security Policy on HTML responses; MUST NOT reflect user input into error messages or logs unencoded [ASVS 1.2; CSP CS].
- File uploads MUST allow-list extension and content type by inspection, cap size, store outside the web root with a generated name, and never execute or include uploaded content [File Upload CS].
- MUST validate outbound URLs against an allow-list of hosts, schemes and ports before fetching on a user's behalf; block link-local and private ranges [API7 SSRF; Secure Product Design "Connections"].

Secrets, cryptography and transport
- MUST load secrets from the environment or a secret store only; none in code, config files under version control, logs, telemetry, prompts or tool outputs; a credential-shaped literal in a diff is a material finding [ASVS 14.1; Secrets Management CS; Key Management CS].
- MUST use a maintained library with modern defaults (Argon2id/bcrypt for passwords, AES-GCM or ChaCha20-Poly1305 for data, SHA-256+ for integrity, HMAC for MACs); MUST NOT invent protocols, reuse nonces, or use MD5/SHA-1/ECB/DES for security [Cryptographic Storage CS; ASVS 11].
- MUST verify TLS on every outbound connection (`verify=False` is material) and serve only TLS 1.2+ with HSTS where the service terminates TLS [TLS CS; ASVS 12].
- Keys MUST be rotatable without code changes and rotated on exposure; rotation MUST be recorded in the audit [Key Management CS].

Logging, errors and configuration
- MUST log security events (authn failures, authz denials, rate-limit hits, input validation failures on sensitive routes, admin actions) with a request id and timestamp, and MUST NOT log credentials, tokens, session ids, PII or full request bodies [ASVS 16; Logging CS].
- Error responses MUST be generic for clients (problem details without stack traces, SQL, file paths or internal hostnames); details go to the server log only [ASVS 16.5; Error Handling CS].
- Debug modes, default accounts, directory listings, permissive CORS with credentials, verbose server headers and unnecessary HTTP methods MUST be off in every non-development environment; configuration MUST be environment-driven with secure defaults [API8; ASVS 13; SSDF PW.9].
- MUST maintain an inventory of exposed endpoints and versions; retired or undocumented endpoints are removed, not left reachable [API9].

Dependencies and supply chain (see supply_chain.md)
- MUST pin direct dependencies to exact versions with a lockfile, review new dependencies (maintenance, licence, known advisories) before adding them, and run a vulnerability scan (pip-audit / Trivy / OSV) on the lockfile in the gate; a known critical or high vulnerability with an available fix blocks [Vulnerable Dependency Management CS; SSDF PW.4, RV.1].
- MUST NOT install from an unpinned URL, a git `HEAD`, or `curl | sh` in build or runtime steps [Scorecard Pinned-Dependencies; SSDF PS.1].

Tests the controls must have
- One negative test per control that matters: unauthenticated 401, foreign object 404/403, unknown field 422, oversize body 413, injection payload rejected, invalid token rejected, rate limit 429, SSRF target blocked. A control without a test is a minor finding on a new route and a material one on an auth or payment route [ASVS 1.1; API Top 10 "write tests"].
