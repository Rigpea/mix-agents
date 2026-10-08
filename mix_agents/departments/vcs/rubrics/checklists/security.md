## VCS security checklist (distilled from Gitleaks README and hook config (MIT), pre-commit docs and pre-commit-hooks (MIT), actionlint README (MIT), GitHub Actions "secure use" and CODEOWNERS docs (CC BY 4.0, restated), GIT_CONSTITUTION GIT-006 / GIT-013 / GIT-018; facts in source-notes-safety.md)

Secrets never enter history (GIT-006)
- Staged gate before every commit: `gitleaks git --pre-commit --staged --redact --no-banner --report-format json --report-path <evidence>/gitleaks.json`; exit 0 clean, 1 findings (block), 126 flag/config error (block as well, say so). The adapter MUST run it on the index the commit would use, after scoped staging.
- Branch gate before push / PR: `gitleaks git --log-opts="<base>..<head>" --redact --report-format json --report-path <evidence>/gitleaks-branch.json`; exit 1 blocks `push_branch` and `open_pr`.
- When gitleaks is not installed (true on this Mac today) the adapter MUST fail closed: run the fleet's own pattern scan, record `scanner: fallback` in the result, and block on its findings; it MUST NOT silently skip the gate. Phase 1 installs gitleaks (`brew install gitleaks`).
- A finding is reported as `file:line - rule-id - redacted match` with the remediation: remove the value and load it from the environment, rotate it if it was ever committed or pushed, or (owner approval only) add its fingerprint `commit:file:rule-id:line` to `.gitleaksignore`. Disabling the scan, lowering `--redact`, or editing `.gitleaks.toml` allowlists without an approval are denied.
- `.gitignore` audit on every commit: `.env`, `*.pem`, `*.key`, `id_rsa*`, `*.p12`, `credentials*.json`, `.aws/`, `.npmrc` with tokens MUST be ignored; `git ls-files` MUST NOT list them; a tracked secret file is a material finding even if its content is clean today.
- pre-commit-hooks to install in the repositories the fleet builds: `detect-private-key`, `detect-aws-credentials`, `check-added-large-files` (default 500 kB), `check-merge-conflict`, `no-commit-to-branch` (main and master), `end-of-file-fixer`.

Tokens and credentials (GIT-013)
- `gh` runs on the owner's login; the current token has the broad `repo` scope: phase 2 proposes a fine-grained token per repository with only `contents: write` and `pull_requests: write` (plus `workflows` only if the fleet edits workflows), stored in `.env`, read by the adapter only, never passed to a worker or a builder.
- MUST NOT write a token into a repository file, a git config inside a worktree, a URL, a commit message, a PR body or a log; `::add-mask::` for any derived value in Actions.
- `GIT_TERMINAL_PROMPT=0` and the sandbox's clean environment for every git/gh subprocess; credential helpers are the owner's, never configured by the fleet.

GitHub Actions secure use (restated from GitHub Docs)
- Workflows the fleet writes MUST set `permissions:` at the top to read-only (`contents: read`) and raise per job only what that job needs; the repository default for `GITHUB_TOKEN` SHOULD be read-only.
- MUST NOT use `pull_request_target` with a checkout of the PR head; fork PRs get no secrets and a read-only token on `pull_request`, and that is the trust boundary.
- MUST NOT interpolate `${{ github.event.* }}` (titles, bodies, branch names, commit messages) directly into `run:`; pass it through an `env:` variable and use the shell variable (script injection).
- MUST pin third-party actions to a full-length commit SHA (the only immutable reference), with the tag in a comment; renovate or manual bumps update the SHA.
- Deploy jobs use environments with required reviewers (secrets are unavailable until approved) and OIDC for cloud credentials instead of long-lived keys.
- Events made with `GITHUB_TOKEN` do not trigger new workflow runs; a release PR that must run CI needs a PAT or GitHub App token (release.md).
- actionlint MUST pass on `.github/workflows/*.yml` before a PR that touches them (exit 1 findings, 2 bad arguments, 3 fatal); it also flags unpinned actions and untrusted-input injection.

Ownership and review of sensitive paths
- `.github/CODEOWNERS` (first in GitHub's search order) names owners for `.github/workflows/`, auth/security modules, migrations, infrastructure and release configuration; last matching pattern wins; owners need write access; one listed owner's approval satisfies "require review from code owners".
- CODEOWNERS enforcement needs GitHub Pro/Team/Enterprise on private repositories; when the plan lacks it the fleet's reviewer rule stands: changes under those paths are high tier and need the owner's approval (GIT-018).

pre-commit configuration the fleet installs (pinned, reproducible)
- `.pre-commit-config.yaml` with `rev` pinned to a tag or SHA (mutable refs are unsupported); stages: `pre-commit` (gitleaks, the pre-commit-hooks above), `commit-msg` (the Conventional Commits validator: one argument = the message file; non-zero exit aborts), `pre-push` (branch gitleaks + the project's test command).
- `pre-commit install --hook-type pre-commit --hook-type commit-msg --hook-type pre-push`; `pre-commit run --all-files` once at onboarding and the result recorded; `pre-commit autoupdate` only as a reviewed PR.
