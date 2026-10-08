## VCS audit checklist (the VCS auditor, deterministic checks first and the cheap model second in phase 2, applies commits.md, branches.md, pr.md, release.md and security.md to the operation's audit row, the commit range, the index, the worktree registry and, when present, the PR; sources as named in those files)

Report each finding as `<sha or path> - <rule id or short rule> - one line`, grouped by commit then by file; `✓ pass` for clean commits; no preamble. Then the branch block, the secrets block and the approval block. The deterministic results (validator, gitleaks exit code, registry, freshness, denied-command log) are authoritative; the model adds only what they cannot see.

Commits (each commit in `<base>..<head>`)
- Message fails the Conventional Commits grammar (type not in the fleet list, missing `: `, description > 72 chars or past tense, body without a blank line, breaking change not signalled with `!` or `BREAKING CHANGE:`) [commits.md].
- Missing trailers `Task-ID:` / `Objective:` / `Mix-Operation:`; a `checkpoint before` commit still present on a PR branch (GIT-019).
- Unscoped staging: files outside the task's allowed list; generated or environment files committed (`__pycache__`, `*.pyc`, `.venv`, `node_modules`, `_dispute/`, `_contract/`, evidence folders, untracked lockfiles) (GIT-004, GIT-020).
- Two unrelated changes in one commit; version strings changed by a non-release commit [commits.md, release.md].

Branch block
- Branch name not `mix/<objective-id>`; worktree not in the registry or owned by another task (GIT-002/003); branch older than two days without a PR (stale); base SHA at merge differs from `expected_base_sha` (GIT-017); `--match-head-commit` absent from a merge.
- A denied command appears in the operation log (`push --force`, `reset --hard` outside an owned tree, `clean -fdx`, `branch -D` unowned, `worktree remove --force`, `--admin`) (GIT-008); a worktree removed while unclean or before its evidence was recorded (GIT-015).

Secrets block
- gitleaks exit 1 on the staged or branch scan; exit 126; scan skipped or `scanner: fallback` without findings being checked; a tracked file matching the secret-file list; a `.gitleaksignore` fingerprint added without an approval id (GIT-006).
- A token, URL credential or key in a commit message, PR body or workflow file (GIT-013); a workflow with write-default permissions, `pull_request_target` checking out the PR head, unpinned third-party actions, or `${{ github.event.* }}` inside `run:` [security.md].

Approval block
- A medium-tier operation on a repository not in `vcs.remote_writes` without a `needs_approval` result; a merge, tag, release, revert or branch deletion without an `approval_proof` matching THIS operation id, or relying on the board's sign-off alone (GIT-010/011/012).
- A release proposal whose bump disagrees with the commit types or with the release tool; a MAJOR/MINOR proposed on a repository without a declared public API; a 1.0.0 proposal without the owner's API declaration; a migration touched without a rollback assessment (GIT-016); a re-tag of an existing version.

What counts as MATERIAL (the only findings that fail a verdict)
- A secret in any commit of the range, or a skipped/disabled secret scan; a non-conventional message or missing required trailer on a PR branch; unscoped staging or a generated/environment file committed; a stale base at merge time or a merge without the head-commit guard; a missing or mismatched approval proof on a high-tier operation; any denied command attempted; a worktree removed while dirty or before evidence; a release proposal that contradicts the commit types or the tool; a migration without a rollback assessment; a token or credential in a message, body or workflow; a workflow violating the Actions rules above.

Everything else is MINOR: wording of a description, a missing optional scope, a long body, a `Co-authored-by` missing, a PR body section out of order, a branch over two days old that already has a PR open, a `--draft` left on a PR whose evidence is complete, an optional pre-commit hook not installed. Never report commits outside the range or files the operation did not touch.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
