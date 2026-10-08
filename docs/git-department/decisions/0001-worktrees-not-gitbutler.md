# 0001. Native git worktrees per task, not GitButler virtual branches or Git Town

- Status: proposed (2026-10-07), for the owner's decision
- Deciders: owner; drafted by the fleet's architect session
- Sources: git-worktree documentation; GitButler README and the parallel-agents doc; Git Town README (see source-notes-safety.md)

## Context and Problem Statement

Several agents work on one repository at the same time (parallel waves, the Codex builder, the design and backend
departments). Each needs its own files, index and HEAD so one agent's half-finished edit cannot break another's test run, and
the owner's checkout must never be touched. The fleet already uses native worktrees (`Sandbox.worktree`, `Sandbox.fork`).
GitButler's virtual branches put several branches in ONE working directory; Git Town automates branch workflows on top of git.

## Decision Drivers

- Hard isolation: separate filesystem state per task, so tests, caches and generated files do not interfere.
- Deterministic tooling the policy engine can reason about (plain `git` commands, inspectable refs).
- No new daemon or GUI; works headless on the Mac and in CI.
- Recovery: standard reflog and refs; no proprietary state to rebuild.
- Licence and maintenance risk of a third-party layer.

## Considered Options

1. Native git worktrees, one per task (status quo, formalised with a registry and cleanup rules).
2. GitButler virtual branches ("lanes" in one working directory) with its `but` CLI.
3. Git Town for branch lifecycle (sync, propose, ship, stacked changes) on top of native branches.

## Decision Outcome

Chosen option: **native git worktrees per task**, because they give real filesystem isolation (separate working tree,
index and HEAD; git itself enforces that a branch is checked out in at most one worktree), need no extra software, are
already proven in this fleet, and every state they create is ordinary git state the recovery runbook can read.

### Consequences

- Good: parallel agents cannot see each other's uncommitted files; a crashed task leaves a worktree we can inspect and
  prune; `worktree list --porcelain` is the inventory.
- Good: no additional licence (GitButler is FSL-1.1 with a delayed MIT conversion; Git Town is MIT but adds a dependency).
- Bad: disk usage per worktree (acceptable; `cleanup` with preconditions keeps it bounded; five stale worktrees exist today
  precisely because cleanup rules were missing).
- Bad: no shared-workspace convenience for an agent that wants to see several branches at once; not a need we have.
- Revisit if: we need stacked PRs at scale (Git Town's `append`/`sync` would be the candidate, as a tool under the same
  policy engine, not a replacement for it).

## Pros and Cons of the Options

- Worktrees: + isolation, + zero dependencies, + inspectable; − disk, − per-worktree setup time (seconds).
- GitButler: + lanes and visual organisation; − one shared filesystem and runtime (its own docs frame parallel agents as
  sharing the workspace), − a daemon/GUI model, − FSL licence; not isolation in the sense GIT-002/003 require.
- Git Town: + stacked-change ergonomics, + MIT; − another layer issuing git commands the policy engine must still vet, − adds
  nothing for v1's single-branch-per-task flow.
