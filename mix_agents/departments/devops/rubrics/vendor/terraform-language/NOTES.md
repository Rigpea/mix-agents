# Terraform language documentation — read, not vendored

- URLs: https://developer.hashicorp.com/terraform/language ; source repositories https://github.com/hashicorp/terraform (LICENSE: Business Source
  License 1.1 text, parameters by HashiCorp; GitHub reports NOASSERTION) and https://github.com/hashicorp/web-unified-docs (the docs moved there
  from `terraform/website`, per `website/README.md` at commit cc82a31b; its LICENSE is also the BUSL 1.1 text). Read 2026-10-07.
- Licence decision: BUSL is source-available, not an open licence; neither the code nor the documentation is vendored. The department
  vendors OpenTofu's language documentation instead (MPL-2.0, `rubrics/vendor/opentofu-docs`), which documents the same HCL language.

Summary in our own words (what matters for infrastructure-as-code review):
1. Both tools read the same configuration language (HCL): `resource`, `data`, `variable`, `output`, `module`, `locals`, `provider`,
   `terraform`/`tofu` settings blocks, `backend` for state storage; file extensions `.tf` and `.tf.json` (OpenTofu also `.tofu`).
2. The workflow is `init` (providers, modules, backend) -> `plan` (a saved plan file is the reviewable artefact) -> `apply` (the plan
   file, not a fresh plan) -> `destroy` (never automated by the fleet; GIT-style approval per operation).
3. State is the source of truth for what exists; it can contain sensitive values in clear text, so the backend must be remote, access
   controlled, versioned and locking. `force-unlock` only for one's own stale lock.
4. Input variables carry type constraints, defaults, `validation` blocks, `sensitive` and `nullable`; outputs can be `sensitive` too.
5. Modules are called with a mandatory `source` and, for registry modules, a `version`; pin versions; keep modules small and composable.
6. Provider versions are constrained in `required_providers` with a version constraint and locked in the dependency lock file
   (`.terraform.lock.hcl`), which is committed.
7. Differences to keep in mind: Terraform (HashiCorp) is BUSL-licensed from 1.6; OpenTofu is the MPL-2.0 fork with its own `tofu` CLI and
   registry, and documents client-side state encryption (`website/docs/language/state/encryption.mdx`) that Terraform lacks; provider and
   module ecosystems overlap but are not guaranteed identical. The department picks ONE tool per repository (decision recorded in the
   project's ADR), defaults to OpenTofu for new infrastructure unless a cloud or team constraint requires Terraform, and never mixes the
   two on one state.
