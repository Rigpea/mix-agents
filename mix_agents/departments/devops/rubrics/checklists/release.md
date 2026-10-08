## Release and deployment checklist (distilled from Twelve-Factor build/release/run and disposability (MIT), GitHub "Deployment environments" and "Deploy to environment" (CC BY 4.0), the vcs department's release checklist (Release Please / SemVer / Keep a Changelog) and the backend department's migration rules; fleet rules marked [fleet])

Promotion pipeline
- MUST promote one immutable artefact (image digest, release tag) through staging to production; the release identity (version from the vcs department's release proposal, commit SHA, build id) is recorded on the deployment [Twelve-Factor build/release/run; vcs release.md].
- MUST gate production on: green CI, the Git Manager's merge, the staging smoke test, the database migration review (below) and a human approval on the environment or through the fleet's per-operation approval [fleet GIT-007/010; Deployment environments].
- MUST run a smoke test after every deploy (health and readiness endpoints, one business transaction, error-rate check for a bounded window) and MUST roll back automatically or stop the rollout when it fails [D06 scenario; observability department health/readiness].

Rollback runbook (required fields in `docs/devops/runbooks/rollback.md`)
- MUST state: the previous known-good artefact and how to select it; the command or action that redeploys it; the expected time to recover; the data considerations (migrations applied since, whether reversible, what is lost); who may run it; how to verify success; where to record the incident [fleet; observability incident template].
- MUST say explicitly that merging is not deploying and that a rollback of code does not roll back data [vcs GIT-016].

Migrations gate (owned by the database department, enforced here)
- MUST NOT deploy a release containing a schema change without the migration plan's forward and rollback assessment; irreversible migrations (drops, type narrowing, data rewrites) need an explicit approval and a tested backup/restore path before the deploy window [backend data/expand-contract-migration; fleet GIT-016].
- MUST order expand -> deploy -> migrate data -> contract so the previous release keeps running against the new schema during rollout [backend fastapi.md migrations].

Infrastructure spend
- MUST obtain the owner's approval before any change that creates paid resources or raises a quota (new instances, databases, managed services, larger tiers); the IaC plan output is the evidence of what will be created and is attached to the approval [fleet; iac.md].
- SHOULD tag every cloud resource with project, environment and owner so cost can be attributed [AWS Well-Architected cost-optimisation notes].

Evidence the harness records
- MUST keep the deploy log: artefact id, environment, who approved, start/end, smoke-test result, rollback executed or not [fleet GIT-014 spirit; observability department].
