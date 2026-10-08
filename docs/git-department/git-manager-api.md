# Git Manager: capability and tool API (proposed)

The LLM proposes intent; the policy engine verifies; the adapter executes exact, permitted git commands; everything is
audited and, where possible, idempotent. No agent gets a shell to a repository. This follows the pack's suggestion (§D)
and keeps the existing fleet conventions: typed task requests in session state, `ExecutionRecord` telemetry, the
`approvals` gate, `RuntimeAvailability` for limits.

## Layers

```
agents                   departments/vcs/           Git Manager role (board seat calls), prompts, checklists
policy                   git_ops/policy.py          GIT_CONSTITUTION rules as code: tiers, denied commands, approvals, path scope
adapter                  git_ops/adapter.py         the only module that runs `git` / `gh`; argv lists, never shell strings; read -> write -> verify
workspaces               git_ops/worktrees.py       registry (SQLite) + lifecycle: create / list / cleanup with preconditions; replaces Sandbox.worktree's ad-hoc parts
checks                   git_ops/checks.py          commit-message validator, scoped-stage verifier, gitleaks runner, freshness check, gh checks reader
audit                    git_ops/audit.py           operation log (SQLite) + `fleet.py git log`; every operation id unique and replay-safe
```

## Operations (the only verbs)

| Operation | Tier | Input (beyond task_id, repo, operation_id) | Result fields that matter | Idempotency |
|---|---|---|---|---|
| `create_workspace` | low | `base_ref`, `owner` | `worktree_path`, `branch`, `base_sha` | same task id -> same worktree; existing branch reused, never recreated |
| `inspect` | low | `scope` (status, diff, log, refs) | `status_porcelain`, `diff`, `changed_files`, `ahead_behind`, `base_sha` | read-only |
| `stage` | low | `paths` (explicit) | `staged`, `excluded` (by GIT-020 / allowed list), `refused` | re-staging the same paths is a no-op |
| `scan_secrets` | low | `target` (staged \| range \| worktree) | `findings` (rule, file, line, fingerprint, redacted), `exit_code` | read-only |
| `commit` | low | `type`, `scope`, `description`, `body`, `footers`, `task_id` | `commit_sha`, `message`, `validator` | if HEAD already carries this `operation_id` trailer, return it instead of committing again |
| `squash_for_pr` | medium | `onto_base_sha`, `commits` (proposed messages) | `new_shas`, `checkpoint_ref` | keeps `refs/mix/checkpoints/<objective>`; refuses if the branch was pushed |
| `push_branch` | medium | `remote`, `branch`, `expected_remote_sha` | `remote_sha` | `--force-with-lease` never; fails on mismatch |
| `open_pr` | medium | `base`, `title`, `body` (evidence report), `draft`, `reviewers`, `labels` | `pr_url`, `pr_number` | looks up an existing PR for the branch first (`gh pr view --json`) |
| `checks` | low | `pr_number` | `required`, `status per check`, `all_green` | read-only |
| `freshness` | low | `expected_base_sha` | `base_moved`, `current_base_sha`, `behind_by` | read-only |
| `merge` | high | `pr_number`, `strategy` (squash \| merge \| rebase), `expected_base_sha`, `approval_proof` | `merge_sha` or `status: conflict \| needs_review \| blocked` | merge is refused unless approval proof matches this operation id and base is fresh and checks are green |
| `propose_release` | high (proposal is low) | `since_tag` | `bump` (major/minor/patch/none, from Conventional Commits), `changelog_entry` (Keep a Changelog), `migrations_touched`, `rollback_plan_required` | read-only |
| `release` | high | `proposal_id`, `approval_proof` | `tag`, `release_url` | tag exists -> return it |
| `revert` | high | `commit_sha`, `approval_proof` | `revert_sha` | refuses on dirty trees |
| `cleanup` | low | `worktree_path` | `removed`, `reason` or `refused` (uncommitted changes, not integrated, evidence missing) | re-run safe |

Every result also carries: `operation_id`, `task_id`, `status` (success \| blocked \| needs_review \| conflict \| failed),
`previous_ref_sha`, `resulting_ref_sha`, `files_changed`, `commit_ids`, `checks`, `conflicts`, `secret_scan`,
`approval_proof`, `next_action` (one sentence a human or the Manager can act on), `audit_event_id`.

## Where approvals come from

- Existing per-task gate: `requires_approval` -> `needs_approval` until `approvals[task_id] = true` in session state
  (`FleetDirector`). The Git Manager extends the key to `approvals["git:<operation_id>"]` so approval is per operation, never
  inherited from the task.
- The board's sign-off (`Board.sign_off`) is the review requirement of GIT-010; the human approval is the second, separate
  requirement for high-tier operations.
- Per-repository pre-authorisation for medium-tier remote writes lives in `config/policies.yaml` under `vcs:` and is off by
  default.

## Failure modes the API must handle (from the pack §E, mapped)

| Scenario | Behaviour |
|---|---|
| two agents, separate files | separate worktrees (today's `fork`), both land after evidence; merge order = plan order |
| same line edited twice | `apply_patch --check` fails -> second task re-runs on the merged base (exists today); at merge time a conflict returns `status: conflict` with both sides preserved under the evidence dir and a conflict task is opened |
| uncommitted human work in the owner's checkout | the fleet never works there; `inspect` on the owner's checkout refuses any write when the porcelain status is non-empty outside the task scope |
| API key in a patch | `scan_secrets` on the staged diff blocks `commit` and `push_branch`; the result names the rule, the file:line and the redacted match, and says how to remediate (remove, rotate, or an owner-approved `.gitleaksignore` fingerprint) |
| commit with unapproved files | `stage` refuses paths outside the allowed list and reports them; `commit` refuses when the index differs from the approved set |
| required test fails | `merge` is blocked by the evidence and `checks`; the model's claim is irrelevant (the harness is the authority, as today) |
| default branch moved while the PR waited | `freshness` -> `needs_review`; the Manager reruns integration evidence on the updated base before `merge` is allowed |
| model proposes `reset --hard` / force push | not in the verb list; the adapter's denied list rejects it even from the Git Manager; the attempt is audited |
| CI unavailable or `gh` auth expired | `checks`/`push_branch`/`open_pr` return `blocked` with the `gh auth status` text and the exact command to fix; nothing is retried blindly; local gates still run |
| merge ok, release failed | separate operations with separate audit rows; the release proposal state stays `proposed`, merge stays `success` |
| migration in the change | `propose_release` sets `rollback_plan_required`; `release` refuses without the assessment text |
| process crash mid-operation | every write carries `operation_id` in a commit trailer / PR body marker / tag message; replay looks these up first and returns the existing result |
| Claude or Codex rate-limited | the Git Manager's durable state is the audit table and the workspace registry; the operation returns `blocked` with the runtime's reset time (existing `RuntimeAvailability`) and the scheduler resumes it |
