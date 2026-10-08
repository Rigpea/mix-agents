## Delivery metrics checklist (distilled from DORA (dora.dev, CC BY 4.0, Google LLC) and the Scrum Guide 2020 (CC BY-SA 4.0); fleet rules marked [fleet])

The five DORA software delivery metrics (definitions as on dora.dev/guides/dora-metrics, read 2026-10-07)
- Change lead time: the time for a change to go from committed to version control to deployed in production.
- Deployment frequency: the number of deployments over a period, or the time between deployments.
- Failed deployment recovery time: the time to recover from a deployment that fails and requires immediate intervention (renamed from MTTR in 2023 so that only change-caused failures count).
- Change fail rate: the share of deployments that require immediate intervention (rollback, hotfix).
- Deployment rework rate: the share of deployments that are unplanned and happen as a result of an incident in production (added in 2024).

Rules for using them
- MUST treat the metrics as learning signals for one application or service over time, never as targets, quotas, or a comparison between teams or people [DORA: Goodhart's law, disparate comparisons, competing are the listed pitfalls; catalog D15: "not developer punishment"].
- MUST define, per project, what counts as "deployed" (for the fleet's projects: the owner's deploy, since the fleet never deploys) and record the timestamps the metrics are computed from: commit time, merge time, deploy time, incident open/close [fleet].
- MUST report throughput (lead time, frequency) and stability (recovery time, fail rate, rework rate) together; DORA's finding is that they move together, so a report showing only speed is MATERIAL [DORA].
- MUST NOT quote performance-level thresholds (elite/high/medium/low) without citing the specific State of DevOps report year; the thresholds are not on the vendored pages and change between reports [fleet, verified 2026-10-07].
- SHOULD add flow measures from the task graph: time in `blocked`, time in `in_review` (review wait), number of handoffs per task, work-in-progress per owner; these are the leading indicators the fleet can act on before a deploy exists [DORA value stream mapping; fleet].
- SHOULD show a trend (at least three points) before drawing a conclusion; one number is an anecdote.
- Status reports MUST derive every number from the evidence store (task states, harness runs, decision log) and say so; an unsupported "on track" is MATERIAL [fleet; GitHub Projects status updates carry On track / At risk with a written update].
