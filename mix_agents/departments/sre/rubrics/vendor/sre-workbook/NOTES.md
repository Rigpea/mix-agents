# Google SRE Workbook — "Incident Response" (plus pointers to "Implementing SLOs" / "Alerting on SLOs") — read, not vendored

- URLs: https://sre.google/workbook/incident-response/ (read 2026-10-07); the SLO chapters are summarised in
  `mix_agents/departments/backend/rubrics/vendor/sre-workbook/NOTES.md` (same licence, same date).
- Licence as stated on the page: "Copyright © 2018 Google, Inc. Published by O'Reilly Media, Inc. Licensed under CC BY-NC-ND 4.0".
  NoDerivatives and NonCommercial forbid copying or adapting the text into this repository; what follows is a summary of the
  ideas in our own words. The chapter itself is the reference.

Summary (our words):
1. An incident is a problem urgent enough to need a coordinated response across people or teams; the criteria for declaring
   one are written down in advance so nobody debates it under pressure. Declare early: a declared incident that turns out small
   costs little, an undeclared one that grows costs a lot.
2. The response follows an Incident Command structure borrowed from emergency services, built on three activities:
   coordinating the responders, communicating with them and with stakeholders, and keeping control of the response.
3. Roles are explicit and separate from seniority: an incident commander owns the response and delegates; an operations lead
   does the hands-on mitigation with the operational tools; a communications lead is the single voice to stakeholders and
   handles questions so the operators are not interrupted. One person may hold several roles in a small incident; as it
   grows, roles are handed to others.
4. Handoffs are deliberate: the commander passes the role to a more experienced or a fresh person with an explicit statement
   of what is known, what is being tried and who owns what; roles scale up and down with the incident.
5. Mitigate first, understand later: a generic mitigation (roll back, drain traffic, disable a feature, add capacity) applied
   before the root cause is known shortens the time customers are affected; the investigation continues afterwards.
6. Communication has a cadence: regular status updates even when nothing changed, so silence is never mistaken for resolution;
   a prepared channel, contact lists and announcement templates exist before any incident.
7. Practice matters: drills, simulated incidents and rotating people through the roles build the reflexes that stress erodes;
   recorded calls and reviewed postmortems improve the next response.
8. Lessons the chapter draws from its case studies: declaring early and having developers available (do not roll out before a
   weekend without them); generic mitigations beat waiting for a perfect diagnosis; a clear structure lets many teams work one
   large outage without stepping on each other; rotating on-call roles and reviewing postmortems keep the capability alive.
9. Postmortems are blameless and written: timeline, impact, root causes and triggers, what went well, what went badly, where we
   got lucky, and action items with owners and due dates; they are reviewed in the open and tracked to completion.

How the department uses it: `checklists/incidents.md` turns the roles, the mitigation-first rule, the communication cadence and
the postmortem fields into MUST rules and a template; `checklists/slo.md` carries the SLO/burn-rate rules from the other two chapters.
