# HIPAA overview (notes only; read 2026-10-07; not legal advice)

Sources: https://www.hhs.gov/hipaa/for-professionals/index.html (HHS Office for Civil Rights; the site refused automated
fetches with HTTP 403 on 2026-10-07, so the department relied on the CDC's public-health-law summary at
https://www.cdc.gov/phlp/php/resources/health-insurance-portability-and-accountability-act-of-1996-hipaa.html and on the
rules as published at 45 CFR Parts 160 and 164). Works of the US Government, public domain; nothing is reproduced here.

## When it applies

HIPAA's privacy and security rules bind **covered entities** and their **business associates**:

- Covered entities: health plans; health care clearinghouses; health care providers that transmit health information
  electronically in connection with a HIPAA transaction (claims, eligibility, referrals, payment).
- Business associates: any person or organisation that creates, receives, maintains or transmits protected health
  information on behalf of a covered entity (billing services, cloud hosting of PHI, analytics vendors, an LLM API that
  sees PHI), and their subcontractors. A written Business Associate Agreement (BAA) is required before PHI is shared.

A consumer wellness app, a fitness tracker or a general-purpose SaaS that is *not* working for a covered entity is usually
not covered by HIPAA, even when it handles health data; state consumer-health laws and the FTC Health Breach Notification
Rule may apply instead. That boundary is the owner's decision with counsel; the department records the question.

## Protected health information (PHI)

Individually identifiable health information held or transmitted by a covered entity or business associate in any form:
information about past, present or future physical or mental health, the provision of care, or payment for care, that
identifies or could reasonably identify the individual. De-identified data (the Safe Harbor removal of 18 identifier types,
or expert determination) is outside the rules. Electronic PHI (ePHI) is PHI in electronic form.

## The three rules

- **Privacy Rule** (45 CFR 164 Subpart E): sets limits on uses and disclosures of PHI (permitted for treatment, payment and
  health care operations; otherwise authorisation or a listed exception), the minimum-necessary standard, individuals'
  rights (access within 30 days, amendment, accounting of disclosures, notice of privacy practices).
- **Security Rule** (Subpart C): for ePHI, requires administrative safeguards (risk analysis and risk management, workforce
  training, access management, contingency planning, BAAs), physical safeguards (facility and device controls, media
  disposal), and technical safeguards (unique user identification, access controls, audit controls, integrity controls,
  authentication, transmission security). Standards are either required or "addressable" (implement or document why an
  alternative is reasonable). Encryption is addressable but is the practical expectation; the 2025 proposed rule would make
  it required.
- **Breach Notification Rule** (Subpart D): breaches of unsecured PHI must be reported to affected individuals without
  unreasonable delay and within 60 days, to HHS (annually if under 500 people, within 60 days if 500 or more) and, for 500+
  in a state, to prominent media. Encrypted data per HHS guidance is "secured" and its loss is not a reportable breach.

## Engineering consequences the department checks for

- PHI never in logs, URLs, analytics events, error reports or prompts to third-party models without a BAA.
- Role-based access with unique accounts; audit logging of who read which record; automatic logoff; encryption in transit
  (TLS) and at rest; backups and a tested restore (contingency plan); integrity controls.
- The data inventory names where PHI lives, which vendors touch it, and whether each has a BAA.
- Retention: HIPAA requires documentation (policies, risk analyses) to be kept for six years; medical-record retention is
  state law.

## Questions the department puts to the owner (recorded in `docs/compliance/applicability.md`)

1. Is the product used by or on behalf of a covered entity (provider, plan, clearinghouse)? If yes, which role: covered
   entity or business associate?
2. Which data elements are PHI? Which identifiers are stored with health information?
3. Which vendors receive PHI, and does each have a signed BAA?
4. Is PHI encrypted in transit and at rest, and who can read it (role list)?
5. What is the breach-response procedure and who owns the 60-day clock?
