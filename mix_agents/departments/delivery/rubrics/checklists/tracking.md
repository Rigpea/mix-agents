## Work tracking checklist (distilled from GitHub Projects docs (CC BY 4.0), the Scrum Guide 2020 (CC BY-SA 4.0), DORA (CC BY 4.0); fleet rules marked [fleet])

States and evidence
- Every task MUST be in exactly one state from: `ready | in_progress | blocked | in_review | done | dropped` [fleet]. Custom states are allowed only as refinements documented in the plan.
- A state change to `in_review` MUST cite the change (commit, PR, worktree path) and the harness run that produced evidence [fleet].
- A state change to `done` MUST cite the evidence: tests executed/passed/failed, review verdict and who gave it, audit verdict, the merge or artefact location. "Done" without a link to evidence is MATERIAL [fleet]. Closed issues and merged pull requests are what GitHub's default automation moves to Done; the fleet requires the verdict as well [GitHub Projects built-in automations].
- `blocked` MUST name the blocker (task id, person, decision, external dependency) and the date it was raised; a blocker without an owner is MATERIAL. Blockers MUST be visible in the status report, never hidden inside a comment [fleet].
- `dropped` MUST say why and who decided; dropping scope is the owner's decision [fleet].

Flow and limits
- MUST set a work-in-progress limit per owner (default 2 tasks `in_progress`) and per board column; exceeding it is MINOR once, MATERIAL when it persists across two reports [GitHub Projects: column limits keep focus; DORA: work visibility and small batches].
- MUST NOT start a task whose dependencies are not `done` unless the plan marks the dependency as "soft" with a reason.
- MUST keep the task graph current: a newly discovered dependency is added as an edge the moment it is found, with the cycle check re-run [fleet].
- SHOULD prefer finishing over starting: when a task is `in_review`, reviewing it comes before picking up new work.

Hygiene
- Every task MUST carry: owner, department, size, evidence kind, state, and links to its change and its review [fleet; GitHub Projects fields: assignee, single select, iteration, date, parent issue].
- Tasks MUST be archived or closed, not deleted; the audit trail stays [fleet; GitHub Projects: archiving items].
- Sub-task progress SHOULD be shown on the parent (n of m done) rather than as a separate status [GitHub Projects: sub-issue progress field].
- Iterations, when used, SHOULD be fixed length and short (a Sprint is one month or less; the fleet default is one week) so the goal stays valid and feedback arrives early [Scrum Guide].
