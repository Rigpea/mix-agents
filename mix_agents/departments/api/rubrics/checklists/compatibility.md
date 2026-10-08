## Compatibility checklist (distilled from the Zalando RESTful API Guidelines chapters compatibility / deprecation (CC BY 4.0, backend copy), OpenAPI 3.2.1 (Apache-2.0, vendored), Pact docs (MIT, vendored); fleet-only rules marked [fleet])

Rules for changing a published interface
- MUST NOT break backward compatibility: clients built against the previous contract keep working [Zalando 106]. Compatible (additive) changes: new optional request fields, new response fields, new operations, new enum values only where the contract says the enum is open [Zalando 107, 112].
- Breaking changes (MUST be avoided; if unavoidable, a new version): removing or renaming a field or operation, making an optional field required, changing a type or format, narrowing an accepted range, changing a status code's meaning, changing authentication [Zalando 106, 115].
- Clients MUST be tolerant readers: ignore unknown response fields, accept new enum values where declared open, never fail on added headers [Zalando 108].
- Versioning: prefer compatible extension; when a breaking change is unavoidable use media-type versioning or a new resource, never a URL path version [Zalando 113, 114, 115].

Deprecation
- MUST obtain approval of the affected consumers before deprecating or removing an operation [Zalando 185].
- MUST announce deprecation in the contract (`deprecated: true` on the operation or schema) and via response headers `Deprecation` and `Sunset` with the dates; SHOULD add a `Link` to the migration note [Zalando 187, 189, 190; OAS: Operation Object `deprecated`].
- MUST keep deprecated operations working until the sunset date and MUST monitor their use before removal [Zalando 191, 193].
- Consumers MUST NOT start using a deprecated operation [Zalando 192].

Breaking-change detection (what the reviewer and the harness do)
- MUST diff the exported OpenAPI document against the previously merged one and list every removed path/operation, removed or retyped property, newly required field, removed enum value, or changed status code; any such item without a documented version step is MATERIAL [fleet].
- SHOULD keep the previous document under `docs/api/openapi.<version>.json` so the diff is reproducible [fleet].

Consumer-driven contracts (Pact), when two services the fleet builds integrate
- Pact tests are unit tests for the consumer's API client: they exercise request creation and response handling and record the interactions as a pact (contract) [Pact: consumer, "golden rule"].
- Consumer tests MUST assert only what the consumer relies on; use loose (type/regex) matchers for responses, exact matching only for what the consumer sends [Pact: consumer, "only make assertions about things that will affect the consumer"].
- The provider MUST verify the pacts against a locally running instance in CI, stubbing only below the layer that reads the request body; verification results are published and `can-i-deploy` answers whether the version is safe to deploy against what is in production [Pact: provider, verifying_pacts, sharing_pacts].
- Provider states (`given`) set up the data a scenario needs; they are the provider's responsibility and MUST be deterministic [Pact: provider_states].
- Pact tests MUST NOT be used for functional testing of the provider; those tests belong to the provider [Pact: consumer].
