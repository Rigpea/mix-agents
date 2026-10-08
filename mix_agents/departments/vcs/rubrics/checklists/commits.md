## Commit checklist (distilled from Conventional Commits 1.0.0 (CC BY 3.0), SemVer 2.0.0 (CC BY 3.0), Pro Git ch. 7 "Reset Demystified" (notes only), GIT_CONSTITUTION GIT-004 / GIT-005 / GIT-019 / GIT-020 / GIT-021; facts in docs/git-department/source-notes-core.md §7-8)

Message grammar (Conventional Commits 1.0.0; every rule is checkable by the validator with no model)
- MUST be `<type>[(<scope>)][!]: <description>`, then an optional body after ONE blank line, then optional footers after ONE blank line. The type is a noun; the colon and space are literal [CC §1-§3].
- MUST use `feat` for a new feature and `fix` for a bug fix [CC §2-§3]. Fleet types (decided 2026-10-07): `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`, `ci`, `perf`, `revert`. Any other type is rejected [CC FAQ: teams define their types].
- Scope is optional, a noun in parentheses naming the module (`feat(api): ...`, `fix(importers): ...`); MUST NOT contain spaces or commas [CC §4].
- Description: imperative mood ("add", not "added"/"adds"), no trailing period, <= 72 characters including the prefix; MUST follow the colon and space [CC §5].
- Body: free form, wrapped at 72 columns, says WHY not WHAT (the diff shows what) [CC §6-§7].
- Footers are git trailers: `Token: value` or `Token #value`; tokens use `-` instead of spaces (`Reviewed-by`), except `BREAKING CHANGE` [CC §8-§10].
- A breaking change MUST carry either `!` before the colon or a `BREAKING CHANGE: <description>` footer (upper case, the one footer token that keeps its space); `BREAKING-CHANGE` is a synonym [CC §11-§16].
- Fleet trailers (GIT-005, GIT-014; required unless noted): `Task-ID: <task-id>`; `Objective: <objective-id>`; `Mix-Operation: <operation-id>` (the idempotency key: a commit carrying an operation id is never re-created, GIT-021 / API "commit"). Optional: `Co-authored-by:`, `Reviewed-by: board`.
- Checkpoint commits (internal, GIT-019): `chore(mix): checkpoint before <task-id>` with the three trailers; they are squashed into real conventional commits before any PR and preserved under `refs/mix/checkpoints/<objective-id>`.

SemVer mapping (what the message promises the release tool) [CC "How does this relate to SemVer"; SemVer rules 6-8]
- `fix` -> PATCH; `feat` -> MINOR; `!` or `BREAKING CHANGE:` on ANY type -> MAJOR; every other type -> no bump.
- MUST NOT mark a change breaking unless it changes the declared public API or a compatibility contract; MUST NOT hide a breaking change behind `refactor` or `chore` to avoid a MAJOR bump.
- Pre-1.0 repositories (0.y.z): the mapping still applies to the proposal; the release tool's pre-major options decide the actual bump (release.md).

Scoped staging (GIT-004, GIT-020): what may be in the commit
- MUST stage explicit paths from the task's changed-files list; `git add -A`, `git add .`, `git add -u` are denied commands in the adapter.
- MUST NOT stage: `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.venv/`, `node_modules/`, `dist/`, `build/`, `.DS_Store`, `_dispute/`, `_contract/`, `_backend_check*`, screenshots and audit evidence (`design/audits/`, `design/shots/`), `.env` and anything matching the secret-name deny list, and lockfiles (`uv.lock`, `package-lock.json`, `poetry.lock`, `yarn.lock`) the repository does not already track (`git ls-files <lock>` empty -> excluded, reported).
- MUST stage only paths inside the task's allowed list when the task has one (test_writing tasks: `tests/` only); refused paths are reported, never silently dropped.
- MUST compare `git diff --cached --name-only` with the approved set before committing; any difference aborts the commit (GIT-021 verify step).
- MUST NOT commit on a tree the service does not own, and MUST NOT commit when `git status --porcelain` shows paths the task never touched that are now staged.

One logical change per commit
- A commit SHOULD be revertable alone: one feature or one fix with its tests; tests for a change go in the same commit as the change unless the plan made them a separate task.
- A commit MUST NOT mix a formatting sweep with a behaviour change, or two unrelated fixes; split them (two conventional commits) rather than one `chore: misc`.
- `revert` commits: `revert: <original description>` with body `This reverts commit <sha>.` and the original `Task-ID` trailer; merges are reverted with `-m 1` (GIT-012).

What a bad message looks like (reject, say why)
- `update stuff`, `WIP`, `fix` (no description), `Fixed the bug.` (past tense, no type), `feat: Added new endpoint for payments and also fixed tests and formatting` (three changes, past tense, > 72 chars), `feat(api) add x` (missing colon), `FEAT: x` (type must be lower case in the fleet), a message with `Task-ID` missing, a body on the line right after the description (no blank line), `BREAKING CHANGE` in the body text instead of a footer.
