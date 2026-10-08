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

## 1. Same shape as the other departments

The DevOps department is a YAML-defined pack (`mix_agents/departments/devops/department.yaml`): roles with the distilled
checklists appended, vendored sources pinned in `VENDORED.yaml`, evidence collected by the shared `checks` collector. The board
plans and evaluates exactly as for backend; disputes are settled by experiment.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the DevOps plan rules; evaluate against the audit evidence |
| technical_ceo + codex_chair | Claude Code / Codex | plan arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, GPT-6.1 Sol, in the task worktree | multi-stage Dockerfiles, GitHub Actions workflows with least-privilege permissions and SHA-pinned actions, environment contracts, Terraform/OpenTofu modules, release and rollback runbooks |
| devops.auditor | `dept.auditor` (DeepSeek v4.1 flash, no reasoning; Qwen3 coder fallback), text only | applies `audit.md` to Dockerfiles, workflows, IaC, runbooks and the linter output; VERDICT PASS/FAIL |
| coding_worker, senior_engineer | as in engineering | small pieces at the planner's discretion |

Plan rules in one paragraph: the objective is a DevOps objective (task class `devops`): reproducible build and deploy with secure
promotion and rollback; minimal multi-stage images with a pinned base and a non-root user; no secrets in images or workflows;
least-privilege workflow permissions; actions pinned to full commit SHAs; no `pull_request_target` checkout of PR code; no event
text in `run:`; hadolint and actionlint clean; a rollback runbook with every deploy change; destructive IaC needs approval. The
fleet never deploys: merge is not deploy. The worker preface tells the builder to read the containers, CI, environments, release
and IaC checklists first, pin everything, grant the minimum, keep config in the environment, write rollback steps beside every
deploy step, and run the checks, hadolint and actionlint before finishing. The planner sees `environments.md` and `release.md`.

## 2. What proves a DevOps task done (evidence the harness collects)

1. **pytest**, run by the harness in the worktree.
2. **Tools** from `department.yaml`, each recorded when skipped:

| Tool | Runs when | Material? |
|---|---|---|
| `devops-checks` (`python -m mix_agents.departments.devops.checks .`) | always | yes (exit 1) |
| `hadolint --no-color Dockerfile` | `Dockerfile` exists; installed at `/opt/homebrew/bin/hadolint` | yes |
| `actionlint -no-color` | `.github/workflows` exists; installed at `/opt/homebrew/bin/actionlint` | yes |

   The checks module rules: `DOCKER-ROOT` (no non-root USER), `DOCKER-UNPINNED` (latest or untagged base), `DOCKER-SECRET`
   (secret-like ENV/ARG value), `CI-WRITE-ALL` (write-all permissions), `CI-UNPINNED` (action pinned by tag, not SHA),
   `CI-PRT-CHECKOUT` (`pull_request_target` with checkout of the PR head), `CI-INJECTION` (event text inside `run:`).
3. **The auditor** reads the changed files, the tool output and `audit.md`. Mechanical material findings are authoritative: an
   auditor PASS with mechanical material findings becomes FAIL. The report is written to
   `state/local/devops_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources (licence, handling) |
|---|---|
| `containers.md` | Docker docs: building best practices, multi-stage builds, cache optimize (Apache-2.0, vendored); hadolint README and rule table (GPL-3.0, docs copied with their licence; the binary runs locally) |
| `ci.md` | GitHub Docs: workflow syntax, concurrency, dependency caching, artifacts, deployment environments (CC BY 4.0, vendored); Actions security pages and actionlint docs (vcs department copies) |
| `environments.md` | Twelve-Factor (MIT, backend copy); GitHub deployment environments, manage environments, OIDC (CC BY 4.0, vendored); AWS Well-Architected (architecture department notes) |
| `release.md` | Twelve-Factor build/release/run and disposability; GitHub deploy-to-environment; the vcs release checklist; the backend migration rules |
| `iac.md` | OpenTofu language docs: variables, state, locking, backends, modules (MPL-2.0, vendored with its LICENSE beside the files); Terraform (BUSL-1.1, notes only in `NOTES.md`); AWS Well-Architected notes |
| `audit.md` | the auditor's instruction with the material/minor split and the verdict format |

## 4. Measurement

One hidden-test benchmark task, `config/bench_tasks/devops_container_ci.yaml` (category `devops`, task class `devops`, scoring
`hidden_tests`, max 16 rounds, 40 direct turns): containerise a small FastAPI service with a multi-stage pinned non-root
Dockerfile, a SHA-pinned least-privilege CI workflow and a deploy runbook with rollback; hidden tests also require the checks,
hadolint and actionlint to be clean. Run it with `uv run python scripts/fleet.py bench --suite depts3 --categories devops --arms fleet`.
Live run pending tonight; results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

2026-10-07 (wave 3, committed): pack, checks module, checklists, vendored sources, benchmark task, tests. Deliberately not
done: `docker build --check`, `tofu fmt`/`validate` and IaC plan gates are checklist rules, not harness tools; Terraform docs are
notes only (BUSL); the fleet produces pipelines and runbooks and never deploys.
