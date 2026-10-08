# Git department: source notes, Tier 3 (automated safety and maintenance) and Tier 4 (agent workflows)

Read 2026-10-07 from the canonical sources below (WebFetch of official docs; licences from each repository's LICENSE via
the GitHub API; HEAD commits recorded the same day). Facts only; design judgments are confined to the last section.
Nothing here is vendored yet; "vendorable" states what the licence allows.

| Source | HEAD commit read (2026-10-07) | Licence (as stated) | Vendorable |
|---|---|---|---|
| pre-commit/pre-commit | c4292384c945 | MIT License ("Permission is hereby granted, free of charge...") | yes |
| pre-commit/pre-commit-hooks | ccfd9947817b | MIT | yes |
| gitleaks/gitleaks | b58d3f102cf3 | MIT License, "Copyright (c) 2019 Zachary Rice" | yes |
| rhysd/actionlint | 011a6d15e749 | MIT License | yes |
| GitHub Docs (Actions secure use, CODEOWNERS) | n/a (docs.github.com) | GitHub Docs content: CC BY 4.0 (github/docs repository licence; not re-verified on the page itself) | cite and restate; do not copy pages |
| renovatebot/renovate | 0dfb75020092 | GNU Affero General Public License v3.0 (AGPL-3.0) | docs may be read and cited; **code must not be vendored** (AGPL network-copyleft obligations) |
| git-town/git-town | 2fabf99bfd18 | "The MIT License (MIT)", "Copyright (c) 2014-2024 the Git Town creators" | yes |
| gitbutlerapp/gitbutler | 606200b17e2a | "Functional Source License, Version 1.1, MIT Future License" (FSL-1.1-MIT), GitButler Inc; GitHub API reports NOASSERTION/Other | **no** (source-available, Competing-Use restriction; converts to MIT two years after each release) |
| gitbutlerapp/gitbutler-docs | fde5f9265e7f | not checked (docs repo); treat as copyright, quote minimally | cite |

## 1. pre-commit

Canonical: https://pre-commit.com/ ; https://github.com/pre-commit/pre-commit ; hooks: https://github.com/pre-commit/pre-commit-hooks

- `.pre-commit-config.yaml`: top level `repos` (list), optional `default_install_hook_types`, `default_language_version`, `default_stages`, `files`, `exclude`, `fail_fast` (default false), `minimum_pre_commit_version`.
- Each repo entry: `repo` (clone URL, or the sentinels `local` / `meta`), `rev`, `hooks`. Each hook: `id` (required), `alias`, `name`, `language_version`, `files`, `exclude`, `types` / `types_or` / `exclude_types`, `args`, `stages`, `additional_dependencies`, `always_run`, `verbose`, `log_file`.
- `rev` pins to an immutable tag or SHA; the docs state mutable refs (branch names, HEAD) are unsupported and only snapshot the state at install time.
- Commands: `pre-commit install [--hook-type TYPE]` (installs git hook scripts), `pre-commit run [hook-id] [--all-files] [--from-ref REF --to-ref REF]`, `pre-commit autoupdate`, `pre-commit install-hooks`.
- Stage names (exact): `commit-msg`, `post-checkout`, `post-commit`, `post-merge`, `post-rewrite`, `pre-commit`, `pre-merge-commit`, `pre-push`, `pre-rebase`, `prepare-commit-msg`, `manual` (never triggered automatically).
- A `commit-msg` hook receives one argument: the path of the file holding the commit message; a non-zero exit aborts the commit (this is where a Conventional Commits validator runs).
- `default_install_hook_types` selects which hook types `pre-commit install` installs when `--hook-type` is not given.
- pre-commit-hooks (rev example `v6.0.0`): `check-added-large-files` (default max 500 kB, `--maxkb`), `detect-private-key`, `end-of-file-fixer`, `check-merge-conflict`, `no-commit-to-branch` (defaults main and master; `--branch` and `--pattern` repeatable), `detect-aws-credentials`, `check-yaml`, `trailing-whitespace`.

## 2. Gitleaks

Canonical: https://github.com/gitleaks/gitleaks (README, `.pre-commit-hooks.yaml`, `config/gitleaks.toml`)

- Commands: `gitleaks git` (scans a repository via `git log -p`), `gitleaks dir` (aliases `files`, `directory`), `gitleaks stdin`. `detect` and `protect` were deprecated in v8.19.0; they still run but are hidden from help.
- Flags: `--no-banner`, `--redact [0-100]` (default 100), `--report-format json|csv|junit|sarif|template`, `--report-path`, `--baseline-path` (ignore findings already in a baseline report), `--log-opts` (passed to `git log -p`, e.g. `--log-opts="--all commitA..commitB"`), `--config/-c`, `--exit-code` (default 1 on leaks), `--verbose`, `--enable-rule`.
- Exit codes: 0 no leaks; 1 leaks found (or errors); 126 unknown flag / config error.
- The shipped pre-commit hook (`.pre-commit-hooks.yaml`): id `gitleaks`, entry `gitleaks git --pre-commit --redact --staged --verbose`, language golang, `pass_filenames: false`; `gitleaks-docker` (image `zricethezav/gitleaks`) and `gitleaks-system` run the same entry. So the staged-changes gate is `gitleaks git --pre-commit --staged`.
- `.gitleaksignore`: one fingerprint per line; fingerprint = `commit:file:rule-id:line` (example in the README: `cd5226711335c68be1e720b318b7bc3135a30eb2:cmd/generate/config/rules/sidekiq.go:sidekiq-secret:23`). Added in v8.10.0.
- `.gitleaks.toml`: `[[rules]]` with regexes; `[[rules.allowlists]]` per rule and `[[allowlists]]` global (with `targetRules`), each allowing `paths`, `regexes`, `stopwords`; `[extend]` with `useDefault = true` or `path = ...` to inherit the default rules.
- The default rule set is `config/gitleaks.toml` in the repository and is embedded in the binary.
- Homebrew formula `gitleaks`, stable 8.30.1 (bottled) on this machine's Homebrew.

## 3. actionlint

Canonical: https://github.com/rhysd/actionlint (README, `docs/usage.md`)

- Checks: workflow syntax; typed `${{ }}` expressions (property access and type mismatches); runner labels against GitHub-hosted runners; `run:` scripts through shellcheck and pyflakes; inputs at `with:` and `steps.<id>.outputs` of popular actions; reusable workflow inputs/outputs/secrets; glob filter syntax; cron syntax; script injection from untrusted inputs and hard-coded credentials; `needs:` dependencies.
- Run: `actionlint` from the repository root checks every workflow; `actionlint path/to/a.yaml`; `cat a.yaml | actionlint -`.
- Flags: `-format '{{json .}}'` (Go template, JSON output), `-ignore 'regex'` (RE2, repeatable), `-shellcheck=` / `-pyflakes=` (empty disables the external linter), `-color`, `-oneline`, `-config-file`, `-init-config`.
- Exit status: 0 no problems; 1 problems found; 2 bad arguments; 3 fatal error.
- Install: Homebrew formula `actionlint` (stable 1.7.12 bottled here), `go install github.com/rhysd/actionlint/cmd/actionlint@latest`, Docker `rhysd/actionlint:latest`, download script `https://raw.githubusercontent.com/rhysd/actionlint/main/scripts/download-actionlint.bash`.
- pre-commit: repo `https://github.com/rhysd/actionlint`, hook ids `actionlint`, `actionlint-docker`, `actionlint-system`; a problem matcher `.github/actionlint-matcher.json` is provided for Actions annotations.

## 4. GitHub Actions, secure use

Canonical: https://docs.github.com/en/actions/reference/security/secure-use

- `permissions:` scopes the `GITHUB_TOKEN`; the guide recommends setting the default to read-only on repository contents and raising permissions per job ("set the default permission for the GITHUB_TOKEN to read access only for repository contents. The permissions can then be increased, as required, for individual jobs").
- `pull_request_target` runs with write access and secrets in the base repository's context; the guide: "Workflows that use these triggers must not explicitly check out untrusted code, including from pull request forks". `pull_request` from a fork gets no secrets and a read-only token.
- Script injection: interpolating `${{ github.event.* }}` (titles, bodies, branch names) directly into `run:` is exploitable; the mitigation is to "set the value of the expression to an intermediate environment variable" and use it as a shell variable.
- Third-party actions: "Pinning an action to a full-length commit SHA is currently the only way to use an action as an immutable release."
- Environments with required reviewers: "A workflow job cannot access environment secrets until approval is granted by a reviewer."
- Cloud credentials: use OpenID Connect to obtain "short-lived, well-scoped access tokens" rather than long-lived secrets.
- Logs: mask additional values with `::add-mask::VALUE`; secrets are masked automatically but derived values are not.
- Events caused by `GITHUB_TOKEN` (e.g. a push it makes) do not trigger new workflow runs (documented in the Actions token docs; prevents recursion).

## 5. Renovate

Canonical: https://github.com/renovatebot/renovate ; docs https://docs.renovatebot.com/

- Licence AGPL-3.0: reading the docs and running the hosted app or the published package are unaffected; copying code into this repository would place the copied parts under AGPL. Docs are cited, code is not vendored.
- Config discovery order (stops at the first found): `renovate.json` / `.jsonc` / `.json5`; `.github/renovate.json*`; `.gitlab/renovate.json*`; `.renovaterc`, `.renovaterc.json*`; `package.json` `"renovate"` key (deprecated).
- `extends: ["config:recommended"]` (also `config:best-practices`); `packageRules` with matchers and `groupName`; `schedule` (cron-like phrases, default "at any time"); `automerge` boolean, `automergeType` `branch | pr | pr-comment`, `platformAutomerge` lets the platform merge; `lockFileMaintenance` with its own schedule; `dependencyDashboard` opens a tracking issue; `rangeStrategy`; `minimumReleaseAge`.
- Running: the Mend Renovate hosted GitHub App; self-hosted via the npm `renovate` CLI (incl. `npx`), Docker `renovate/renovate` or `ghcr.io/renovatebot/renovate` (default image Node-only, `-full` image with package managers), or the `renovatebot/github-action` Action.
- Platforms: GitHub.com and GHES, GitLab, Bitbucket Cloud/Server, Azure DevOps, Gitea, Forgejo, SCM-Manager.
- Onboarding PR behaviour was not on the pages read (noted as unverified here).

## 6. CODEOWNERS

Canonical: https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners

- Location: `.github/CODEOWNERS`, `CODEOWNERS` (root) or `docs/CODEOWNERS`; "GitHub will search for them in that order and use the first one it finds."
- Syntax: gitignore-style patterns, except that "the last matching pattern takes the most precedence"; owners are `@username`, `@org/team-name` or an email; several owners per line; paths are case-sensitive.
- Not supported: escaping a leading `#` with a backslash, negation with `!`, character ranges `[ ]`. Invalid lines are skipped and highlighted in the UI.
- Owners must have explicit write access; teams must be visible with write permission even if members have it individually.
- Size limit 3 MB; a larger file is not loaded and ownership is not shown.
- With branch protection / rulesets "Require review from Code Owners", approval from any one listed owner satisfies the rule, not all.
- Plan availability (from GitHub's plan matrix, not re-verified on this page): CODEOWNERS works on public repositories on every plan and on private repositories on Pro, Team and Enterprise.

## 7. Git Town (Tier 4)

Canonical: https://github.com/git-town/git-town ; https://www.git-town.com/

- MIT. Automates branch workflows on top of Git: `hack` (new up-to-date feature branch off main), `sync`, `propose` (open a PR/MR), `ship` (merge a finished branch and remove it), `append` / `prepend` / `set-parent` / `swap` / `detach` / `combine` / `diff-parent` (stacked changes), `park` / `observe` / `contribute` / `prototype`, `delete`, `rename`, `compress` (squash a branch).
- Configuration file `git-town.toml`, `.git-town.toml` or `.git-branches.toml` with sections `[branches]` (`main`, `perennials`, regexes, `default-type`), `[create]`, `[hosting]` (`forge-type`, `dev-remote`, `origin-hostname`), `[propose]`, `[ship]` (`strategy`, `delete-tracking-branch`), `[sync]` (`feature-strategy`, `perennial-strategy`, `push-hook`, `tags`, `upstream`). Per-repo overrides live in `git config git-town.*`.
- GitHub integration: token in `git config git-town.github-token` or `GIT_TOWN_GITHUB_TOKEN` (never in the config file), `repo` scope; used to create and update pull requests as branches are created, shipped or deleted; alternatively the `gh` connector.

## 8. GitButler (Tier 4)

Canonical: https://github.com/gitbutlerapp/gitbutler ; docs: https://github.com/gitbutlerapp/gitbutler-docs/blob/main/content/docs/ai-agents/parallel-agents.mdx

- FSL-1.1-MIT: "Functional Source License, Version 1.1, MIT Future License"; licensor GitButler Inc; permitted uses exclude a "Competing Use"; each release converts to MIT "on the second anniversary of the date we make the Software available".
- A desktop client (Tauri, Svelte/TypeScript UI, Rust backend) and a `but` CLI sharing the same Rust engine; "Parallel Branches": work on several branches simultaneously in one working directory instead of switching.
- The parallel-agents doc: "multiple active branches in one worktree, with each agent's commits organized onto the branch for its session"; "The agent uses GitButler to commit the changes for its task to its GitButler branch. The branch routing is the agent's job."
- Its own comparison: git worktrees give one directory per agent and one checked-out branch per worktree; GitButler gives one shared working directory with multiple active branches. It recommends worktrees when "agents need incompatible checkout states, separate runtime state, or competing attempts", and GitButler for "unrelated features or fixes that can share one workspace".
- Stated limit, verbatim: "Parallel GitButler branches are not runtime isolation." One filesystem, one dependency install, shared generated files and app state; "accidental dependencies" can stay hidden; concurrent work can break builds or interfere with tests.

## Local availability (this Mac, 2026-10-07)

| Tool | Present | Version / note |
|---|---|---|
| git | yes, /opt/homebrew/bin/git | 2.51.0 |
| gh | yes, /opt/homebrew/bin/gh | 2.96.0 (2026-07-02); logged in as the owner's account; token scopes `gist`, `read:org`, `repo` |
| brew | yes | Homebrew 7.0.8 |
| gitleaks | **missing** | `brew info`: stable 8.30.1 (bottled) |
| pre-commit | **missing** | `brew info`: stable 4.6.2 (bottled) |
| actionlint | **missing** | `brew info`: stable 1.7.12 (bottled) |
| git global config | `user.name` and `user.email` set | no `init.defaultBranch`, `pull.*` or `rebase.*` set (new repos default to `master` unless the fleet passes `-b main`) |

Nothing was installed. Installing the three missing tools is one `brew install gitleaks pre-commit actionlint`.

## Facts that decide our design

1. Staged-changes secret gate: `gitleaks git --pre-commit --staged --redact --no-banner` (the project's own hook entry); exit 0 clean, 1 leak, 126 config/flag error. A report for the record: add `--report-format json --report-path <file>`.
2. Whole-branch gate before a PR: `gitleaks git --log-opts="<base>..<head>" --redact --report-format json --report-path <file>`; known false positives go in `.gitleaksignore` by fingerprint `commit:file:rule:line` or in `.gitleaks.toml` allowlists, never by disabling the scan.
3. pre-commit stages we would install: `pre-commit` (gitleaks, check-added-large-files, detect-private-key, check-merge-conflict, no-commit-to-branch for main), `commit-msg` (Conventional Commits validator: one file argument, non-zero exit aborts), `pre-push` (full-branch gitleaks and tests). `rev` must be a tag or SHA.
4. actionlint's role: lint `.github/workflows/*.yml` in the pre-PR gate; exit 1 = findings; it also flags script injection from untrusted `${{ github.event.* }}` and unpinned actions.
5. Actions permissions: default `GITHUB_TOKEN` read-only, raise per job; never `pull_request_target` with a checkout of the PR head; pin actions to full SHAs; secrets are not available to fork PRs.
6. GitButler's shared workspace is not isolation, in its own words: "Parallel GitButler branches are not runtime isolation"; it recommends worktrees for "separate runtime state, or competing attempts", which is exactly the fleet's case (parallel workers, test runs per attempt). Native worktrees stay the default.
7. Git Town is MIT and could script branch hygiene later, but every operation it automates (hack, sync, propose, ship) maps to two or three plain git / gh commands the adapter must control anyway; not needed for v1.
8. Renovate's AGPL means: use the hosted app or the published package, cite the docs, vendor nothing from its repository.
9. CODEOWNERS: `.github/CODEOWNERS` first in the search order; last match wins; owners need write access; "require review from code owners" is satisfied by any one owner; needs Pro/Team/Enterprise on private repositories, so the policy must fall back to a local reviewer rule when the plan lacks it.
10. None of gitleaks / pre-commit / actionlint is installed here yet; the adapter must detect their absence and fail closed (block the commit, say what is missing) rather than skip the gate.
11. The GitHub token in use has `repo` scope (full repository write); a department service account or a fine-grained token with contents:write / pull_requests:write only would match GIT-013 better.
12. New repositories created locally default to branch `master` (no `init.defaultBranch`); the adapter should create repositories and worktrees with an explicit default branch name.

Unverifiable or not found on the pages read: the Renovate onboarding-PR behaviour; GitHub Docs' own licence (assumed CC BY 4.0 from the github/docs repository); the CODEOWNERS plan matrix (from the GitHub plans page, not this one); GitButler's on-disk state location.
