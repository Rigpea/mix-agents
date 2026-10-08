## Contract checklist (distilled from the OpenAPI Specification 3.2.1 / 3.1.2 (Apache-2.0, vendored), AsyncAPI 3.1.0 (Apache-2.0, vendored), Zalando RESTful API Guidelines (CC BY 4.0, backend copy), RFC 9457 (IETF, vendored verbatim), Spectral docs (backend copy); fleet-only rules marked [fleet])

Contract first
- MUST write or update the contract (OpenAPI document for HTTP, AsyncAPI document for events) in the same change as the implementation; when external consumers depend on the interface the contract is agreed BEFORE implementation and the implementation is judged against it [Zalando 151, 111].
- MUST keep the generated document (FastAPI `app.openapi()`) as the artefact reviewers read; the harness exports it to `openapi.json` and lints it with Spectral [fleet, backend department].
- MUST NOT describe behaviour the code does not implement, and MUST NOT implement a response the contract does not describe (the Schemathesis conformance run treats an undocumented status, content type or schema as a violation) [fleet].

OpenAPI document rules (3.1.x / 3.2.x)
- MUST set `openapi`, `info.title`, `info.version` (the contract's version, not the app's build), and `info.description`; SHOULD set `info.contact` and `info.license` [OAS: OpenAPI Object, Info Object].
- MUST list `servers` with the environments the contract is served from (no implied localhost in a shared document) [OAS: Server Object].
- Every operation MUST have a unique `operationId` (tools and consumer contracts key on it), a `summary`, and at least one `tag`; tags MUST be declared in the top-level `tags` with descriptions [OAS: Operation Object, Tag Object].
- Every operation MUST declare `responses` for the success code AND for every error it can raise (400, 401, 403, 404, 409, 422, 429, 5xx as applicable), each error with media type `application/problem+json` and a schema that is RFC 9457 Problem Details (`type`, `title`, `status`, `detail`, `instance`; extension members allowed) [OAS: Responses Object; RFC 9457 §3].
- MUST define reusable schemas, parameters, responses and security schemes under `components` and reference them with `$ref`; MUST NOT duplicate inline schemas across operations [OAS: Components Object].
- MUST declare `securitySchemes` and apply `security` per operation (or globally with explicit `security: []` on public operations) [OAS: Security Scheme Object, Security Requirement Object].
- SHOULD include `examples` (or `example`) for request bodies and the primary responses; examples MUST validate against their schemas [OAS: Example Object].
- Parameters MUST declare `in`, `required` and a schema; path parameters MUST be `required: true` and match the path template [OAS: Parameter Object, Path Templating].
- JSON bodies MUST be objects at the top level, snake_case properties, RFC 3339 dates, decimals as strings for money [Zalando 110, 118, 169, 171].

AsyncAPI document rules (3.1.0), only when the system has events or messages
- MUST set `asyncapi`, `info`, `servers` (protocol and host) and `defaultContentType` [AsyncAPI: AsyncAPI Object, Servers Object].
- Every channel MUST have an address and the `messages` it carries; every message MUST have a `payload` schema (JSON Schema or a Multi Format Schema), a `name`/`title`, and SHOULD carry `headers` and a `correlationId` [AsyncAPI: Channel Object, Message Object, Correlation ID Object].
- Operations MUST declare `action` (`send` | `receive`) and `channel`; reply flows MUST use `reply` with a reply address [AsyncAPI: Operation Object, Operation Reply Object].
- Message schemas MUST be versioned with the same compatibility rules as HTTP contracts (see compatibility.md); consumers MUST ignore unknown fields [fleet, Zalando 108].

Review of a contract diff
- MUST diff the exported document against the previous version and classify every change as additive, deprecating or breaking (see compatibility.md) [fleet].
- MUST run Spectral on the document; `error` findings are material, `warn` findings are listed [fleet, backend department].
