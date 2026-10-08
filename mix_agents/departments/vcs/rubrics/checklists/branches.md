## Branch and worktree checklist (distilled from the git-worktree manual (GPL-2.0, notes), Pro Git ch. 3 / ch. 10 (CC BY-NC-SA, notes), GitHub Flow (CC BY 4.0), trunkbaseddevelopment.com (notes), GIT_CONSTITUTION GIT-002 / GIT-003 / GIT-008 / GIT-012 / GIT-015 / GIT-017; facts in source-notes-core.md §1-§4)

One task, one worktree, one branch (GIT-002)
- MUST give every objective its own linked worktree on branch `mix/<objective-id>` under `state/local/worktrees/<objective-id>`; parallel tasks inside it get detached worktrees whose changes return as patches (`Sandbox.fork` / `patch` / `apply_patch`).
- A branch can be checked out in only one worktree: `git worktree add` refuses otherwise and the adapter MUST NOT pass `--force` to `add` [git-worktree]. If the branch exists from an earlier run, reuse it (`worktree add <path> <branch>`); never recreate it.
- MUST record every worktree in the registry (path, branch, base SHA, owner task, created, last used, integrated?) before any work starts in it; a worktree not in the registry is not owned by the fleet and is never written to (GIT-003).
- MUST create new repositories and worktrees with an explicit default branch (`git init -b main`; read the real default with `gh repo view --json defaultBranchRef` or `refs/remotes/origin/HEAD`); never assume `main` (this Mac has no `init.defaultBranch`, new repos default to `master`).

Never the owner's checkout, never another agent's tree (GIT-003)
- MUST NOT run any write (`add`, `commit`, `checkout`, `reset`, `clean`, `stash`, `restore`) in the owner's checkout; the fleet works only in its worktrees.
- `inspect` on the owner's checkout MUST report `git status --porcelain` and refuse writes while it is non-empty outside the task scope; uncommitted human work is never staged, stashed or deleted.
- MUST NOT write into a worktree whose registry owner is another task; cross-task changes travel as patches and are applied only after `git apply --check` passes.

Short-lived branches (GitHub Flow; trunk-based)
- A task branch SHOULD be merged or closed within two days; the lifecycle manager reports branches older than two days as stale [TBD "short-lived feature branches"]. One developer (one task) per branch.
- Branch names are short and descriptive; the fleet's are `mix/<objective-id>` so the audit can join them to objectives; descriptive names go in the PR title and the squashed commit (GitHub Flow).
- MUST delete the task branch after its PR merges (GitHub Flow step 6), through the `cleanup` operation only.

Base freshness before merge (GIT-017)
- Every merge request carries `expected_base_sha`; MUST compare it with the live base (`git rev-parse <base>` / `gh pr view --json baseRefOid`) before merging.
- If the base moved: MUST merge or rebase the base into the task branch in the task's worktree, rerun the integration evidence, then merge; the operation returns `needs_review` with the new SHA until that happens.
- `gh pr merge --match-head-commit <head-sha>` MUST be passed so the host refuses a merge if the head moved meanwhile.
- Rebase only commits that were never pushed (Pro Git: "never rebase anything that you've pushed"); a pushed task branch is updated by merging the base in, not by rebasing.

Forbidden on shared or unowned trees (GIT-008)
- The adapter's denied list rejects, from anyone including the Git Manager: `push --force` / `-f` / `--force-with-lease` to protected refs; `reset --hard` outside an owned worktree; `clean -fdx` / `clean -fd`; `branch -D` of an unowned branch; `filter-branch`, `filter-repo`; `rebase` of pushed history; `worktree remove --force` / `prune` with `--force`; `checkout --` / `restore` on paths outside the task scope.
- Pro Git: `reset --hard` and `restore` discard uncommitted work irrecoverably; everything committed is recoverable from the reflog for 90 days (30 for unreachable entries). Therefore: MUST commit (checkpoint) before any step that could lose work.

Worktree lifecycle and cleanup (GIT-015)
- `cleanup` MUST verify all of: evidence recorded for every task of the objective; the branch is integrated (merged, or its PR is open); `git status --porcelain` is empty in the worktree; the registry owner is this objective. Any failure -> `refused` with the reason; nothing removed.
- MUST use `git worktree remove <path>` without `-f`; git refuses unclean worktrees by default and that refusal is the gate, not an error to work around.
- `git worktree prune` only removes administrative data for directories that are already gone (also automatic after `gc.worktreePruneExpire`, 3 months); `git worktree list --porcelain -z` is the inventory the registry is reconciled against.
- A worktree abandoned by a crash is inspected first (`inspect`), its uncommitted changes checkpointed, and only then considered for cleanup; today's five stale worktrees under `state/local/worktrees/` go through exactly this path.

Recovery (GIT-012)
- Normal rollback of shared history is `git revert <sha>` (`-m 1` for a merge commit: keeps the branch merged into, undoes the merged side); a reverted merge cannot be re-merged until the revert is itself reverted (`git revert <revert-sha>`) [Pro Git].
- Lost commits: `git reflog` / `git log -g`, then `git branch recover-<task> <sha>`; without a reflog, `git fsck --full` lists dangling commits [Pro Git]. `git merge --abort` restores the pre-merge state after a conflict.
- History rewriting (`filter-branch`, amend of pushed commits, force push) is never a rollback tool; it is an owner-run runbook with its own approval.
