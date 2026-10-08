## Delivery audit checklist (for the delivery auditor; distilled from the plan, tracking, handoff, release-readiness and metrics checklists; fleet rules marked [fleet])

Check the delivery artefacts under docs/delivery/ (plans, handoff records, release-readiness reports, status reports) against these rules. Report each finding as file:line with the rule id, MATERIAL or MINOR, terse.

MATERIAL
- DEL-GOAL: plan has no single stated goal, or the goal is a feature list.
- DEL-APPETITE: plan has no appetite (time/effort bound) or no statement of what is cut first.
- DEL-OWNER: a task row without an owner, or owner `TBD` / `someone`.
- DEL-EVIDENCE-KIND: a task row without an evidence kind, or a department whose harness evidence cannot verify it.
- DEL-CYCLE: the dependency graph has a cycle, or a listed dependency names a task that does not exist.
- DEL-DONE-UNVERIFIED: a task marked done with no link to tests, review verdict or artefact (any "done" claim without evidence).
- DEL-BLOCKED-HIDDEN: a blocked task without a named blocker and owner, or a blocker absent from the status report.
- DEL-DOR-DOD: plan lacks a Definition of Ready or a Definition of Done, or Done does not require verification.
- DEL-RELEASE-NO-ROLLBACK: release-readiness report without rollback steps.
- DEL-RELEASE-OPEN-MATERIAL: go recommended while a MATERIAL finding from any department is open, or a task without evidence listed as included.
- DEL-METRIC-TARGET: DORA metrics used as a target, quota or comparison between people/teams, or thresholds quoted without a report year.
- DEL-STATUS-UNSUPPORTED: a status report with "on track" / percentages / dates that are not derived from task states and evidence.
- DEL-PLACEHOLDER: TODO / TBD / lorem ipsum in any delivery artefact.

MINOR
- DEL-WIP: an owner with more than two tasks in progress in one report.
- DEL-SIZE: a task without a size, or a task larger than L without sub-tasks.
- DEL-HANDOFF-GAPS: a handoff record without a "known gaps" section (even if empty) or without the receiver's next action.
- DEL-MILESTONE-DATE: a milestone without a date or iteration.
- DEL-ISSUE-LINK: tasks not linked to issues/PRs when the project uses GitHub.
- DEL-TREND: a metric conclusion drawn from a single data point.

Verdict: FAIL if any MATERIAL finding; else PASS. End with `VERDICT: PASS` or `VERDICT: FAIL` and `material: N, minor: M`.
