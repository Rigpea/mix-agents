# Git Constitution (proposed, 2026-10-07, for the owner's review)

Rules the Git & Release department enforces for every repository the fleet touches. Each rule names its enforcement point
in Mix-Agents (existing code, or the component the proposal adds) and its risk tier (see PROPOSAL.md §5). "MUST" and
"MUST NOT" are hard gates: the policy engine refuses the operation and records why. "SHOULD" is checked and reported.
Sources: Pro Git, git-worktree docs, GitHub Flow, GitHub rulesets, Conventional Commits 1.0.0, SemVer 2.0.0, Keep a Changelog,
Gitleaks, pre-commit, GitHub Actions secure-use (see source-notes-core.md and source-notes-safety.md).

## Where we stand today (facts read from the code, 2026-10-07)

- The fleet already isolates every objective in a git worktree on branch `mix/<objective-id>` (`tools/sandbox.py`,
  `Sandbox.worktree`), parallel tasks in detached worktrees whose changes return as patches (`fork`, `patch`, `apply_patch`).
- Before each task the harness commits everything in the worktree as `checkpoint before <task-id>` with `git add -A`
  (`orchestrator/agents._checkpoint_before_task` -> `Sandbox.commit_baseline`). Consequence measured today: a compiled
  `app/__pycache__/*.pyc` was committed on the pagination branch and a worker's stray `uv.lock` landed on the ledger branch.
- The result handed to the owner is a branch of checkpoint commits with the last task's work possibly uncommitted; there is
  no Conventional Commit, no PR, no secret scan, no commit validation, no cleanup; `Sandbox.remove` uses `worktree remove
  --force`; five worktrees from earlier objectives are still on disk under `state/local/worktrees/`.
- Human approval exists as a per-task gate (`requires_approval` -> `needs_approval` until `approvals[task_id]` is set); the
  board (Opus + GPT) signs off results; usage limits park work with service-supplied resets (`RuntimeAvailability`).

## The rules

| ID | Rule | Enforcement in Mix-Agents | Tier |
|---|---|---|---|
| GIT-001 | Only the Git Manager may merge to, tag or release from a shared branch. Workers and builders never run `git` against shared refs. | Workers' `run_command` allow-list keeps `git` read-only today (`ALLOWED_COMMANDS` note "git read-only only"); the proposal moves all writes to `git_ops` behind the Git Manager role; the board's seats call it, nobody else. | high |
| GIT-002 | One task id -> one isolated worktree and branch by default; a branch is checked out in at most one worktree (git's own rule). | Existing `Sandbox.worktree` / `fork`; the proposal adds a workspace registry (owner, task, branch, base SHA, created/last-used) in SQLite so ownership is checkable. | low |
| GIT-003 | Never touch the owner's dirty files or another agent's worktree. | `git_ops.inspect` refuses to operate in the owner's checkout when `git status --porcelain` is non-empty for paths outside the task scope; worktree ownership from the registry; the fleet already never works in the owner's checkout. | low |
| GIT-004 | Changes are scoped to the task: no `git add -A`, no `git add .`. Staging is explicit and path-listed, checked against the task's allowed paths and the repository's ignore rules. | New `git_ops.stage(paths)`; the checkpoint commit changes to a scoped stage of the task's own changed files, excluding `__pycache__`, `*.pyc`, lockfiles not already tracked, and anything ignored; a diff verifier compares the index with the allowed list. | low |
| GIT-005 | Commit messages follow Conventional Commits 1.0.0: `type(scope)!: description`, body, footers; the task id as a git trailer `Task-ID: <id>`; short and meaningful. | New commit validator (regex + spec rules) run before every commit; checkpoint commits are squashed into conventional commits before a PR (GIT-019). | low |
| GIT-006 | No secrets, credentials or generated sensitive artefacts in commits. | Gitleaks on the staged diff before every commit (`gitleaks git --pre-commit --staged --redact`, exit 1 blocks, 126 = config error also blocks) plus the fleet's own secret-name scan as fallback when gitleaks is absent (recorded as `scanner: fallback`); `.gitleaksignore` fingerprints only through the owner's approval; `.gitignore` audit. | low (blocks) |
| GIT-007 | All required checks pass before merge: the harness's own evidence (tests, department audit) locally, CI status on the host when available. | Existing evidence collection; new `git_ops.checks()` reads `gh pr checks` when a remote exists; merge refuses on any failing or pending required check. | high |
| GIT-008 | Never force-push protected or shared branches; never `reset --hard` or `clean -fdx` on trees the fleet does not own. | Denied-command list in the adapter (`push --force`, `push -f`, `--force-with-lease` to protected refs, `reset --hard` outside an owned worktree, `clean -fdx`, `branch -D` of unowned branches, `filter-branch`, `rebase` of pushed history); no override flag exists in code; a recovery procedure is a separate, owner-approved operation. | forbidden |
| GIT-009 | Merge conflicts are never resolved silently: preserve both sides, stop, and raise a conflict ticket with the files and hunks. | `git_ops.merge`/`rebase` run with `--no-commit`/dry-run first; on conflict the operation returns `status: conflict`, writes both versions to the evidence dir, and the Manager opens a task for a human or the builder with the conflict listed; the existing parallel-wave merge already re-runs a task on a failed `git apply --check`. | high |
| GIT-010 | Merging to the default branch requires review and human approval until the owner opts into a defined auto-merge scope per repository. | `git_ops.merge` requires `approval_proof` referencing an `approvals[...]` entry for that exact operation id; the board's sign-off is necessary, not sufficient. | high |
| GIT-011 | Tag and release decisions are separate from commits; the version-bump policy is documented per repository. | `propose_release` produces a proposal (bump, changelog entry, tag) from Conventional Commits; a separate approved `release` operation applies it. | high |
| GIT-012 | Public history is never rewritten; normal rollback is `git revert` (`-m 1` for merge commits). | `git_ops.revert(commit)` is the only rollback tool; it refuses on dirty trees, uses `-m 1` for merges and produces a conventional `revert:` commit; the audit notes that re-merging a reverted merge needs the revert reverted first (Pro Git). | high |
| GIT-013 | GitHub tokens are minimal and live in the secret store; Actions default to read-only `GITHUB_TOKEN` permissions. | `gh` auth via the owner's login (today's token has the broad `repo` scope: phase 2 proposes a fine-grained token per repository with contents + pull-requests write only); any PAT in `.env` is never handed to a worker; workflow templates carry `permissions: contents: read` by default and pin actions to full SHAs. | medium |
| GIT-014 | Every operation produces structured telemetry and actionable errors. | New `git_ops.audit` table (operation id, task, repo, op, before/after SHAs, files, status, error, approval id, duration) plus `fleet.py git log`; failures say what to do next. | all |
| GIT-015 | Worktrees are cleaned up only after evidence is recorded, the work is integrated (merged or PR opened), and the tree has no uncommitted changes. | `git_ops.cleanup` preconditions; `fleet.py git prune` lists candidates and removes only those that pass; `worktree remove` without `--force` by default. | low |
| GIT-016 | Merging is not deploying; changes with migrations need a forward and rollback assessment before any deploy step. | The backend department's ADR/migration rules mark migration changes; `propose_release` flags them and requires the assessment text in the release proposal. | high |
| GIT-017 | Before merging, revalidate against the current base SHA: if the default branch moved since the branch was built, rebase or merge the base in, rerun the evidence, then merge. | `expected_base_sha` on every merge request; a freshness check compares it with the live base; on drift the operation returns `needs_review` with the new SHA and the Manager reruns integration evidence; the merge itself passes `gh pr merge --match-head-commit <sha>` so the host refuses if the head moved meanwhile. | high |
| GIT-018 | If the host does not offer a protection feature on the account's plan, say so and keep the local gates. | Capability detection (`gh api repos/{owner}/{repo}/rulesets`, branch protection endpoints; GitHub Free private repositories have no protected branches, required reviewers or code owners) with the result recorded; the local gates (GIT-004..010) are always on. | all |
| GIT-019 (ours) | Checkpoint commits are internal. Before a PR, the branch is squashed into one or more Conventional Commits with the task trailers; the checkpoint history is kept in a `refs/mix/checkpoints/<objective>` ref for recovery, not on the PR branch. | `git_ops.squash_for_pr`; verified by the commit validator. | medium |
| GIT-020 (ours) | Generated and environment files never enter a commit: `__pycache__`, `*.pyc`, `.pytest_cache`, `.venv`, `node_modules`, screenshots and audit evidence, `_dispute/`, `_contract/`, lockfiles the repository does not already track. | The scoped stage excludes them; the audit records what was excluded so a worker's claim can be checked. | low |
| GIT-021 (ours) | The Git Manager proposes nothing it has not verified by a read-only command first: every write is preceded by `status`, `diff --cached`, `rev-parse` of the refs involved, and the result is re-read after. | Adapter pattern: inspect -> policy -> execute -> verify; the audit row stores both reads. | all |

## Risk tiers and who may approve

| Tier | Operations | Default |
|---|---|---|
| low | create worktree, inspect, scoped stage, local conventional commit, run evidence, draft a PR body | allowed for repositories and paths the objective approved |
| medium | push the task branch, open or update a PR, trigger CI | allowed only with a per-repository pre-authorisation in config (`vcs.remote_writes: [repo ...]`); otherwise `needs_approval` |
| high | merge to default, tag, release, publish, delete branches, revert shared code, anything touching migrations or security-sensitive configuration | human approval per operation id; the board's sign-off is required but never sufficient; approval of a task is not approval of its remote actions |
| forbidden | force-push to protected or shared refs, `reset --hard` on unowned trees, `clean -fdx`, deleting others' branches or worktrees, bypassing the secret scan | no code path; a recovery procedure is a separate owner-run runbook |
