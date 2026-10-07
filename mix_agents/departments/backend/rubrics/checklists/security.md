## Security checklist (distilled from OWASP ASVS 5.0 chapters V2, V4, V6, V7, V8, V9, V13, V14, V15, V16 (CC BY-SA 4.0; ids in brackets, L1 unless marked L2) and the OWASP Cheat Sheets: REST Security, Input Validation, Authentication, Authorization, Password Storage, Secrets Management, Logging, Error Handling, Database Security (CC BY-SA 4.0))

Input validation at the boundary
- MUST validate every request body, path and query parameter with a Pydantic schema at the API layer: types, lengths, ranges, allow-listed patterns and enum values; validation is positive (allow-list), never a deny-list [ASVS 2.2.1, 2.2.2; Input Validation CS].
- MUST reject unknown fields on write models (`model_config = ConfigDict(extra="forbid")`) and expose only the fields a route may set: no mass assignment of `id`, `owner_id`, `is_admin`, `created_at` [ASVS 15.3.3 L2].
- MUST return only the fields the caller needs (`response_model` with explicit fields, never the ORM object) [ASVS 15.3.1].
- MUST limit request size and reject oversize bodies with 413; MUST require a supported `Content-Type` on requests with a body and reject others with 415 [REST Security CS].
- MUST use strict types and equality (no truthiness on ids, no implicit string/number coercion in security decisions) [ASVS 15.3.5 L2].
- MUST enforce business-flow order on the server (state machine), never trusting the client to sequence steps [ASVS 2.3.1; REST Security CS "Out-of-Order"].

Authentication
- MUST protect every endpoint except the documented public ones (health, docs in allowed envs) with authentication AND authorization dependencies [Zalando 104; REST Security CS].
- MUST hash passwords with Argon2id (>= 19 MiB, t=2, p=1) or bcrypt (cost >= 10, 72-byte limit) via a maintained library (`pwdlib`, `passlib`); never SHA-x, never reversible encryption [Password Storage CS].
- MUST compare secrets and API keys in constant time (`hmac.compare_digest`) and store only their hashes [Password Storage CS].
- MUST allow passwords of 8..64+ characters of any composition, check them against a breached/common list, verify them exactly as received; MUST NOT require periodic rotation or composition rules [ASVS 6.2.1, 6.2.5, 6.2.8, 6.2.9, 6.2.10, 6.2.12].
- MUST rate-limit login and other credential endpoints and return 429 [ASVS 6.3.1, 2.4.1 L2]; MUST NOT ship default accounts or default secrets (`changethis`) [ASVS 6.3.2, 13.2.3].
- Tokens: JWTs MUST be verified by signature with an algorithm allow-list fixed in server configuration (never read `alg` from the token; reject `none`), with `exp`/`nbf` (and `iss`/`aud` when issued for an audience) checked [ASVS 9.1.1, 9.1.2, 9.1.3, 9.2.1; REST Security CS "JWT"]. Reference tokens MUST be CSPRNG-generated with >= 128 bits of entropy and invalidated on logout [ASVS 7.2.3, 7.4.1].
- MUST NOT accept credentials or tokens in URLs or query strings; headers or body only [ASVS 14.2.1].

Authorization
- MUST check function-level permission on every route and object-level ownership on every record read or written (`WHERE id = :id AND owner_id = :current_user`); the id in the path is never enough [ASVS 8.2.1, 8.2.2, 8.3.1; Authorization CS].
- MUST deny by default; a missing or malformed permission is a 403, not a pass [Authorization CS].
- MUST restrict field-level writes per role (no client-settable role or tenant fields) and keep tenant isolation in every query in multi-tenant data [ASVS 8.2.3 L2, 8.4.1 L2].
- MUST write authorization tests: an authenticated user reading another user's object gets 403/404, an anonymous call gets 401 [Authorization CS "Create Unit and Integration Test Cases"].

Data access
- MUST use parameterised queries or the ORM's expression API; string-formatted SQL (f-strings, `%`, `.format`, `text()` with interpolated values) is a material defect [Database Security CS].
- MUST connect with a dedicated, least-privilege database account, credentials from the environment, never the superuser [Database Security CS].
- MUST wrap multi-step business writes in one transaction so they commit entirely or roll back [ASVS 2.3.3 L2]; MUST use row locks or unique constraints for limited resources instead of check-then-write [ASVS 2.3.4 L2].

Secrets and configuration
- MUST read secrets from the environment or a secrets manager (`pydantic-settings`), never from code, tests, fixtures or committed `.env` files; MUST fail startup on default or empty secrets outside development [Secrets Management CS; template `config.py`].
- MUST disable debug mode and verbose errors in production; MUST NOT expose `.git`, directory listings, TRACE, or internal docs/monitoring endpoints unintentionally [ASVS 13.4.1, 13.4.2 L2, 13.4.3 L2, 13.4.4 L2, 13.4.5 L2].
- MUST allow-list outbound destinations and not follow redirects from untrusted URLs [ASVS 13.2.4 L2, 15.3.2 L2].
- MUST pin dependencies (lock file committed) and keep a remediation path for vulnerable versions [ASVS 15.1.1, 15.2.1].
- Trust boundary headers (`X-Forwarded-For`, `X-Real-IP`, `X-User-ID`) MUST only be honoured from the trusted proxy, never from the client [ASVS 4.1.3 L2, 15.3.4 L2].

Transport, CORS and headers
- MUST serve over TLS; API endpoints MUST NOT auto-redirect HTTP to HTTPS (fail instead) [ASVS 4.1.2 L2]; MUST set `Content-Type` with charset on every body [ASVS 4.1.1].
- CORS MUST use an explicit origin allow-list (never `*` with credentials); MUST send `Cache-Control: no-store` on sensitive responses and the standard security headers (`X-Content-Type-Options: nosniff`, `Strict-Transport-Security`) [REST Security CS].
- MUST allow-list HTTP methods per route and answer others with 405 [REST Security CS].

Errors and logging
- MUST return a generic problem-details body on unexpected errors; stack traces, SQL, file paths and library versions never reach the client [ASVS 16.5.1 L2; Error Handling CS].
- MUST log authentication successes and failures, authorization denials, validation-bypass attempts and unexpected errors, each with time (UTC), request id, actor, action and outcome [ASVS 16.2.1, 16.3.1, 16.3.2, 16.3.3 L2].
- MUST NOT log credentials, tokens, session ids, full card numbers or other sensitive payload fields; MUST encode user-controlled values to prevent log injection (newlines, control characters) [ASVS 16.2.5, 16.4.1 L2; Logging CS "Data to exclude"].
- Logs MUST go to stdout/collector, not web-accessible paths, and be read-only to the application [Logging CS; ASVS 16.4.2 L2].

Reviewer quick scan (each is MATERIAL when found): f-string SQL; route without an auth dependency that mutates or reads per-user data; `secret`/`password`/`token` literal in code; `except Exception: return str(e)`; `allow_origins=["*"]` with credentials; JWT decode without `algorithms=[...]`; `verify=False`; `shell=True` with request data; password stored or compared in plain text; `debug=True` in production settings.
