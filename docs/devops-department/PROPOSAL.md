# DevOps & Infrastructure department: organisation proposal (2026-10-07, overnight build)

## 0. What we learned from the resources

Five resources from the owner's catalog (D06) plus the two linters the department runs. Every licence below was read from the
repository's LICENSE file on 2026-10-07; every vendored copy is pinned to the commit read that day in
`mix_agents/departments/devops/VENDORED.yaml` and sits under `rubrics/vendor/<name>/` with its LICENSE and a SOURCE.txt. Sources
already vendored by other departments are referenced through the manifest's `pointers:` block rather than duplicated. One source
could not be copied (Business Source License) and has a `NOTES.md` with the URL, the licence statement and a summary in our own
words. Our own distillations live in `rubrics/checklists/` and cite their sources.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| Docker docs: "Building best practices", "Multi-stage builds", "Cache: optimize" (docker/docs `content/manuals/build/`, commit 7ba25eeb) | Docker's own guidance: multi-stage builds, minimal and pinned base images (tags are mutable; digests are not), `.dockerignore`, ephemeral containers, layer ordering for the cache, per-instruction rules (`USER` non-root with explicit UID/GID, `COPY` over `ADD`, JSON-form `CMD`/`ENTRYPOINT`, apt/pip pinning and cache cleanup) | Apache-2.0 | Vendored. `containers.md`: the image-shape, secrets and cache rules |
| GitHub Docs: workflow syntax reference, concepts (workflows, concurrency, dependency caching, variables, artifacts, deployment environments), how-tos (manage environments, deploy to an environment, OIDC in cloud providers) (github/docs, commit 7b807926) | The normative reference for `permissions`, `concurrency`, `strategy.matrix`, `timeout-minutes`, `environment`, `uses` pinning ("the commit SHA of a released action version is the safest"), environment protection rules (required reviewers, deployment branches, plan availability), cache poisoning from fork PRs, OIDC token exchange | CC BY 4.0 (content) | Vendored. `ci.md` and `environments.md`; the Actions security pages (secure-use, `pull_request_target`, secrets) are the vcs department's copy (pointer) |
| The Twelve-Factor App | Config in the environment, backing services as attached resources, build/release/run, stateless processes, dev/prod parity, logs as streams, admin processes | MIT | Pointer to the backend department's vendored copy. `environments.md` and `release.md` |
| OpenTofu language docs: index, resources, variables, state, state locking, modules, settings, backends (opentofu/opentofu `website/docs/language/`, commit 74c9df80) | The HCL language reference: typed variables with `validation`/`sensitive`/`nullable`, remote backends with credentials from the environment, automatic state locking and the `force-unlock` warning, module `source`/`version`, saved plans using the stored backend configuration | MPL-2.0 (file-level copyleft; the files stay MPL beside their LICENSE) | Vendored. `iac.md` |
| Terraform language docs (developer.hashicorp.com; hashicorp/terraform and hashicorp/web-unified-docs) | Same HCL language from HashiCorp; the docs moved to web-unified-docs in 2025 | **Business Source License 1.1: not vendorable** | `NOTES.md` only: the shared workflow (init/plan/apply), the differences (BUSL vs MPL, `tofu` CLI, OpenTofu state encryption) and the rule "one tool per repository, decided in an ADR, OpenTofu by default" |
| AWS Well-Architected Framework; Google Cloud Architecture Framework | Pillar-based operational/security/reliability/cost questions | AWS documentation terms; Google CC BY 4.0 content (not in a repository) | Pointers to the architecture department's notes. Tagging and cost-attribution rules in `iac.md` and `release.md` |
| hadolint (hadolint/hadolint README + docs/INTEGRATION.md, commit b3db4dd2) | The Dockerfile linter: DLxxxx/SCxxxx rules with severities, `.hadolint.yaml` (ignored rules, trusted registries, label schema), `--failure-threshold`, pre-commit/CI integration | GPL-3.0 (documentation copied with its licence; the binary runs as a separate process, nothing is linked into the fleet) | Vendored. The rule ids cited in `containers.md` and `audit.md`; the harness runs hadolint 2.15.1 (installed 2026-10-07) |
| actionlint | The GitHub Actions workflow linter (syntax, typed expressions, runner labels, shellcheck/pyflakes on `run:`, action inputs) | MIT | Pointer to the vcs department's copy. The harness runs actionlint 1.7.12 (installed 2026-10-07) |

Where sources disagree: Docker's best-practices page recommends version tags and mentions digests for reproducibility; hadolint
DL3006/DL3007 only require an explicit tag. The department's rule is the stricter reading (tag always, digest when the build must be
reproducible). GitHub's workflow-syntax page says a SHA is "safest"; the Actions security page says it is "the only way" to get an
immutable release. The department takes the security page: third-party actions are pinned to full SHAs, no exceptions.

What our fleet has today for devops: Docker 28.4.0, hadolint 2.15.1 and actionlint 1.7.12 are installed on the owner's Mac (the
latter two since this build); the fleet's own repository has no `.github/workflows`, no Dockerfile and no compose file, so none of
the projects it builds inherit a pipeline from it; the vcs department vendored GitHub's Actions security pages and encoded the
read-only `GITHUB_TOKEN`, `pull_request_target` and SHA-pinning rules in its own `security.md`; the backend department's twelve-factor
copy and expand/contract migration rule exist; the Git Manager enforces per-operation human approval for merges and will do so for
remote writes in phase 2. What is missing, and what this department adds: build and deploy gates the harness can run (hadolint on
Dockerfiles, actionlint on workflows, `fmt`/`validate` on IaC), an environment contract per project, a rollback runbook with required
fields, a release promotion rule (build once, promote the digest, smoke test, roll back), the migration and infrastructure-spend
approval gates, and an audit checklist with a material/minor split for the department's auditor.
