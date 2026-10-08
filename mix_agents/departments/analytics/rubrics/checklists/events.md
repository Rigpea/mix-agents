## Events and instrumentation checklist (distilled from PostHog docs: product-analytics/best-practices, capture-events, data/events, data/persons, data/anonymous-vs-identified-events, getting-started/identify-users (MIT, /contents/ folder); GrowthBook docs features/basics, experiments.mdx (MIT); Microsoft ExP SRM taxonomy (notes); own rules marked [fleet])

Event catalog first
- MUST write or update `docs/analytics/event-catalog.md` (or the project's declared catalog) before adding a tracking call: one row per event with name, trigger (the exact user or system action), properties with types and allowed values, owner, PII classification and the question it answers [PostHog best-practices "naming convention", "plan"; fleet].
- MUST name events `category:object_action` in lowercase snake_case with a present-tense verb from the catalog's allowed-verb list (`click`, `submit`, `create`, `view`, `add`, `update`, `delete`, `start`, `end`, `cancel`, `fail`, `send`); properties snake_case; no spaces, no camelCase, no past tense [PostHog best-practices].
- MUST NOT create an event that no listed metric, funnel or experiment reads; MUST NOT rename an event in place (add the new name, migrate readers, retire the old one with a date in the catalog) [fleet].
- SHOULD prefer a few events with rich properties over many near-duplicate events (one `checkout:form_submit` with `step`, not five events) [PostHog best-practices].

Identity
- MUST choose one stable unit id per product (user id for logged-in products, device/anonymous id otherwise) and document it; every event carries it as `distinct_id` (or the project's equivalent); the same unit id is the experiment hashing attribute [PostHog data/persons, identify-users; GrowthBook features/basics].
- MUST call identify exactly at login/sign-up with the server-side user id, never with an email or a mutable value; MUST NOT identify the same person under two ids or two people under one (fragmented or merged profiles break funnels and experiments) [PostHog identify-users].
- MUST treat anonymous and identified events as distinct classes: anonymous events carry no person profile and no personal properties; linking happens once through alias/identify at the moment the user becomes known [PostHog anonymous-vs-identified-events].
- MUST NOT let the client choose server-trusted properties (plan, role, revenue); set them server-side or from a trusted source [fleet].

Capture correctness
- MUST fire exposure events from the place the assignment is evaluated (SDK flag evaluation or server assignment), once per unit per experiment, with experiment key and variant, before the treatment renders [GrowthBook experiments.mdx; PostHog exposures].
- MUST send server-side for events that carry money, status changes or anything a blocker/ad-blocker would drop; client-side only for UI interactions [PostHog capture-events].
- MUST include a monotonic timestamp and (for batched sends) preserve order per `distinct_id`; MUST NOT backdate events from the client [PostHog capture-events].
- MUST keep the tracking call idempotent on retry (an event id or insert id) when the transport retries [fleet].
- MUST NOT put secrets, tokens, full URLs with query secrets, free-text user content, or raw PII into properties (see `privacy.md`).

Assignment bias (what instrumentation can do to an experiment) [ExP SRM taxonomy]
- MUST NOT filter, redirect, or load the treatment in a way that loses one arm before its exposure is logged (slow redirect, treatment-only crash, treatment-only bot filter).
- MUST NOT key deduplication or joins on anything the treatment changes.
- MUST log exposure for both arms symmetrically, including the control.

Data QA rules (shipped with the instrumentation, `docs/analytics/data-qa.md`) [fleet]
- MUST list for each event: expected volume per day (order of magnitude), required properties (null rate 0), and the join key to the warehouse or product table.
- MUST include a smoke test that fires each new event in a test environment and asserts it arrives with the catalogued properties.
- SHOULD define freshness (max lag) and a daily row-count check per event with an alert threshold.

MATERIAL: event not in the catalog or catalog row inconsistent with the code; wrong or mutable identity key; identify with email; PII or secret in a property; exposure logged after render or only for one arm; money/status events sent only from the client; renamed event without migration. MINOR: naming-style deviation on an internal event, missing owner column, missing volume estimate.
