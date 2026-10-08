# Pro Git, 2nd edition (Chacon & Straub) — read, not vendored

- URL: https://git-scm.com/book/en/v2 (read 2026-10-07; chapters 3 Branching, 7.7 Reset Demystified, 10.7 Maintenance and Data Recovery, 7.1 Revision Selection).
- Licence as stated on the book page: "All content is licensed under the Creative Commons Attribution Non Commercial Share Alike 3.0
  license." NonCommercial and ShareAlike terms: the text is not copied into this repository. What follows is a summary in our own words.

Summary (our words):
1. Three trees: HEAD (last commit), the index (next commit), the working directory. `reset --soft` moves HEAD; `--mixed` (default)
   also resets the index; `--hard` also overwrites the working directory and is the only form that destroys uncommitted work.
2. Anything that was committed can be found again through the reflog (`git reflog`, `git log -g`); reflog entries for reachable
   commits are kept 90 days by default and unreachable ones 30 days (`gc.reflogExpire`, `gc.reflogExpireUnreachable`). Uncommitted
   work discarded by `reset --hard` or `checkout -- <file>` has no reflog and is lost.
3. `git fsck --lost-found` lists dangling commits and blobs when the reflog is gone.
4. Rolling back shared history is done with `git revert <sha>`, which adds a new commit; for a merge commit `git revert -m 1 <sha>`
   keeps the first parent's side. Re-merging a branch whose merge was reverted requires reverting the revert first, because the
   merge base already contains the branch's changes.
5. The golden rule of rebasing: never rebase commits that exist outside your repository and that others may have based work on;
   rebase is for local clean-up before sharing, merge for integrating shared history.
6. Branches are cheap pointers; a fast-forward merge moves the pointer, a three-way merge creates a merge commit; conflicts are
   marked in the file and recorded in the index until resolved and committed.
7. A worktree is an extra working directory attached to the same repository; each has its own HEAD and index, so branches can be
   worked on side by side without stashing.
8. Revision selection the adapter relies on: `<ref>^`, `<ref>~n`, `A..B` (reachable from B not A), `A...B` (symmetric difference,
   used by `git log --left-right` and by `diff` to compare against the merge base).
