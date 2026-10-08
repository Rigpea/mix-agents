# git-worktree manual page — read, not vendored

- URL: https://git-scm.com/docs/git-worktree (installed: git 2.51.0, `man git-worktree`, read 2026-10-07).
- Licence: part of Git's Documentation tree, GPL-2.0 (git/git COPYING). Copying is permitted with the licence; the department
  needs only the rules, summarised here in our own words.

Summary (our words):
1. Subcommands: `add`, `list`, `lock`, `move`, `prune`, `remove`, `repair`, `unlock`. `add <path> [<commit-ish>]` creates a linked
   worktree; `-b <branch>` creates the branch there; `--detach` checks out a detached HEAD; `--lock` locks it at creation;
   `--force` allows checking out a branch already checked out elsewhere or re-adding over a missing path.
2. A branch may be checked out in only ONE worktree at a time; `add` refuses otherwise unless `--force` is given. This is the rule
   behind "one task -> one branch -> one worktree".
3. A linked worktree holds a `.git` FILE (not a directory) pointing at `<main>/.git/worktrees/<id>`; the main repository tracks all
   worktrees under `.git/worktrees/`.
4. `remove <path>` deletes a clean worktree only; it refuses one with uncommitted changes, untracked files or a lock unless
   `--force` is passed (twice to remove a locked one). Our policy: never `--force`; refuse and report.
5. `prune` removes the administrative data of worktrees whose directories no longer exist; it does not delete directories.
   `gc.worktreePruneExpire` (default 3 months) governs automatic pruning of stale entries by `git gc`.
6. `list [--porcelain] [-v]` is the inventory (path, HEAD, branch, locked/prunable markers): the registry's source of truth.
7. `lock [--reason]` protects a worktree on removable media or in use by a long job from pruning; `unlock` reverses it.
8. `move` relocates a worktree; `repair` fixes the links after a worktree or the main repository was moved by other means.
