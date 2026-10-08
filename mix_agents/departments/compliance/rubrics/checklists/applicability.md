## Applicability checklist (which regimes apply, and what to ask the owner; distilled from the GDPR overview, HIPAA notes, WCAG 2.2 conformance requirements and the OSI/SPDX material cited in the other checklists; fleet rules marked [fleet]). The department does not give legal advice: it records the facts, the questions and the owner's decisions in `docs/compliance/applicability.md`.

The applicability document
- MUST exist at `docs/compliance/applicability.md` as soon as the project has a user interface or stores anything about people, with these headings: `Scope` (what the product does, who uses it, where), `Personal data` (yes/no and the inventory link), `Jurisdictions` (where users and servers are), `Special categories` (health, children, financial, biometrics, criminal), `Accessibility` (target level and legal driver), `Licensing` (the project licence and any non-permissive dependency), `Decisions` (owner decisions with dates), `Open questions` [fleet rule COMP-NO-APPLICABILITY: personal-data fields or HTML pages with no applicability document is MATERIAL].
- MUST be updated in the same change that adds a new data element, a new third party, a new market or a new user-facing surface.

Questions that decide the regimes
- Personal data at all? Accounts, emails, IPs, analytics, uploads, support chats, payment details, logs with user ids. If none: say so and why (the fleet still checks logs and URLs).
- Users or targeting in the EU/EEA or UK? Then the GDPR / UK GDPR applies regardless of where the company is: lawful basis, notice, rights, DPIA for high-risk processing, transfers.
- Users in California or other US states with privacy statutes (CCPA/CPRA, Virginia, Colorado, Connecticut, Texas, ...)? Thresholds are by revenue or records; record the answer and the thresholds checked.
- Health information handled for or by a provider, plan or clearinghouse? Then HIPAA (covered entity or business associate, BAAs, Security Rule safeguards). Consumer health data outside HIPAA: state consumer-health laws (Washington My Health My Data) and the FTC Health Breach Notification Rule.
- Children under 13 (US COPPA) or under 16 (GDPR consent age, varies by member state)? Then verifiable parental consent and heavier minimisation.
- Payment card data stored, processed or transmitted? Then PCI DSS: prefer a hosted payment page / tokenisation so card numbers never touch the project.
- Public-sector or education customers? Then accessibility obligations (EU Web Accessibility Directive, US Section 508, state laws), and in the EU the European Accessibility Act for consumer products and services from 28 June 2025.
- Financial, telecoms, critical infrastructure, AI systems with high-risk uses? Record the sector regime as an open question for counsel (DORA, NIS2, the EU AI Act's obligations by risk tier).
- Open-source distribution of the project itself, or a SaaS? Decides which copyleft terms bite (GPL on distribution, AGPL on network use).

Accessibility conformance
- MUST state the target: WCAG 2.2 AA is the fleet default for everything with a UI; A only is never the target; AAA is opt-in per criterion.
- MUST note the legal driver when there is one (public body, EU consumer services, US ADA/508, contractual) and the date obligations start.
- MUST record how conformance was checked (automated rules, axe run, manual keyboard/screen-reader pass) and what remains unchecked.

Decisions and questions
- MUST write each owner decision as a dated line: date, decision, who decided, basis (which question it answers). Decisions never live only in chat.
- MUST write each unresolved item under `Open questions` with the recommended default; the fleet proceeds under the default and says so in the task summary; the owner may overturn it.
- MUST NOT mark a regime "not applicable" without a one-line reason that could be checked (no EU users because the product is gated to one US company's employees, for example).
