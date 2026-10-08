# NIST Privacy Framework v1.0 (notes only; read 2026-10-07)

Source: https://www.nist.gov/privacy-framework and the Core PDF https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.01162020.pdf
(NIST Cybersecurity White Paper, January 16, 2020). Licence: a work of the United States Government, public domain; the
document states that its contents do not have the force and effect of law. Nothing was copied here; the identifiers and names
below are the framework's own labels, recorded so the privacy checklist can cite them.

## What it is

A voluntary, outcome-based tool for managing privacy risk that comes from data processing. Three components:

- **Core**: Functions, Categories and Subcategories of privacy outcomes (the table of identifiers below).
- **Profiles**: a selection of Functions/Categories/Subcategories that describe the current state and the target state of
  an organisation's privacy activities, so the gap is explicit.
- **Implementation Tiers**: Partial (Tier 1), Risk Informed (Tier 2), Repeatable (Tier 3), Adaptive (Tier 4): how well
  privacy risk management is integrated, not a maturity target in itself.

The framework separates *privacy risk* (problems for individuals that arise from data processing, even when the system is
secure) from *cybersecurity risk* (loss of confidentiality, integrity, availability). It is designed to pair with the NIST
Cybersecurity Framework: Protect-P overlaps with it, the other four Functions are privacy-specific.

## The Core (Functions and Categories)

| Function | Category id | Category name |
|---|---|---|
| Identify-P (ID-P) | ID.IM-P | Inventory and Mapping |
| | ID.BE-P | Business Environment |
| | ID.RA-P | Risk Assessment |
| | ID.DE-P | Data Processing Ecosystem Risk Management |
| Govern-P (GV-P) | GV.PO-P | Governance Policies, Processes, and Procedures |
| | GV.RM-P | Risk Management Strategy |
| | GV.AT-P | Awareness and Training |
| | GV.MT-P | Monitoring and Review |
| Control-P (CT-P) | CT.PO-P | Data Processing Policies, Processes, and Procedures |
| | CT.DM-P | Data Processing Management |
| | CT.DP-P | Disassociated Processing |
| Communicate-P (CM-P) | CM.PO-P | Communication Policies, Processes, and Procedures |
| | CM.AW-P | Data Processing Awareness |
| Protect-P (PR-P) | PR.PO-P | Data Protection Policies, Processes, and Procedures |
| | PR.AC-P | Identity Management, Authentication, and Access Control |
| | PR.DS-P | Data Security |
| | PR.MA-P | Maintenance |
| | PR.PT-P | Protective Technology |

Subcategories the department leans on most (paraphrased): ID.IM-P (inventory of systems/products that process data, data
actions and their purposes, the individuals and the data elements involved, data flows mapped); ID.RA-P (contextual factors,
analytic inputs/outputs checked for bias, problematic data actions and their likelihood/impact, risk responses); GV.PO-P
(legal, regulatory and contractual requirements understood and managed, roles established); CT.DM-P (data elements can be
accessed for review, transmission, alteration and deletion; data are destroyed according to policy; audit logs of data
processing kept); CT.DP-P (de-identification, data minimisation at collection and in processing, privacy-preserving
configuration defaults); CM.AW-P (individuals told what is processed and why, mechanisms for preferences and requests,
data provenance and lineage maintained); PR.DS-P (data at rest and in transit protected, capacity managed, data leak
prevention, integrity checks, dev/test separated from production).

## How the department uses it

- `checklists/privacy.md` orders its rules by Function: inventory first (ID.IM-P), then minimisation and retention (CT),
  then transparency and requests (CM), then protection (PR). The mechanical checks (`checks.py`) only cover what a scan can
  see: personal data in logs and URLs, plaintext password fields, a missing data inventory when personal-data fields exist.
- The data inventory the department requires (`docs/compliance/data-inventory.md`) is a small ID.IM-P profile: system,
  data elements, purpose, source, retention, access, transfers.
