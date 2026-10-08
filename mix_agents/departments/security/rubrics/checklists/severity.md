## Severity rubric and blocking rules (the fleet's own, informed by OWASP ASVS levels, the API Security Top 10, NIST SSDF RV.2 and the blueprint's P0/P1/P2 priorities)

Severity is assigned by impact and exploitability of the finding as it exists in the diff or the running service, not by how the scanner labels it. The auditor records `severity` on every finding; the rules below decide what blocks.

| Severity | Definition | Examples | Rule |
|---|---|---|---|
| critical | Exploitable without special access and leads to full compromise, data loss, secret exposure or money movement | secret or private key in a commit or log; authentication bypass; unauthenticated admin or mutating route; SQL/command injection reachable from input; unsafe deserialisation of input; RCE via `eval`/`exec`/`pickle`; TLS verification disabled on a credentialed call; `curl \| sh` or unpinned URL install in build; wildcard CORS with credentials on an authenticated API; prompt-injection path that reaches a tool with write or network scope | BLOCKS the task, the merge and the release; no exception possible for secrets (rotate + remove); others need an owner-signed exception with a compensating control and an expiry <= 30 days |
| high | Exploitable by an authenticated or local user, or by a known public vulnerability with a fix available | missing object-level authorization (IDOR); mass assignment of privileged fields; missing rate limit on credential endpoints; known CRITICAL/HIGH CVE in a direct dependency with a fix; SSRF without an allow-list; CSRF on cookie-authenticated state change; secrets or PII written to logs; debug mode in a non-dev config | BLOCKS merge and release; a feature task may be accepted only with the fix task opened and linked (exception record required) |
| medium | Weakens a control or needs an unlikely precondition; or a known MEDIUM CVE | missing security headers / CSP; verbose error bodies; missing negative tests on an auth route; weak but not broken crypto parameters; unpinned transitive dependency; missing threat-model update for a boundary change | reported as material on security-sensitive tasks (auth, payments, data export, admin), minor otherwise; MUST be fixed before release unless excepted |
| low | Hardening and hygiene | naming, extra logging detail, missing `SECURITY.md`, an informational scanner note | minor; tracked, never blocks |

Exceptions (how a finding is accepted instead of fixed)
- MUST record: finding id and location, severity, owner (a human), justification, compensating control, expiry date (<= 30 days critical, <= 90 days high, <= 180 days medium), and the review date. Exceptions live in `docs/security/exceptions.md` in the repository, never only in chat or a PR comment (blueprint P-rules).
- An expired exception is a new finding at its original severity.
- "The scanner is wrong" is a valid justification only with evidence (the code path, the test that proves the control); then the fingerprint goes to the tool's ignore file through the owner (`.gitleaksignore`, `.semgrepignore`, Trivy `.trivyignore`), never by the worker.

Scanner absent
- When a planned scanner is not installed (as of 2026-10-07: semgrep, bandit, pip-audit, trivy, osv-scanner are absent on this machine; gitleaks present), the evidence records `scanner: absent` for that check. For a release that is a HIGH finding (unknown dependency state); for a feature task it is MEDIUM. Pretending a scan ran is a critical process finding.

Mapping to the fleet's gates
- The harness's mechanical findings (static scan rules, gitleaks, dependency scan) are authoritative: a PASS from the auditor with a mechanical critical/high finding becomes FAIL (same rule as the backend audit).
- The board's review cannot waive a critical finding; only an owner-signed exception can, and never for secrets.
