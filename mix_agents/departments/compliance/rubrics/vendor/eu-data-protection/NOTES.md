# EU data protection (GDPR) overview (notes only; read 2026-10-07; not legal advice)

Source: https://commission.europa.eu/law/law-topic/data-protection_en (the European Commission's data-protection topic
page and its sub-pages on the rules for business and organisations). The Commission's reuse policy (Decision 2011/833/EU)
permits reuse with attribution for most of its documents; nothing is reproduced here, these are the department's notes.
The legal text is Regulation (EU) 2016/679 (the General Data Protection Regulation), applicable since 25 May 2018.

## Applicability in one paragraph

The GDPR applies to the processing of **personal data** (any information relating to an identified or identifiable natural
person: names, emails, identifiers, location data, online identifiers such as IP addresses and cookies, and factors
specific to a person) by organisations established in the EU/EEA, and to organisations outside the EU that offer goods or
services to people in the EU or monitor their behaviour there. It applies to automated processing and to structured
manual filing systems. It does not matter where the data are stored.

## Roles

- **Controller**: decides why and how personal data are processed. Carries most obligations.
- **Processor**: processes on the controller's documented instructions (a hosting provider, an analytics vendor, an LLM
  API). Needs a written contract (Article 28) with the controller.
- **Data Protection Officer**: required for public bodies and for large-scale regular monitoring or large-scale processing
  of special categories.
- **Supervisory authority**: the national regulator; the lead authority is where the main establishment is.

## Principles (Article 5) the checklist encodes

Lawfulness, fairness and transparency; purpose limitation; data minimisation; accuracy; storage limitation (retention);
integrity and confidentiality (security); accountability (the controller must be able to demonstrate compliance).

## Lawful bases (Article 6)

Consent (freely given, specific, informed, unambiguous, as easy to withdraw as to give); contract; legal obligation; vital
interests; public task; legitimate interests (requires a balancing test and must not override the person's rights). Special
categories (health, biometrics for identification, racial or ethnic origin, political opinions, religious beliefs, trade
union membership, sex life or orientation, genetic data) need an Article 9 condition on top, usually explicit consent.

## Individual rights the system must be able to serve

Information (privacy notice at collection); access (a copy of their data); rectification; erasure ("right to be
forgotten", with exceptions); restriction; portability (machine-readable export for data provided under consent/contract);
objection (including to direct marketing, absolute); not to be subject to solely automated decisions with legal or
similarly significant effects without safeguards. Requests are answered without undue delay and within one month.

## Obligations with engineering consequences

- Data protection by design and by default (Article 25): minimisation, pseudonymisation, least access, privacy-protective
  defaults, which is what the department's privacy checklist mechanises where it can.
- Records of processing activities (Article 30): the data inventory the department requires is the small-team version.
- Data protection impact assessment (Article 35) before high-risk processing (systematic monitoring, large-scale special
  categories, new technologies with significant effects, profiling with legal effects).
- Security of processing (Article 32): appropriate technical and organisational measures (encryption, pseudonymisation,
  resilience, restoration, regular testing).
- Personal data breach notification to the authority within 72 hours where there is a risk to individuals, and to the
  individuals when the risk is high (Articles 33-34).
- International transfers (Chapter V): outside the EEA only to adequate countries (UK, Japan, Switzerland, the EU-US Data
  Privacy Framework for certified US companies, and others on the adequacy list) or with safeguards (Standard Contractual
  Clauses, Binding Corporate Rules) plus a transfer risk assessment. Calling a US-hosted model or analytics API with
  personal data is a transfer.
- Fines up to 4% of global annual turnover or EUR 20 million.

## Questions the department puts to the owner (recorded in `docs/compliance/applicability.md`)

1. Does the product collect or infer anything about identifiable people (accounts, emails, IPs, analytics, support
   messages, uploaded content)? If yes, list the data elements and the purpose for each.
2. Are any users in the EU/EEA (or the UK, which keeps a near-identical regime)? Does the product target them?
3. For each purpose, which lawful basis, and where is the privacy notice?
4. Which processors receive personal data (hosting, email, analytics, payment, LLM APIs)? Is there a contract, and is the
   data leaving the EEA?
5. How are access, export and deletion requests fulfilled, and within what time?
6. What is the retention period per data element, and what deletes the data when it expires?
7. Is any processing high risk (profiling, monitoring, special categories, children)? Then a DPIA is needed before launch.
