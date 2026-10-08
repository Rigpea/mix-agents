## Analytics privacy checklist (distilled from PostHog docs data/anonymous-vs-identified-events, data/persons, data/events-retention, product-analytics/capture-events (MIT); Kohavi, Tang & Xu ethics chapter (notes); Microsoft ExP "Universal insights despite data boundaries" (title only); own rules marked [fleet]; detailed legal applicability belongs to the compliance department)

Consent and identity
- MUST capture only anonymous events (no person profile, no identifying properties, no cross-site identifier) until the user has consented where consent is required, or is in a logged-in relationship that the product's privacy notice covers [PostHog anonymous-vs-identified-events].
- MUST honour opt-out: a user who opts out gets no further events and no profile enrichment; the SDK opt-out flag is read before every capture; MUST NOT work around blockers for anything that is not strictly necessary telemetry [fleet].
- MUST NOT use an email, phone number or name as the `distinct_id`; use an opaque user id and keep the mapping in the product database [PostHog identify-users].
- MUST classify each catalog property as none / pseudonymous / personal / sensitive; sensitive categories (health, finances beyond amounts, precise location, children, protected characteristics) MUST NOT be sent to the analytics store without a named reason approved in the catalog [fleet].

Minimisation
- MUST NOT capture free-text user input, form field contents, full request URLs with tokens, IP addresses beyond coarse geo, or screenshots/recordings by default; autocapture MUST be configured to mask inputs and text when enabled [PostHog capture-events].
- MUST capture the smallest set of properties that answers the catalogued question; "might be useful later" is not a reason.
- SHOULD aggregate server-side where possible (send the count, not the list).

Retention and deletion
- MUST state the retention period for events and for person profiles in `docs/analytics/data-qa.md`, aligned with the vendor plan's limits and the product's privacy notice [PostHog events-retention].
- MUST have a documented path to delete a person and their events on request within the policy window, including from exported copies and warehouse tables [fleet].
- MUST keep experiment assignments and read-outs without personal data (counts and aggregates only) so that experiment records can outlive deleted profiles.

Experiments on people [Kohavi ethics]
- MUST assess risk before launch: an experiment that can plausibly harm users (withholding safety information, price discrimination, dark patterns) is out of scope for an A/B test and needs the owner's explicit decision.
- MUST keep the control experience at least as good as the current product; a treatment that degrades a guardrail is stopped (see `experiments.md`).
- SHOULD disclose experimentation in the privacy notice in general terms.

Security of analytics data
- MUST send events over TLS with a project write key only (never a personal or admin API key in client code); analytics admin keys live in `.env` like every other secret [fleet].
- MUST restrict read access to raw events; dashboards show aggregates.

MATERIAL: identifying property or profile before consent where consent is required; PII or secret in a property; email as distinct id; sensitive category without an approved reason; no deletion path; no retention statement; admin key in client code. MINOR: autocapture on without a documented masking review, disclosure wording missing.
