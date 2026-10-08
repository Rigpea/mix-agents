## Infrastructure-as-code checklist (distilled from OpenTofu language docs: variables, state, state locking, backends configuration, modules (MPL-2.0, rubrics/vendor/opentofu-docs); Terraform notes (BUSL, NOTES.md); AWS Well-Architected notes; fleet rules marked [fleet])

One tool, one state
- MUST pick one IaC tool per repository (OpenTofu by default; Terraform when a cloud or team constraint requires it), record the choice in an ADR, and never run both against the same state [NOTES.md; architecture department adr.md].
- MUST keep state in a remote backend with access control, versioning and locking (`backend` block; credentials from environment variables, never in the configuration); the dependency lock file (`.terraform.lock.hcl`) is committed [Backends configuration "Credentials and Sensitive Data"; State locking].
- MUST treat state as sensitive: it records sensitive values in clear text even when variables are marked `sensitive`; access to state is access to secrets [Variables "Suppressing Values in CLI Output"; State].

Configuration quality
- MUST give every `variable` a `type`, a `description`, and a `validation` block where a wrong value would be costly; mark secrets `sensitive = true`; set `nullable = false` unless null is meaningful [Variables: Arguments, Custom Validation Rules].
- MUST call modules with a `source` and, for registry modules, a pinned `version`; SHOULD keep modules small, documented (inputs/outputs) and free of provider configuration so they compose [Modules syntax; Module sources].
- MUST constrain provider versions in `required_providers` and tag resources (project, environment, owner) through a shared `locals` block [NOTES.md; AWS cost notes].
- SHOULD use `data` sources over hard-coded ids, outputs only for values other configurations need, and `for_each` over `count` for sets of named resources [OpenTofu language docs].

Plan before apply
- MUST produce a saved plan (`tofu plan -out=plan.tfplan`) in CI for every change and attach its human-readable summary to the PR; `apply` runs only that saved plan, after review and (for production) the fleet's per-operation approval [Backends "applying a saved plan uses the stored backend configuration"; fleet GIT-010].
- MUST NOT apply a plan that destroys or replaces resources holding data without an explicit, separate approval naming the resources; `destroy` is never automated [fleet; release.md migrations gate].
- MUST NOT `force-unlock` a state unless the lock is one's own stale lock and the lock id matches; a concurrent apply corrupts state [State locking "Force Unlock"].
- MUST detect and report drift (plan with no code change shows changes) and resolve it by codifying or reverting, never by manual edits in the console [environments.md "no manual drift"].

Verification the harness runs
- MUST pass `tofu fmt -check` and `tofu validate` (or the Terraform equivalents) on changed `.tf`/`.tofu` files when the tool is installed; a `plan` is produced in CI, not by the fleet's workers (no cloud credentials in worker sandboxes) [fleet].
