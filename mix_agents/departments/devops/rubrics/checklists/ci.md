## CI checklist (distilled from GitHub Docs "Workflow syntax", "Concurrency", "Dependency caching", "Workflow artifacts", "Deployment environments" (CC BY 4.0, rubrics/vendor/github-docs-actions), the Actions security pages vendored by the vcs department (secure-use, pull_request_target, secrets) and actionlint (MIT); fleet rules marked [fleet])

Structure
- MUST keep one workflow per concern (`ci.yml` for build+test, `deploy.yml` for promotion) with explicit `on:` triggers; `workflow_dispatch` for manual runs; no cron-triggered deploys [Workflow syntax `on`].
- MUST declare `permissions:` at the top of every workflow as read-only (`contents: read`) and raise scopes per job only where needed (`pull-requests: write`, `id-token: write`); `write-all` and an unset `permissions:` on a workflow that deploys are rejected [secure-use; Workflow syntax `permissions`, `jobs.<job_id>.permissions`].
- MUST pin every third-party action to a full-length commit SHA with the version in a comment (`uses: actions/checkout@<sha> # v4.2.2`); tags and branches are mutable and are rejected for third-party actions [secure-use: "Pinning an action to a full-length commit SHA is currently the only way to use an action as an immutable release"; Workflow syntax `steps[*].uses`].
- MUST set `timeout-minutes` on every job and `concurrency` with a group per ref for CI (`cancel-in-progress: true`) and per environment for deploys (`cancel-in-progress: false`, so one deploy finishes) [Workflow syntax `timeout-minutes`, `concurrency`; Concurrency concept].

Trust boundaries
- MUST NOT use `pull_request_target` with a checkout of the PR head; fork PRs run without secrets by design and that stays so [pull_request_target page; secure-use].
- MUST NOT interpolate `${{ github.event.* }}` (titles, bodies, branch names, commit messages) into `run:`; pass untrusted values through an intermediate `env:` variable and quote it [secure-use "script injection"].
- MUST keep secrets in GitHub Secrets or an environment, never in the workflow file or logs; derived values are masked with `::add-mask::`; `GITHUB_TOKEN`-made pushes do not trigger new runs, so do not rely on them to chain workflows [secrets page; secure-use].
- SHOULD authenticate to clouds with OIDC (`id-token: write` + the provider's official action) instead of long-lived keys [oidc-in-cloud-providers].

Speed and reproducibility
- SHOULD cache dependencies with `actions/cache` or the setup actions' built-in caching, keyed on the lockfile hash with `restore-keys` fallbacks; MUST NOT restore caches from untrusted (fork) contexts into trusted jobs [Dependency caching concept, incl. the cache-poisoning note].
- SHOULD use `strategy.matrix` for version/platform variations with `fail-fast: false` when every variant must report, and upload test reports as artefacts with an explicit `retention-days` [Workflow syntax `strategy.matrix`; Workflow artifacts].
- MUST run the project's own gates in CI: tests, lint, the department scanners (hadolint for Dockerfiles, actionlint for workflows, gitleaks) so that "green" means the same thing locally and remotely [fleet GIT-007].

Verification the harness runs
- MUST pass `actionlint` on every changed `.github/workflows/*.yml` (exit 1 = findings; it checks syntax, expression types, runner labels, shellcheck on `run:`, unpinned/invalid action inputs) [actionlint README, docs/checks.md].
- SHOULD mark required status checks in the repository ruleset where the plan allows; where it does not, the Git Manager keeps the local gate (GIT-018) [fleet].
