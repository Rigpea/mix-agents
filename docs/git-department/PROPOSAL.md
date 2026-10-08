# Git & Release Engineering department: policy and architecture package (2026-10-07, for the owner's review)

Per the assignment in the owner's reference pack: nothing is implemented yet. This package proposes the policy, the
architecture, the tool API, the decision records, the test plan and the exact file changes. After approval, phase 1 builds
one safe vertical slice: create task worktree -> agent edits -> validate -> commit locally -> summarise evidence.

Companion documents in this folder: `GIT_CONSTITUTION.md` (rules with enforcement points and tiers), `git-manager-api.md`
(operations, results, failure modes), `decisions/0001-worktrees-not-gitbutler.md`, `decisions/0002-release-tooling.md`,
`source-notes-core.md` and `source-notes-safety.md` (facts and licences read from the sources on 2026-10-07).

## 0. What we learned from the resources

See the two source-notes files for per-source facts and licences. The facts that shape the design:

- A branch can be checked out in only one worktree; `git worktree remove` refuses dirty trees unless forced; `prune` only
  removes administrative data for missing directories. These are the primitives GIT-002, GIT-003 and GIT-015 rest on.
- Normal rollback is `git revert` (`git revert -m 1` for a merge commit; re-merging a reverted merge needs the revert reverted
  first); `reset --hard` and `restore` losses of uncommitted work are unrecoverable, and history rewriting is a recovery tool,
  not a workflow tool (Pro Git). The reflog keeps committed work 90 days (30 for unreachable entries) by default: the
  recovery runbook's window.
- GitHub Free on a private repository has no protected branches, required reviewers or code owners (Pro adds them;
  organisation rulesets need Team or Enterprise); the department detects availability and keeps the local gates regardless
  (GIT-018). GitHub Flow and trunk-based development both demand short-lived branches (trunk-based: about two days) merged
  through pull requests.
- `gh` is fully scriptable: `pr create --head --base --title --body-file -`, `pr view --json`, `pr checks` (exit 8 while
  checks are pending), `pr merge --squash|--merge|--rebase` with `--match-head-commit <sha>` as the freshness guard; exit code
  4 means authentication is required, the signal for "pause remote operations".
- Conventional Commits defines the grammar (`type(scope)!: description`, footers as git trailers, `BREAKING CHANGE:`) and
  its mapping to SemVer; Release Please derives bumps from exactly that; Keep a Changelog defines the human-readable entry
  format. One release authority per repository (decision 0002).
- Gitleaks scans staged changes and exits 1 on findings; pre-commit runs it (and commit-message checks) as reproducible local
  hooks; actionlint validates workflow files; GitHub Actions security starts from read-only token permissions and treating
  `pull_request_target` and `${{ github.event.* }}` interpolation as trust boundaries.
- GitButler's model is one working directory with several applied branches; its own documentation frames parallel agents as
  sharing that workspace. That is not the isolation our fleet already has with worktrees (decision 0001).

## 1. What the fleet does with git today, and the gaps

| Today (code, 2026-10-07) | Gap against the constitution |
|---|---|
| One worktree per objective on `mix/<objective-id>` (`Sandbox.worktree`), detached worktrees for parallel tasks with patch merge-back | no registry of ownership, no cleanup rules: five stale worktrees on disk |
| Checkpoint commit before every task with `git add -A` | indiscriminate staging (GIT-004, GIT-020): a `.pyc` and a stray `uv.lock` were committed today |
| Branch of `checkpoint before task-...` commits handed to the owner | no Conventional Commits (GIT-005), no squash (GIT-019), no PR, no evidence report in a reviewable place |
| Workers' command allow-list keeps `git` read-only; the harness commits | right boundary, but the harness itself runs unrestricted git |
| No secret scan on commits | GIT-006 |
| `Sandbox.remove` uses `worktree remove --force` | GIT-008/015 |
| Human approval per task; board sign-off per objective | no per-operation approval for remote or destructive actions (GIT-010) |
| Usage limits park work with service reset times | fine; the Git Manager inherits it |

## 2. Mission (from the pack, adapted)

Inputs: approved objectives and tasks with their repository; the worktrees the departments work in; the harness evidence and
the board's verdicts; the repository's policy tier and pre-authorisations.

Outputs: isolated workspaces with a registry; scoped, validated, secret-free Conventional Commits carrying task trailers; a
reviewable PR with the evidence report; check status; approved merges; release proposals (bump, changelog, tag, rollback
notes); cleanup records; audit telemetry.

Not the department's job: product or architecture decisions (the board and the backend/design departments), changing
application code to make a merge green (that is a task for a builder, opened explicitly), overriding quality gates, or
bypassing human approvals.

## 3. Architecture: a deterministic, audited, privileged git service behind a Git Manager role

```
objective / task  ->  Technical Manager + board (as today)
                           |
                 Git Manager role (departments/vcs; a board-seat call, tool-less)
                   proposes INTENT: typed GitTaskRequest (operation, paths, refs, expected base SHA, approval ref)
                           |
                 git_ops/policy.py  verifies: tier, denied commands, path scope, approval proof, freshness, secret scan
                           |
                 git_ops/adapter.py executes exact argv (`git`, `gh`), read -> write -> verify, never a shell string
                           |
                 git_ops/audit.py   one row per operation (idempotent by operation_id), telemetry row, `fleet.py git log`
```

- The LLM never runs git. It fills a typed request; the policy engine either executes it through the adapter or returns
  `blocked`/`needs_review` with the reason and the next action.
- The adapter is the only module allowed to spawn `git`/`gh`; it uses argv lists and the sandbox's clean environment, and
  it refuses anything on the denied list even when asked by the Git Manager.
- The existing `Sandbox` keeps path confinement and the read-only tools; its write operations (`commit_baseline`, `remove`,
  `revert`) move behind the adapter so one code path enforces the rules.
- Durable state: a `git_workspaces` table (worktree, branch, owner task, base SHA, created, last used, integrated?) and a
  `git_operations` table (the audit) in the existing SQLite store; replay reads them first.

Fit with the fleet: the Git Manager is a role like the backend auditor, not a department of workers. It is called by the
Manager loop at four points: workspace creation (replacing the ad-hoc worktree code), after each accepted task (scoped
commit), after sign-off (squash, optional push and PR behind approval), and at cleanup. Releases are a separate objective
type the owner starts.

## 4. Policy, in code

`GIT_CONSTITUTION.md` lists GIT-001..021 with their enforcement points. In code they become:

- `git_ops/policy.py`: `TIERS`, `DENIED` (argv patterns), `allowed_paths(task)`, `require_approval(op)`, `fresh(expected, live)`.
- `git_ops/checks.py`: `validate_commit_message` (Conventional Commits grammar + trailer), `scoped_stage` (explicit paths,
  GIT-020 exclusions, refusal list), `scan_secrets` (gitleaks on the staged diff; fallback to the fleet's own pattern scan when
  gitleaks is absent, recorded as such), `freshness`, `read_checks` (gh).
- `config/policies.yaml` `vcs:` block: `remote_writes: []` (per-repo pre-authorisation), `auto_merge: off`, `protected:
  [main, master]`, `release_tool: per-repo ADR`, `require_task_trailer: true`.

## 5. Risk tiers and approvals

As in `GIT_CONSTITUTION.md`. Approval is per operation id in the existing `approvals` state (`approvals["git:<id>"]`), set
by the owner from the chat (`approve git:<id>`) or the CLI (`fleet.py git approve <id>`), never inherited from a task or
from the board's sign-off. Medium-tier remote writes need the repository listed in `vcs.remote_writes`.

## 6. Phased plan

| Phase | Builds | Done when |
|---|---|---|
| 0 (this package) | policy, architecture, API, ADRs, tests plan | owner approves |
| 1 vertical slice | `git_ops/` adapter + policy + checks + audit; workspace registry; scoped checkpoint commits with Conventional Commit messages and task trailers; gitleaks gate; `fleet.py git status\|log\|prune`; the Manager uses it for worktree creation, per-task commits and cleanup; evidence summary written to the worktree's PR body draft | pack tests 1-5, 8, 12, 13 pass on disposable repos; a real objective ends with a clean conventional branch and no stale worktree |
| 2 PR | `squash_for_pr`, `push_branch`, `open_pr` behind pre-authorisation, `checks`, `freshness`; evidence report as PR body; `gh auth` failure handling | tests 6, 7, 9 pass; a real PR opened from the chat with approval |
| 3 release | `propose_release` (bump + Keep a Changelog entry + migration flag), `release` behind approval, release-tool onboarding per repository (ADR 0002) | tests 10, 11 pass; one tagged release proposal reviewed by the owner |
| deferred | autonomous merges, stacked PRs, GitButler, competing release tools, history rewriting, automatic conflict resolution, AI-chosen SemVer without a declared public API | by owner decision only |

## 7. Tests before trust (pack §E, mapped to our fixtures)

All run against disposable repositories created by `Sandbox.temp()` and `git init`, never the live fleet repository.

1. Two tasks, separate files, separate worktrees: both commits land in order; registry shows two owners; cleanup removes both.
2. Same line edited in two worktrees: `apply_patch --check` fails for the second; the merge path returns `conflict` with both
   sides saved under evidence; no file silently overwritten.
3. Owner's checkout has uncommitted work: the adapter refuses any write there; `inspect` reports it.
4. A patch contains a credential: `scan_secrets` exit 1; `commit` and `push_branch` blocked with file:line and remediation.
5. Commit requested with paths outside the allowed list: `stage` refuses them; `commit` refuses an index that differs.
6. A required test fails: `merge` blocked by evidence regardless of the model's text.
7. Base moves while the PR waits: `freshness` -> `needs_review`; integration evidence must be rerun before `merge`.
8. Model asks for `reset --hard` / force push: not a verb; adapter denied list rejects; audit row written.
9. `gh auth status` fails or CI unavailable: remote operations return `blocked` with the exact fix; local gates still run.
10. Merge succeeds, release fails: two audit rows, two statuses; the proposal stays `proposed`.
11. Migration in the change: `propose_release` flags it; `release` refuses without the assessment.
12. Crash mid-operation: re-running with the same operation id returns the existing commit/PR/tag; nothing duplicated.
13. Claude or Codex rate-limited mid-flow: state in SQLite; operation `blocked` with the reset time; scheduler resumes.

Metrics (telemetry columns on the audit table): conflict-free landing rate, unsafe operations refused, secrets escaped (target
0), time from accepted task to reviewable PR, PR gate pass rate, releases with a rollback plan, stale worktrees, human
approvals requested.

## 8. Exact proposed changes to the repository (nothing applied yet)

New:
- `mix_agents/git_ops/__init__.py`, `adapter.py`, `policy.py`, `checks.py`, `worktrees.py`, `audit.py`
- `mix_agents/departments/vcs/__init__.py`, `roles.yaml`, `prompts.py`, `rubrics/checklists/{commits.md, branches.md,
  pr.md, release.md, security.md}`, `VENDORED.yaml` + `rubrics/vendor/` (vendorable sources only: Conventional Commits and
  SemVer and Keep a Changelog are CC BY; gitleaks/pre-commit/actionlint/Release Please/Changesets/git-cliff/Git Town docs
  under their MIT/Apache licences; GitHub Docs content (CC BY 4.0) and the gh manual (MIT) vendorable; Pro Git (CC BY-NC-SA),
  trunkbaseddevelopment.com (no licence), git man pages (GPL-2.0, kept as notes), GitButler (FSL) and Renovate code (AGPL) ->
  notes only)
- `tests/test_git_ops.py` (the 13 scenarios on temp repos), `tests/test_vcs_department.py`
- `scripts/fleet.py`: `git status|log|prune|approve` subcommands

Modified:
- `mix_agents/tools/sandbox.py`: `commit_baseline`, `remove`, `revert` delegate to `git_ops` (scoped stage, conventional
  checkpoint message `chore(mix): checkpoint before <task>` + trailer, `worktree remove` without `--force`)
- `mix_agents/orchestrator/agents.py`: `_checkpoint_before_task` -> `git_ops.commit` with the task's changed files only
- `mix_agents/agents/manager.py`: workspace creation and cleanup through `git_ops.worktrees`; after sign-off, `squash_for_pr`
  + evidence report; `summary["git"]` with branch, commits, PR url or next action
- `config/policies.yaml`: `vcs:` block; `config/capabilities.yaml`: no change (the Git Manager is a board-seat call)
- `docs/USAGE.md`, `docs/ARCHITECTURE.md` decision log, guide

Dependencies (checked 2026-10-07, source-notes-safety.md): git 2.51.0 and gh 2.96.0 present, gh logged in; `gitleaks`,
`pre-commit` and `actionlint` are NOT installed (Homebrew has 8.30.1, 4.6.2, 1.7.12). Phase 1 needs `brew install gitleaks`;
until then `scan_secrets` falls back to the fleet's own pattern scan and records `scanner: fallback` (fail-closed on the
patterns it knows, honest about what it cannot see). `pre-commit` and `actionlint` are phase 2 (hooks installed into the
repositories the fleet builds, workflow linting when a repository has `.github/workflows`).

Two local facts the design must respect: the gh token carries the broad `repo` scope (GIT-013 asks for the minimum; for phase 2
the proposal is a fine-grained token per repository, contents + pull-requests write only, stored in `.env` and never passed to
a worker); and `git config --global init.defaultBranch` is unset, so new repositories default to `master` (the ledger trial
repo does), which is why `vcs.protected` lists both `main` and `master` and the adapter reads the real default branch from
`refs/remotes/origin/HEAD` or `gh repo view --json defaultBranchRef` instead of assuming.

## 9. Open questions for the owner

1. Approve the constitution as written, including our additions GIT-019..021?
2. Phase 1 scope as above, or add `push_branch` + `open_pr` to the slice right away (behind the pre-authorisation)?
3. Which repositories, if any, are pre-authorised for medium-tier remote writes at the start? (Suggest: none; approve per PR
   until the department has a week of audit rows.)
4. Default release tool for your GitHub-hosted repositories: Release Please as proposed?
5. Should the Git Manager also take over the fleet's own repository (`mix-agents`), or only the projects it builds? (Suggest:
   projects only in phase 1.)

## 10. Status

2026-10-07 20:30: owner approved all five questions (constitution incl. GIT-019..021; phase 1 = local slice; no repositories
pre-authorised for remote writes in week 1; Release Please as the default; projects only, not the fleet's own repo). Phase 1
built: `mix_agents/git_ops/` (policy, adapter, checks, audit, worktrees), the Manager registers worktrees, checkpoints and
commits accepted tasks as Conventional Commits with trailers behind the gitleaks gate, writes the PR body draft; `fleet.py git
status|log|prune`; vcs department pack with the Git Manager role and checklists; 13 tests on disposable repos (pack tests 1-5,
8, 12, 13). `fleet.py git status` adopted the 7 pre-registry worktrees; none is removable yet (unmerged), as GIT-015 requires.
Next: phase 2 (squash for PR, push and PR behind pre-authorisation, checks, freshness) after a week of audit rows.
