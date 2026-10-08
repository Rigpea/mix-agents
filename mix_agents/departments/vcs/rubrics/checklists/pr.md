## Pull request checklist (distilled from GitHub Flow (CC BY 4.0), the gh manual (MIT), GitHub rulesets / protected branches (CC BY 4.0), Release Please README (Apache-2.0: squash recommendation), GIT_CONSTITUTION GIT-007 / GIT-010 / GIT-013 / GIT-017 / GIT-018 / GIT-019; facts in source-notes-core.md §3, §5, §6, §10)

When a PR is opened (phase 2; medium tier)
- MUST be after the board's sign-off of the objective and after `squash_for_pr` (GIT-019): the PR branch carries one or more Conventional Commits with task trailers, never `checkpoint before ...` commits.
- MUST be preceded by the branch-range secret scan (`gitleaks git --log-opts="<base>..<head>"`, security.md) with exit 0; a finding blocks `push_branch` and `open_pr`.
- `push_branch` and `open_pr` need the repository in `vcs.remote_writes` (per-repository pre-authorisation, off by default); otherwise the operation returns `needs_approval` with the exact `approve git:<operation-id>` command.
- MUST open as a draft (`--draft`) until the evidence report is complete and all local gates are green; mark ready for review only then.
- `open_pr` MUST first look for an existing PR for the branch (`gh pr view <branch> --json number,url,state`) and return it instead of opening a duplicate (idempotency).

Title and body
- Title = the description of the squashed Conventional Commit (`feat(api): add refresh-token rotation`), <= 72 chars; multi-commit PRs use the objective's one-line summary in the same grammar.
- Body = the evidence report, in this order: objective and id; tasks with their roles and attempt counts; the harness test runs (executed / passed / failed) per task and at integration; department audits (verdicts, material findings resolved); board decisions (plan, evaluate, sign-off outcomes with rounds); disputes settled by experiment (dispute ids); files changed; migrations touched and the rollback note; `Mix-Operation: <id>` and `Objective: <id>` as the last lines so replay can find the PR.
- The body MUST NOT paste raw diffs, raw logs or the commit log (the PR shows the diff; Keep a Changelog: "changelogs are for humans" applies to PR bodies too).

Non-interactive gh usage (every flag explicit, nothing prompts)
- `gh pr create --head <branch> --base <default> --title <t> --body-file - [--draft] [--reviewer ...] [--label ...]`; `--fill` is never used (it would copy checkpoint messages); `--dry-run` may still push, so it is not a safe preview.
- `gh pr view <n> --json number,url,state,isDraft,baseRefOid,headRefOid,mergeStateStatus,mergeable,reviewDecision,statusCheckRollup`.
- `gh pr checks <n> --required --json name,state,bucket,link` (exit 8 = pending, 1 = failing) ; `--watch` only with a timeout.
- `gh pr merge <n> --squash --match-head-commit <head-sha> [--delete-branch]`; the strategy flag is mandatory (else gh prompts); `--admin` is a denied flag (it bypasses requirements); `--auto` only inside an owner-approved auto-merge scope (GIT-010).
- `gh` exit 4 = authentication required; `gh auth status` exits 1 on auth problems: remote operations MUST return `blocked` with the `gh auth status` text and the fix (`gh auth login` / refresh), never retry blindly (GIT-013, test E9).

Before a merge may be requested (GIT-007, GIT-017, GIT-010)
- Required checks MUST all be green: the harness's own evidence for every task and the integration run (local gate, always), plus every required host check when the repository has CI (`gh pr checks --required`; pending is not green).
- The base MUST be fresh: `baseRefOid` equals the objective's `expected_base_sha`, else `needs_review`, rebase/merge-in in the worktree, rerun integration evidence, update the PR, then retry (branches.md).
- The board's sign-off MUST be recorded for this objective; it is necessary and never sufficient: a human approval for THIS operation id (`approvals["git:<id>"]`) is required for every merge to the default branch until the owner defines an auto-merge scope for the repository.
- Host protections (require PR, required checks, block force pushes, linear history) are enabled where the plan allows (private repos need GitHub Pro; org rulesets need Team/Enterprise); when absent, the result records `host_protection: unavailable` and the local gates stand (GIT-018).
- Squash merge is the default (one conventional commit on the default branch; Release Please relies on a linear history); `--merge` or `--rebase` only by repository policy recorded in its ADR.

What the reviewer verifies in a PR
- The diff matches the evidence report (files changed, tests added); no generated or environment files (commits.md exclusions) and no secrets.
- Every commit message passes commits.md; trailers present; no checkpoint commits.
- Tests and audits in the body are the harness's numbers (they can be checked against `state/local/telemetry.sqlite3` and the department evidence folders), not the builder's summary.
- Migrations: forward and rollback notes present (release.md, GIT-016); the PR says explicitly that merging is not deploying.
- After merge: the task branch is deleted and the worktree cleaned up through `cleanup` (branches.md); both appear in the audit log.
