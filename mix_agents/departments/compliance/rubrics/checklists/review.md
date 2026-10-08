## Compliance review checklist (what the planner and the board look for before accepting work that touches people, pages, data or dependencies; fleet rules marked [fleet])

When this department is the right one
- A user-facing page, form, component or document (accessibility); storage or transmission of anything about identifiable people (privacy); a new dependency, vendored code, font, dataset or model, or a release that ships third-party code (licensing); a new market, customer type or data category (applicability).
- When the objective is primarily building a feature, the owning department (backend, design, frontend) builds it and this department's checks still run in the harness; a compliance task is created only for the compliance artefacts (inventory, applicability, licence inventory) or for remediation.

Plan shape
- One task per artefact or remediation surface: "make signup.html conform to WCAG 2.2 AA", "remove personal data from logs and add the data inventory", "declare the licence and vendor notices", "write the applicability document for the EU launch". Tasks name the files they touch.
- Every task's acceptance criteria name the mechanical rule ids they clear (A11Y-*, PRIV-*, LIC-*, COMP-*) and the manual checks they will record.
- No "audit everything" tasks: the harness's scanner is the audit; tasks fix what it finds and document what it cannot see.

What the reviewer verifies in the evidence
- `compliance-checks` ran and is clean, or every remaining finding is explained as a false positive with the file and line (false positives are rare: an `alt` the regex did not see, a word matching a PII name in a non-personal context).
- The axe block, when Chrome was available: no serious/critical violations on scanned pages; moderate/minor listed as follow-ups.
- The inventory and applicability documents exist, are complete under every heading, carry no placeholders, and every third party in code (SDK imports, API hosts) appears in the inventory.
- Logs and URLs: grep of the diff shows ids, not personal data; password handling uses a slow hash.
- Licensing: LICENSE present and matches metadata; vendored directories have licences; new dependencies classified; nothing outside the permissive class without an owner decision line.
- Tests: the task's tests pass; accessibility fixes come with a test (the HTML under test has labels/alt/lang) or a recorded manual pass.

What is MATERIAL for acceptance (the board rejects)
- Any A11Y-*/PRIV-*/LIC-*/COMP-* finding on files this task wrote; serious/critical axe violations; personal data in a log or URL; a plaintext password column; a missing or placeholder inventory/applicability document when the trigger is present; a missing LICENSE or an invalid licence id; a non-permissive dependency added without a decision line; legal conclusions written as facts ("GDPR does not apply") without the reason.

What is MINOR (accepted with follow-up)
- Moderate/minor axe items; heading-level nits; missing `autocomplete` tokens on non-personal fields; inventory rows lacking a retention period for non-sensitive data (must be filled before release); licence inventory without content/font licences.

Hand-offs
- Security department for secrets, authn/authz defects and dependency vulnerabilities; design department for contrast tokens and component states; docs department for the privacy notice's prose; vcs department for release notices (THIRD_PARTY_NOTICES in the release artefact).
