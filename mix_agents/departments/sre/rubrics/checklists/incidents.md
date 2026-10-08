## Incident response checklist (SRE Workbook "Incident Response" summarised in our own words, see vendor/sre-workbook/NOTES.md (CC BY-NC-ND 4.0, not vendored); Twelve-Factor IX; the fleet's rollback and git rules (GIT-012, GIT-016). Fleet-only rules are marked [fleet].)

Declaring
- MUST write the declaration criteria in advance (a user-visible journey is failing, an SLO is burning at page rate, data is being lost or exposed, a security event) so nobody debates it under pressure; when in doubt, declare: an early declaration that turns out small is cheap.
- Declaration opens the incident record: start time, what is known, impact, the commander's name, the channel. The record is a file in the repository under `docs/incidents/<date>-<slug>.md` [fleet].

Roles (explicit, separate from seniority)
- Incident commander: owns the response, delegates, decides; does not fix things with their own hands once the incident has more than one responder.
- Operations lead: executes mitigation with the operational tools; reports what was tried and what changed.
- Communications lead: the single voice to stakeholders and users; answers questions so the operators are not interrupted; posts updates on a fixed cadence.
- One person may hold all roles in a small incident; roles are handed over explicitly ("you are now IC; here is what we know, what we have tried, who owns what") when the incident grows, when a fresh head is needed, or at shift boundaries.

Mitigate first
- MUST apply a generic mitigation as soon as impact is confirmed, before the root cause is known: roll back the last change (git revert of the shared history, never a force push: GIT-012), drain or shift traffic, disable the feature flag, add capacity, fail over; the investigation continues after users are no longer affected.
- A rollback that involves a database migration follows the migration's rollback assessment (GIT-016); never a destructive down-migration under pressure without the recorded plan.
- Do not roll out before a weekend or a holiday without the developers of the change reachable [from the Workbook's case lessons].

Communication cadence
- MUST post a status update on a fixed cadence during a page-severity incident (every 30 minutes is the department default [fleet]) even when nothing changed; silence is never read as "resolved".
- Templates for the first announcement, the update and the all-clear exist before any incident; contact lists and the channel are prepared, not improvised.

Closing
- The incident is closed when the symptom is gone AND the SLI has recovered for a stated period; the record states end time, duration, customer impact, budget consumed.

Postmortem (blameless, written, tracked)
- MUST be written for every page-severity incident and for any incident that consumed more than 10% of an error budget [fleet], within five working days, with these sections: summary, impact (users, duration, budget), timeline (detection, declaration, mitigation, resolution with timestamps), root causes and triggers, what went well, what went badly, where we got lucky, action items (each with an owner and a due date), lessons.
- Blameless: name systems and decisions, not people; the review is open to everyone affected; action items are tracked to completion (an action item older than its due date reopens the postmortem review).

Practice
- Drills twice a year [fleet]: a simulated incident with the roles rotated, the templates used, and the postmortem written as if real; rotate on-call roles so more than one person can command.

Reviewer quick scan (MATERIAL unless noted): a service without a runbook that names the generic mitigations; an incident record without roles or timeline; a postmortem without action-item owners; a rollback plan that rewrites history or runs a destructive migration without the recorded assessment; no communication cadence stated (minor on first iteration).
