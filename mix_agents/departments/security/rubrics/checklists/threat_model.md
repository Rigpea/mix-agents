## Threat model checklist (distilled from the OWASP Threat Modeling Cheat Sheet and Secure Product Design Cheat Sheet (CC BY-SA 4.0, restated), OWASP API Security Top 10 2023 (CC BY-SA 4.0), NIST SSDF PW.1/PW.2; ids in brackets)

A threat model is a short artefact (`docs/security/threat-model.md`, one per service or feature with security impact), written before or with the implementing task, and re-read at review. It answers the cheat sheet's four questions in order: what are we working on, what can go wrong, what are we going to do about it, did we do a good enough job.

What are we working on (system model)
- MUST name the assets worth protecting in one list: user data classes (credentials, tokens, PII, payment, health), secrets, availability of each user journey, audit integrity [Threat Modeling CS "System Modeling"].
- MUST draw the data flows as text: each entry point (route, queue consumer, webhook, CLI, scheduled job, agent tool), what crosses it, and the trust boundary it crosses (internet -> API, API -> DB, service -> third-party API, model output -> code, worker -> repository). A table with columns `flow | from | to | data | boundary | authn | authz` is enough; no diagram tool is required.
- MUST state the trust assumptions explicitly ("the gateway authenticates every request", "the DB is only reachable from the API", "fetched web content is untrusted") so a reviewer can refute them.
- SHOULD apply the five focus areas of secure product design to the model: context (who uses it, where it runs), components (what it is made of, including dependencies), connections (every link in the data flows), code, configuration [Secure Product Design CS].

What can go wrong (threat identification)
- MUST walk STRIDE over every boundary and record at least one considered threat per category or "n/a with reason": Spoofing (authentication), Tampering (integrity), Repudiation (accounting), Information disclosure (confidentiality), Denial of service (availability), Elevation of privilege (authorization) [Threat Modeling CS, STRIDE table].
- MUST check the API Top 10 2023 against every API boundary and record the applicable ones by id: API1 object-level authorization, API2 authentication, API3 object-property-level authorization (excessive data exposure and mass assignment), API4 unrestricted resource consumption, API5 function-level authorization, API6 sensitive business flows, API7 SSRF, API8 misconfiguration, API9 inventory (undocumented or old endpoints), API10 unsafe consumption of third-party APIs.
- MUST include abuse cases written as a misuser story ("as an attacker holding a valid low-privilege token I ..."), at least one per user journey that moves money, data or permissions; MUST include the agent-specific cases when a model acts on fetched content or tool output (see agent_safety.md).
- SHOULD rate each threat by likelihood and impact (low/medium/high) and cite the severity rubric (severity.md) for what blocks.

What are we going to do about it (response)
- MUST record for every threat one of: mitigate (which control, where in the code, which test proves it), eliminate (which feature or flow is removed), transfer (which party or insurance), accept (who accepted, why, expiry) [Threat Modeling CS "Response and Mitigations"].
- MUST apply least privilege and separation of duties (no component has more rights than its flow needs; the agent that writes code is not the one that merges), defence in depth (a second control behind every boundary control) and zero trust (every internal call authenticates and authorizes too) [Secure Product Design CS principles 1-3].
- MUST map each mitigation to a requirement id in ASVS 5.0 or a cheat sheet so the auditor can verify it (controls.md).

Did we do a good enough job (review and validation)
- MUST be reviewed by someone other than the author (the board's second seat counts); the review confirms the model matches the code that exists, not the code that was planned [Threat Modeling CS "Review and Validation"; SSDF PW.2].
- MUST be updated when a boundary changes: a new route, a new data store, a new third-party integration, a new agent tool, a new consumer of the API. The ADR rule applies: an architecture-level change without an updated threat model is a material finding (audit.md).
- MUST keep it short: the cheat sheet's advice is to start with what the team can maintain; a page per service beats a document nobody updates.

Template (copy into docs/security/threat-model.md)
```
# Threat model: <service or feature>   (owner, date, version/commit)
## Assets
## Data flows and trust boundaries   (table: flow | from | to | data | boundary | authn | authz)
## Trust assumptions
## Threats   (table: id | boundary | STRIDE | API Top 10 id | description | likelihood | impact)
## Abuse cases
## Responses   (table: threat id | mitigate/eliminate/transfer/accept | control | code location | test | ASVS id)
## Open risks and accepted exceptions   (owner, compensating control, expiry)
## Review   (reviewer, date, "matches code at <commit>")
```
