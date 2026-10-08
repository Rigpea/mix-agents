## Privacy checklist (distilled from the NIST Privacy Framework v1.0 Core (public domain; notes under rubrics/vendor/nist-privacy-framework), the GDPR principles via the European Commission's overview (notes under rubrics/vendor/eu-data-protection) and HIPAA (notes under rubrics/vendor/hipaa); fleet rules marked [fleet]). Not legal advice: the checklist makes privacy decisions visible and testable; the owner and counsel make the legal calls.

Inventory and mapping (NIST ID.IM-P; GDPR Article 30 records)
- MUST keep `docs/compliance/data-inventory.md` current whenever code stores, receives or sends personal data: one row per data element with system/table, purpose, source, lawful basis (if GDPR applies), retention period, who can access it, and every third party it is sent to [fleet rule PRIV-PII-NO-INVENTORY: personal-data fields in code with no inventory file is MATERIAL].
- MUST treat as personal data at least: names, emails, phone numbers, postal addresses, government ids (SSN, passport, national id), dates of birth, IP addresses and device ids, precise location, account ids that map to a person, photos and voice, free-text fields people type about themselves, and any health, biometric, financial, ethnic, religious, political, union, sexual-life or criminal data (special categories: extra care, explicit basis).
- MUST map data flows: where it is collected, where it is stored, which services (hosting, email, analytics, payments, LLM APIs, error trackers) receive it, and in which country each runs; a flow to a third party is a disclosure and, outside the EEA, a transfer.

Minimisation and purpose (NIST CT.DP-P, CT.PO-P; GDPR Articles 5, 25)
- MUST collect only fields the stated purpose needs; every optional field is optional in the schema and the form; MUST NOT collect "for later".
- MUST use the least identifying form that works: pseudonymous ids in analytics and logs, hashed or tokenised identifiers in joins, aggregated or bucketed values in reports, k-anonymity or differential noise for shared datasets.
- MUST default to the privacy-protective setting (opt-in, not opt-out, for marketing, tracking, public profiles, location sharing).
- MUST NOT send personal data to a model API, analytics vendor or error tracker unless the inventory lists that vendor for that purpose and the owner has agreed the contract (processor agreement / BAA) [fleet: the model clients the fleet writes strip or pseudonymise user-identifying fields before the request].

Logs, URLs, errors (NIST PR.DS-P; HIPAA technical safeguards)
- MUST NOT write personal data, secrets or tokens to logs, metrics labels, traces, error reports or analytics events: log ids, not emails; counts, not names; structured fields with an allow-list, not whole request bodies [fleet rule PRIV-LOG-PII].
- MUST NOT put personal data in URL paths or query strings (they land in access logs, browser history, referrers, caches): `/users/{id}`, never `/users/{email}`; POST bodies or headers for anything identifying [fleet rule PRIV-PII-IN-URL].
- MUST store passwords only as salted slow hashes (argon2id, scrypt, bcrypt); a `password` column with a string type is a defect; name the column `password_hash` [fleet rule PRIV-PLAINTEXT-SECRET-FIELD].
- MUST scrub personal data from debug output, fixtures, screenshots and test data; synthetic data in tests, never production exports.

Retention and deletion (NIST CT.DM-P; GDPR storage limitation; HIPAA documentation retention)
- MUST give every personal-data element a retention period and a mechanism that enforces it (TTL, scheduled job, partition drop); "indefinitely" is a decision the owner signs, not a default.
- MUST implement deletion that reaches backups' restore procedure, caches, search indexes, analytics, and third parties (a deletion request to the processor), and MUST write what deletion does and does not cover in the inventory.
- MUST keep audit logs of access to sensitive records (who read what, when) where health, financial or special-category data is involved, and keep those logs free of the data itself.

Transparency and requests (NIST CM.AW-P; GDPR Chapter III)
- MUST have a privacy notice at the point of collection that says what is collected, why, for how long, who receives it, and how to exercise rights; MUST link it from every sign-up form.
- MUST be able to serve access (export) and erasure requests for a user from a single documented procedure or endpoint, within the regime's deadline (GDPR one month; HIPAA access 30 days); portability exports are machine-readable (JSON/CSV).
- MUST record consent as an event (what text, when, which version) when consent is the basis, and make withdrawal as easy as giving it.
- MUST NOT use dark patterns: pre-ticked boxes, "reject" harder than "accept", nagging, or bundling unrelated consents.

Protection (NIST PR-P; GDPR Article 32; HIPAA Security Rule)
- MUST encrypt personal data in transit (TLS everywhere, including internal hops that cross a network boundary) and at rest (disk or column encryption for sensitive elements; secrets in a secret store, never in the repo or image) [fleet: the security department's gitleaks and bandit gates still apply].
- MUST enforce least-privilege access: per-role authorisation checks at the data layer, unique accounts, no shared credentials, admin access logged.
- MUST separate development/test from production data; MUST NOT copy production personal data to laptops or staging without the owner's written approval and masking.
- MUST have a breach procedure: who is paged, how affected records are identified, the 72-hour (GDPR) or 60-day (HIPAA) clocks, and a template for notices; it lives in `docs/compliance/` or the runbooks.

Process [fleet]
- MUST run `python -m mix_agents.departments.compliance.checks .` before finishing (PII in logs/URLs, plaintext password fields, missing inventory, missing applicability doc).
- MUST stop and record an open question in `docs/compliance/applicability.md` instead of guessing when the lawful basis, the retention period, a transfer or a special category is unclear; the owner decides.
