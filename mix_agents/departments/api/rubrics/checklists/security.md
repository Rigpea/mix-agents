## API boundary security checklist (distilled from the Zalando security chapter (CC BY 4.0, backend copy), OWASP ASVS 5.0 V4/V8 and the REST Security cheat sheet (CC BY-SA 4.0, backend copies, restated), OpenAPI 3.2.1 security objects (vendored); fleet-only rules marked [fleet])

Authentication and authorization at every boundary
- Every operation MUST declare its security scheme in the contract and the implementation MUST enforce it; public operations MUST be explicitly marked (`security: []`) [OAS: Security Requirement Object; Zalando 104].
- MUST authorize per operation AND per object: a caller may only read or change the objects it owns or is granted (no IDOR); 404 is returned when existence must not be revealed [ASVS V4; backend security.md].
- MUST use scopes/permissions per operation with least privilege; MUST NOT hand a third-party credential more scope than the integration needs; credentials come from the environment or secret store, never from code or the contract [Zalando 105; ASVS V8].
- Service-to-service calls MUST authenticate (mTLS, signed tokens or API keys per caller); MUST NOT trust network location [fleet].

Input and output
- MUST validate every input at the boundary against the contract's schema (types, formats, ranges, sizes, enums); unknown fields SHOULD be ignored for requests the contract declares tolerant, rejected otherwise; validation failures return 422 problem details [ASVS V5; fleet rule].
- MUST cap request body size and collection page size; MUST reject unsupported media types with 415 [Zalando 172; fleet].
- Responses MUST NOT include secrets, tokens, internal ids beyond the contract, or stack traces; error `detail` is written for the client, not the developer [RFC 9457 §5; ASVS V14].

Outbound integrations
- MUST allow-list outbound hosts for integrations (no user-controlled URLs fetched directly: SSRF); MUST verify TLS; MUST set timeouts [ASVS V12/V13; fleet].
- Third-party API keys MUST be rotated on exposure and never logged; logs carry request ids, not credentials [ASVS V7].

Webhooks and callbacks
- Incoming webhooks MUST be signature-verified and replay-protected before any processing (see resilience.md); callback URLs registered by clients MUST be validated against an allow-list and use HTTPS [fleet].

Transport and headers
- MUST serve HTTPS only; MUST set `Cache-Control: no-store` on responses with personal data; CORS MUST allow-list origins and MUST NOT combine `*` with credentials [REST Security cheat sheet; backend static scan SEC-CORS].
