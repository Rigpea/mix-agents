## Handoff checklist (distilled from GitHub Projects docs (CC BY 4.0), the Scrum Guide 2020 (CC BY-SA 4.0), DORA value stream guidance (CC BY 4.0); fleet rules marked [fleet])

A handoff is the moment work moves between owners or departments (planner to builder, builder to reviewer, backend to frontend, fleet to owner). Each handoff is a wait in the value stream, so it is recorded and kept short [DORA value stream mapping].

Every handoff record MUST contain
- `from` and `to` (role or person), the task id, the date/time [fleet].
- `what is being handed over`: the exact artefacts (paths, commit, PR, document) and their state [fleet].
- `what was verified`: tests run and their result, checks run, review verdicts so far; "not verified" is allowed and must be stated [fleet].
- `what the receiver must do`: the next concrete action and its acceptance criterion.
- `known gaps and risks`: anything unfinished, assumed, or skipped, listed explicitly; a handoff that hides a gap is MATERIAL.
- `open questions` with owners.

Rules
- The receiver MUST be able to continue from the record alone, without reading the sender's chat history [fleet].
- A handoff MUST NOT change the task's acceptance criteria; a change in scope goes back to the plan and the owner [Scrum Guide: no changes that endanger the Sprint Goal; Shape Up notes: scope hammering, not scope creep].
- A handoff to the owner (release, decision, approval) MUST state the decision needed in one sentence and the options with their consequences [fleet].
- Handoffs between departments MUST name the evidence kind the receiving department will produce (checks or artefact) so the harness can verify the next step [fleet].
- Handoff records live at `docs/delivery/handoffs/<task-id>-<n>.md` or as a comment on the task's issue when the project uses GitHub Issues [fleet; GitHub Issues: comments, @mentions and linked pull requests].
- SHOULD record wait time (sent, acknowledged, started) so that the status report can show where work sits idle [DORA].
