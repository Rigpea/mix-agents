# Git / version-control department: source notes (Tier 1-2, core policy and releases)

Read 2026-10-07. Every bullet is a statement from the source itself (command, flag, rule text, limit), not advice. Licence names are
quoted as the source states them; "vendorable" means the text may be copied into `rubrics/vendor/` with its licence beside it
(CC BY / MIT / Apache yes; CC BY-NC-SA, NoDerivatives or plain copyright no, notes only). Pinned commits are the HEAD read that day.

## 1. Pro Git, 2nd edition (Scott Chacon, Ben Straub)

- URL: https://git-scm.com/book/en/v2 (source https://github.com/progit/progit2)
- Licence (quoted from the book page): "All content is licensed under the Creative Commons Attribution Non Commercial Share Alike 3.0 license."
- Vendorable: **no** (NonCommercial + ShareAlike): notes only, in our own words.
- Facts:
  - Git keeps three trees: HEAD (last commit snapshot, next parent), Index (proposed next commit, the "staging area"), Working Directory (sandbox). `reset` moves through them in order and stops where told: `--soft` moves the branch only; `--mixed` (default) also makes the index look like HEAD; `--hard` also makes the working directory look like the index.
  - `--hard` is "the only way to make reset truly dangerous": uncommitted working-directory changes it overwrites are unrecoverable; every other reset form can be undone via the reflog.
  - Reset vs checkout table: `reset --hard [commit]` is NOT working-directory safe; `checkout <commit>` is; `checkout [commit] <paths>` is NOT (it writes the working directory); `reset [commit] <paths>` only updates the index (the opposite of `git add`).
  - Recovery: `git reflog` records where HEAD has been; `git log -g` shows it as a log; recover a lost commit with `git branch recover-branch <sha>`. Without a reflog, `git fsck --full` lists "dangling commit" objects to branch from.
  - "Anything that is committed in Git can almost always be recovered ... anything you lose that was never committed is likely never to be seen again."
  - `git restore <file>` is called "a dangerous command": local changes are gone, replaced by the last staged or committed version.
  - `git commit --amend` replaces the last commit; "Only amend commits that are still local and have not been pushed somewhere."
  - The rebase rule, verbatim: "Do not rebase commits that exist outside your repository and that people may have based work on." Guidance: "rebase local changes before pushing to clean up your work, but never rebase anything that you've pushed somewhere."
  - Undoing a merge: option 1 "fix the references" with `git reset --hard HEAD~` only when the merge exists locally (it rewrites history and loses later commits); option 2 "reverse the commit" with `git revert -m 1 HEAD`, where `-m 1` keeps parent #1 (the branch merged into) and undoes parent #2's changes.
  - A reverted merge cannot simply be re-merged later (`git merge topic` says "Already up-to-date"); the fix is to revert the revert (`git revert ^M`) and then merge again.
  - Conflict tooling shown: `git merge --abort` (fails only with unstashed uncommitted changes), `git checkout --conflict=diff3 <file>`, `git config --global merge.conflictstyle diff3`, `git checkout --ours|--theirs <file>`, `git diff --ours|--theirs|--base`, `git log --oneline --left-right --merge`, `git log --cc -p -1` after resolution.
  - `git gc --auto` runs when there are roughly 7,000 loose objects or more than 50 packfiles; history rewriting to remove objects (`filter-branch`) "is destructive to your commit history" and requires every collaborator to rebase.

## 2. git-worktree manual page

- URL: https://git-scm.com/docs/git-worktree
- Licence: the manual pages are part of Git's own Documentation tree, licensed GPL-2.0 (git/git `COPYING`: "the only valid version of the GPL as far as this project is concerned is _this_ particular version of the license (ie v2 ...)"). Not shown on the page itself.
- Vendorable: GPL-2.0 text may be copied with the licence; we keep notes instead (no need to ship GPL text in the department).
- Facts:
  - Subcommands: `add <path> [<commit-ish>]`, `list [-v | --porcelain [-z]]`, `lock [--reason <string>] <worktree>`, `move <worktree> <new-path>`, `prune [-n] [-v] [--expire <expire>]`, `remove [-f] <worktree>`, `repair [<path>...]`, `unlock <worktree>`.
  - `add` flags: `-b <new-branch>` / `-B`, `--detach`, `--checkout` / `--no-checkout`, `--lock [--reason <string>]`, `--orphan`, `--guess-remote` / `--no-guess-remote`, `--track` / `--no-track`, `--relative-paths`, `-f` / `--force`, `-q`.
  - Branch exclusivity, verbatim: "By default, `add` refuses to create a new worktree when <commit-ish> is a branch name and is already checked out by another worktree". `--force` overrides it.
  - `remove` refuses by default: "Unclean worktrees (untracked files, modifications in tracked files), worktrees with submodules"; `-f` removes unclean ones; `-f -f` removes a locked one; the main worktree cannot be removed.
  - `move` cannot move the main worktree or a linked worktree containing submodules; `--force` twice for locked destinations.
  - `list --porcelain [-z]` is the script-stable format (NUL-terminated with `-z`).
  - Pruning, verbatim: "If a working tree is deleted without using `git worktree remove`, then its associated administrative files, which reside in the repository ... will eventually be removed automatically (see `gc.worktreePruneExpire` ...), or you can run `git worktree prune`". Locked worktrees are not pruned (`lock` adds a file named `locked` to the entry's directory, containing the reason).
  - Each linked worktree has a private directory `$GIT_DIR/worktrees/<id>` (`<id>` = basename of the path, numbered for uniqueness); the linked worktree's top directory holds a `.git` *file*; inside it `$GIT_DIR` points to that private directory and `$GIT_COMMON_DIR` to the main `.git`.
  - `repair` re-establishes connections after worktrees or the repository were moved manually.
  - Local git: 2.51.0. From its `git config` manual: `gc.worktreePruneExpire` runs `git worktree prune --expire 3.months.ago`; `gc.reflogExpire` "defaults to 90 days"; `gc.reflogExpireUnreachable` "defaults to 30 days"; `gc.pruneExpire` calls `prune --expire 2.weeks.ago`; `gc.auto` default 6700.

## 3. GitHub Flow

- URL: https://docs.github.com/en/get-started/using-github/github-flow
- Licence: GitHub Docs content repository `github/docs` is `CC-BY-4.0` ("Creative Commons Attribution 4.0 International", from the repo licence metadata; commit 7b807926df3c). Not shown on the page.
- Vendorable: **yes** (CC BY 4.0, attribution).
- Facts:
  - Six steps as headed on the page: Create a branch; Make changes; Create a pull request; Address review comments; Merge your pull request; Delete your branch.
  - "Create a branch in your repository." / "Create a pull request to ask collaborators for feedback on your changes." / "Once your pull request is approved, merge your pull request." / "After you merge your pull request, delete your branch."
  - Branch names: "a short, descriptive branch name", examples `increase-test-timeout`, `add-code-of-conduct`.
  - "GitHub flow is a lightweight, branch-based workflow. The GitHub flow is useful for everyone, not just developers."

## 4. Trunk-Based Development (Paul Hammant)

- URL: https://trunkbaseddevelopment.com/ (site source https://github.com/paul-hammant/tbd, licence metadata NOASSERTION)
- Licence: footer "© 2017-2020: Paul Hammant. With Contributions from friends." No open licence found.
- Vendorable: **no**: notes only.
- Facts:
  - Definition: "A source-control branching model, where developers collaborate on code in a single branch called 'trunk' and resist any pressure to create other long-lived development branches."
  - Short-lived feature branches: "the branch should only last a couple of days. Any longer than two days, and there is a risk of the branch becoming a long-lived feature branch"; "the developer count should stay at one (or two if pair-programming). These short-lived feature branches are not shared within a team"; the branch is deleted after merge.
  - "Very small teams may commit direct to the trunk"; larger teams use "short-lived feature branches ... for code-review and build checking".
  - Release branches "cut from the trunk on a just-in-time basis, are 'hardened' before a release ... and those branches are deleted some time after release."
  - "use feature flags in day to day development to allow for hedging on the order of releases."

## 5. GitHub rulesets and protected branches

- URLs: https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets ; .../managing-rulesets/about-rulesets ; .../managing-protected-branches/about-protected-branches ; https://docs.github.com/en/get-started/learning-about-github/githubs-plans
- Licence: CC BY 4.0 (github/docs). Vendorable: **yes**.
- Facts:
  - Ruleset rules by name: Restrict creations; Restrict updates; Restrict deletions (enabled by default); Require linear history; Require deployments to succeed before merging; Require signed commits; Require a pull request before merging (sub-options: required approvals 0-10, dismiss stale approvals on new commits, require review from Code Owners, require approval of the most recent reviewable push, require conversation resolution, allowed merge methods, required reviewers by file path up to 15 teams); Require status checks to pass before merging (strict "up to date" or loose); Block force pushes (enabled by default); Require secret scanning alerts resolved (public preview); Require code scanning results; Require code quality results; Restrict code coverage (public preview).
  - Push rules (private/internal repos and their fork network): Restrict file paths (200 entries, 200 chars each), Restrict file path length, Restrict file extensions, Restrict file size.
  - "You can have up to 75 rulesets per repository, and 75 organization-wide rulesets." Enforcement: Active or Disabled. Bypass lists may name roles, teams or GitHub Apps.
  - Layering: "Rulesets and branch protection rules can both protect branches in a repository. They work alongside each other, and all applicable rules are enforced"; on conflict "the most restrictive version of the rule applies." Only one branch protection rule applies at a time; "This restriction does not apply to rulesets".
  - Protected-branch settings by name: require PR reviews; required status checks; require conversation resolution; require signed commits; require linear history; require merge queue; require deployments; lock branch; do not allow bypassing; restrict who can push; allow force pushes; allow deletions.
  - Plan limits (GitHub's plans page): GitHub Free for personal accounts lists no protected branches, required reviewers or code owners; **GitHub Pro adds, for private repositories: "Required pull request reviewers", "Multiple pull request reviewers", "Protected branches", "Code owners"**. About-rulesets says org-level rulesets are "for customers on GitHub Team and GitHub Enterprise plans". So on a private repo under GitHub Free, branch protection is not available: local gates must stand in (policy GIT-018).

## 6. GitHub CLI (`gh`)

- URLs: https://cli.github.com/manual/gh_pr_create , gh_pr_merge , gh_pr_checks , gh_pr_view , gh_auth_status , gh_help_exit-codes
- Licence: the CLI and its manual source (cli/cli) are MIT. Vendorable: **yes**.
- Facts:
  - `gh pr create` flags: `-a/--assignee` (`@me` allowed), `-B/--base`, `-b/--body`, `-F/--body-file` ("-" reads stdin), `-d/--draft`, `--dry-run` ("Print details instead of creating the PR. May still push git changes."), `-e/--editor`, `-f/--fill`, `--fill-first`, `--fill-verbose`, `-H/--head`, `-l/--label`, `-m/--milestone`, `--no-maintainer-edit`, `-p/--project`, `--recover`, `-r/--reviewer`, `-T/--template`, `-t/--title`, `-w/--web`, `--attach`. When the branch is not fully pushed, `create` prompts for where to push; `--head` avoids the prompt.
  - `gh pr merge` flags: `-m/--merge`, `-r/--rebase`, `-s/--squash`, `--auto` ("Automatically merge only after necessary requirements are met"), `--disable-auto`, `--admin` (bypass requirements), `-d/--delete-branch`, `--match-head-commit <SHA>` ("Commit SHA that the pull request head must match to allow merge"), `-t/--subject`, `-b/--body`, `-F/--body-file`, `-A/--author-email`. With no strategy flag it prompts interactively.
  - `gh pr checks` flags: `--fail-fast`, `-i/--interval` (default 10 s), `--json` (fields bucket, completedAt, description, event, link, name, startedAt, state, workflow), `--required`, `--watch`, `-w/--web`. Exit code 8: "Checks pending".
  - `gh pr view --json` fields include baseRefName, baseRefOid, headRefName, headRefOid, isDraft, mergeStateStatus, mergeable, reviewDecision, statusCheckRollup, state, url, number, mergedAt, mergeCommit, latestReviews, files, commits.
  - `gh auth status`: reports authentication state per host and the active account; exits 1 when any host has authentication issues (details on stderr); with `--json` it "will always exit with zero regardless of any authentication issues, unless there is a fatal error". Flags `-a/--active`, `-h/--hostname`, `-t/--show-token`.
  - Exit codes: 0 success; 1 "fails for any reason"; 2 "gets cancelled"; 4 "requires authentication"; individual commands may add more (e.g. 8 for pending checks).

## 7. Conventional Commits 1.0.0

- URL: https://www.conventionalcommits.org/en/v1.0.0/
- Licence (footer): "Creative Commons - CC BY 3.0". Vendorable: **yes**.
- Facts:
  - Structure: `<type>[optional scope]: <description>` then `[optional body]` then `[optional footer(s)]`.
  - Spec rules (16): a commit MUST be prefixed with a type (a noun such as `feat`, `fix`), optional scope in parentheses, optional `!`, then `: `; `feat` MUST be used for new features, `fix` for bug fixes; the description MUST follow the colon and space; a body MAY follow one blank line after the description; footers MAY follow one blank line after the body, each `token: value` or `token #value`; footer tokens MUST use `-` in place of whitespace (e.g. `Acked-by`), except `BREAKING CHANGE`; breaking changes MUST be indicated by `!` before the colon or by a `BREAKING CHANGE:` footer (uppercase); with `!`, the footer MAY be omitted; types other than feat/fix MAY be used; units are case-insensitive except `BREAKING CHANGE`; `BREAKING-CHANGE` is a synonym in footers.
  - SemVer mapping stated by the spec: `fix` -> PATCH, `feat` -> MINOR, `BREAKING CHANGE` (any type) -> MAJOR.
  - FAQ: teams may define their own types ("the flexibility of Conventional Commits allows your team to come up with their own types and change those types over time").
  - Footers follow the git trailer convention, which is what makes a `Task-ID: AUTH-014` footer valid.

## 8. Semantic Versioning 2.0.0

- URL: https://semver.org/
- Licence (footer): "Creative Commons ― CC BY 3.0". Vendorable: **yes**.
- Facts (the 11 rules, abridged with exact MUST wording):
  1. "Software using Semantic Versioning MUST declare a public API."
  2. "A normal version number MUST take the form X.Y.Z where X, Y, and Z are non-negative integers, and MUST NOT contain leading zeroes."
  3. "Once a versioned package has been released, the contents of that version MUST NOT be modified."
  4. "Major version zero (0.y.z) is for initial development. Anything MAY change at any time."
  5. "Version 1.0.0 defines the public API."
  6. PATCH "MUST be incremented if only backward compatible bug fixes are introduced."
  7. MINOR "MUST be incremented if new, backward compatible functionality is introduced."
  8. MAJOR "MUST be incremented if any backward incompatible changes are introduced."
  9. Pre-release: a hyphen and dot-separated identifiers after the patch (e.g. `1.0.0-alpha.1`); lower precedence than the release.
  10. Build metadata: a plus sign and dot-separated identifiers (e.g. `1.0.0+20130313144700`); ignored for precedence.
  11. Precedence compares major, minor, patch, then pre-release identifiers (numeric identifiers numerically).
  - FAQ: "If your software is being used in production, it should probably already be 1.0.0. If you have a stable API on which users have come to depend, you should be 1.0.0." An accidental incompatible minor release: "Fix the problem and release a new minor version that corrects the problem and restores backward compatibility."

## 9. Keep a Changelog 1.1.0

- URL: https://keepachangelog.com/en/1.1.0/
- Licence (footer): "Keep a Changelog is MIT licensed". Vendorable: **yes**.
- Facts:
  - Principles: "Changelogs are for humans, not machines."; an entry for every version; same change types grouped; versions and sections linkable; latest version first; release date shown; follows Semantic Versioning.
  - Change types: Added (new features), Changed (changes in existing functionality), Deprecated (soon-to-be removed), Removed (now removed), Fixed (bug fixes), Security (vulnerabilities).
  - An `Unreleased` section at the top; dates `YYYY-MM-DD` (ISO 8601); file name `CHANGELOG.md`; yanked format `## [0.0.5] - 2014-12-13 [YANKED]`.
  - "Using commit log diffs as changelogs is a bad idea: they're full of noise."

## 10. Release Please (googleapis/release-please, release-please-action)

- URLs: https://github.com/googleapis/release-please (commit fa67225b42d8), https://github.com/googleapis/release-please-action
- Licence: Apache-2.0 ("Apache License 2.0"). Vendorable: **yes** (docs).
- Facts:
  - "automates CHANGELOG generation, the creation of GitHub releases, and version bumps for your projects" by parsing Conventional Commits; it opens a release PR that is "kept up-to-date as additional work is merged"; merging it updates changelog and language files, tags the commit with the version, and creates a GitHub Release from the tag.
  - Bump rules: `fix:` -> patch, `feat:` -> minor, `feat!:` / `fix!:` / `refactor!:` (any `!`) -> major; pre-1.0 options `bump-minor-pre-major` and `bump-patch-for-minor-pre-major`.
  - Squash merges are "highly" recommended: "A linear git commit history makes it much easier to follow history, find and revert bugs, control the release-please changelog, and keep a clean main branch."
  - Release types: bazel, dart, elixir, go, helm, java, krm-blueprint, maven, node, expo, ocaml, php, python, R, ruby, rust, sfdx, simple, terraform-module.
  - Manifest mode: `release-please-config.json` (packages, release types, options) and `.release-please-manifest.json` (last released version per package); per-package options include `release-type`, `package-name`, `changelog-path` (default `CHANGELOG.md`), `changelog-sections`, `include-component-in-tag` (false -> tag `v<version>`); `release-please bootstrap --token=... --repo-url=<owner>/<repo> --release-type=...` opens a PR that creates both files.
  - Magic footers: `Release-As: x.x.x` forces a version; PR bodies may carry `BEGIN_COMMIT_OVERRIDE` ... `END_COMMIT_OVERRIDE`; labels `autorelease: pending|tagged|snapshot|published`.
  - Action: `googleapis/release-please-action@v4` on push to `main`, permissions `contents: write`, `issues: write`, `pull-requests: write`; inputs token, release-type, config-file, manifest-file, target-branch, skip-github-release, skip-github-pull-request, fork; outputs `release_created`, `tag_name`, `version`, `paths_released`. Caveat: "events triggered by the `GITHUB_TOKEN` will not create a new workflow run": a PAT or GitHub App token is needed for CI to run on the release PR.

## 11. Changesets (changesets/changesets)

- URL: https://github.com/changesets/changesets (commit c73949ba7b31); current guide at https://changesets.dev/guide/getting-started
- Licence: MIT ("MIT License, Copyright (c) 2019 Ben Conolly"). Vendorable: **yes**.
- Facts:
  - "a tool to manage versioning and changelogs with a focus on monorepos"; contributors "declare how their changes should be released, and it'll handle updating package versions, changelogs, and publishing based on the provided changesets"; "also beneficial for single package repos".
  - Commands: `changeset` / `changeset add` writes a changeset file; `changeset version` "consumes all changesets, and updates to the most appropriate semver version based on those changesets. It also writes changelog entries for each consumed changeset."; `changeset publish` "will run npm publish in each package that is of a later version than the one currently listed on npm."
  - Ecosystem: npm packages (`@changesets/cli`); GitHub action `changesets/action` exists. The in-repo intro doc is marked outdated; `.changeset/config.json` keys and `changeset status` were not verified from the source read.

## 12. git-cliff (orhun/git-cliff)

- URLs: https://github.com/orhun/git-cliff (commit 60e0be97e945), https://git-cliff.org/docs/usage/args
- Licence: "Licensed under either of Apache License Version 2.0 or The MIT License at your option" (LICENSE-APACHE, LICENSE-MIT). Vendorable: **yes**.
- Facts:
  - Generates "changelog files from the Git history", with built-in Conventional Commits support and "regex-powered custom parsers"; output shaped by a configuration file (`cliff.toml`, created with `--init`).
  - Arguments: `--config <PATH>`, `--workdir`, `--repository`, `--output [<PATH>]`, `--prepend [<PATH>]`, `--tag <TAG>` ("Sets the tag for the latest version"), `--bump` ("Bumps the version for unreleased changes"), `--bumped-version` ("Prints bumped version for unreleased changes"), `--unreleased`, `--latest`, `--current`, `--topo-order`, `--include-path` / `--exclude-path`, `--tag-pattern`, `--ignore-tags`, `--with-commit`, `--skip-commit`, `--strip`, `--context` / `--from-context`, `--github-token` / `--github-repo`.
  - Changelog-only: it does not open PRs, tag or publish; it is the fit when a repository wants a generated CHANGELOG without Release Please.

## Facts that decide our design

1. A branch can be checked out in only one worktree at a time (`git worktree add` refuses by default): one task = one branch = one worktree is enforced by Git itself; never pass `--force` to `add`.
2. `git worktree remove` refuses unclean worktrees by default: the cleanup precondition (GIT-015) is Git's own rule; the service must never pass `-f`.
3. Linked worktrees live under `$GIT_DIR/worktrees/<id>` and are pruned after `gc.worktreePruneExpire` (3 months) when their directory vanished; `git worktree list --porcelain -z` is the stable inventory for the lifecycle manager.
4. Reflog entries last 90 days (30 for unreachable): anything committed in a task worktree is recoverable for weeks; uncommitted work lost to `reset --hard` or `restore` is not. Hence: commit before any destructive step, and never run `reset --hard`, `restore`, `clean` on a tree the service does not own.
5. The normal rollback on shared history is `git revert` (`-m 1` for merges); rewriting pushed history is forbidden by Pro Git's own rule. Re-merging after a revert needs the revert reverted first: the rollback tool must record that.
6. Conflicts: `git merge --abort` restores the pre-merge state; `--conflict=diff3` and `git log --merge` give both sides and the base for the conflict ticket (GIT-009).
7. GitHub Free on a private repository has no protected branches, required reviewers or code owners (Pro adds them); rulesets at org level need Team/Enterprise. Capability detection first, local gates always (GIT-018).
8. Rulesets we can rely on when the plan allows: Block force pushes and Restrict deletions are on by default; Require PR with approvals, Require status checks (strict), Require linear history, tag rulesets; 75 rulesets per repo.
9. Non-interactive `gh`: always pass `--head` and `--base` to `gh pr create`, a title and `--body-file -`, and a merge strategy flag to `gh pr merge` (else it prompts); `--match-head-commit <sha>` is the freshness guard for GIT-017; `--dry-run` may still push.
10. Exit codes: `gh` 4 = authentication required, 1 = failure, `gh pr checks` 8 = checks pending; `gh auth status` exits 1 on auth issues (but 0 with `--json`): the service pauses remote operations on 4 or auth-status failure (test E9).
11. Conventional Commits footers are git trailers: `Task-ID: <id>` is spec-compliant; `!` or `BREAKING CHANGE:` is the only way to signal a major bump; the validator can be a small parser, no model needed.
12. SemVer applies only once a public API is declared; 0.y.z means anything may change: release proposals must state whether the repository has declared a public API before proposing a MAJOR/MINOR.
13. Release Please derives bumps from the same commit types (fix/feat/`!`), wants squash merges for a linear history, and its action needs `contents: write` + `pull-requests: write` plus a PAT or App token for downstream CI: it is the default release source of truth for a GitHub single-product repo; Changesets only for independently versioned npm packages; git-cliff only for changelog-only repos. Never two of them.
14. Keep a Changelog's rule "changelogs are for humans" means a release proposal carries curated Added/Changed/Fixed/Security entries, not the commit log.
15. Trunk-based: branches older than two days are a risk; one developer per branch; delete after merge. The lifecycle manager reports task branches older than two days as stale.
