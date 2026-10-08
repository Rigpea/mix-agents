# GitButler and its parallel-agents guidance — read, not vendored

- URLs: https://github.com/gitbutlerapp/gitbutler ; https://github.com/gitbutlerapp/gitbutler-docs/blob/main/content/docs/ai-agents/parallel-agents.mdx (read 2026-10-07).
- Licence: "Functional Source License, Version 1.1, MIT Future License" (FSL-1.1-MIT), licensor GitButler Inc. Source-available with
  a Competing-Use restriction; each release converts to MIT two years after it is made available. Not vendored.

Summary (our words):
1. GitButler's model is "virtual branches": several branches applied at once in ONE working directory, with the tool routing
   hunks and commits to the branch ("lane") they belong to.
2. Its parallel-agents document describes multiple agents working in the same worktree, each agent's commits being organised onto
   the branch for its session; routing changes to the right branch is the agent's job.
3. The document itself states that parallel GitButler branches are not runtime isolation: the agents share the filesystem and
   whatever runs in it (tests, servers, caches).
4. A CLI (`but`) exists alongside the desktop application; the state lives in the repository's `.git` plus GitButler metadata.
5. Why it is not our choice (decision 0001): the fleet needs separate filesystem state per task so one agent's half-finished edit
   cannot break another's test run; native worktrees give that with plain git; GitButler's convenience targets a different
   problem (one human juggling several branches).
