## Release-readiness checklist (distilled from DORA (CC BY 4.0), the Scrum Guide 2020 (CC BY-SA 4.0), GitHub Projects docs (CC BY 4.0), the fleet's git and devops departments; fleet rules marked [fleet])

A release-readiness report answers one question with evidence: can this Increment be released now, and what happens if it fails. It lives at `docs/delivery/release-<version-or-slug>.md` [fleet]. The fleet never releases or deploys; the report is the owner's input to that decision [fleet].

Required sections
- `## Scope` MUST list the tasks in the release by id with their final state and evidence link; any task not `done` MUST be listed under `### Excluded` with the reason. An Increment only contains work that meets the Definition of Done [Scrum Guide].
- `## Evidence` MUST show: test runs (executed/passed/failed) from the harness, review and audit verdicts with who gave them, mechanical checks (security scan, lint, contract checks) with their result, and the commit or tag that was verified. Claims without a run id or path are MATERIAL [fleet].
- `## Changes since last release` MUST reference the changelog or release notes generated from Conventional Commits (see the git department) and the version bump [fleet].
- `## Risks` MUST list unmitigated risks, known defects shipped on purpose (with owner approval) and data migrations involved.
- `## Rollback` MUST give the concrete rollback steps and the time they take, referencing the devops runbook; a release without a rollback plan is MATERIAL [fleet; DORA: failed deployment recovery time is a measured outcome].
- `## Go / No-go` MUST be a single line recommendation with the reason, followed by `Decision: owner` (the fleet recommends, the owner decides) [fleet].
- `## Metrics` SHOULD record the DORA figures this release contributes to: lead time for its changes, whether it was a rework deployment, and (after the fact) whether it needed immediate intervention [DORA].

Rules
- MUST NOT recommend go while any MATERIAL finding from any department is open.
- MUST NOT mark a task done in the report if its evidence is missing; move it to `### Excluded` instead.
- MUST keep the release small enough to roll back in one step; a release that needs several coordinated rollbacks is split [DORA: small batches].
- SHOULD be generated from the task graph and the evidence store, not written by hand, so that it cannot drift from the facts.
