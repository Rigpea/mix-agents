## Release and versioning checklist (distilled from SemVer 2.0.0 (CC BY 3.0), Conventional Commits 1.0.0 (CC BY 3.0), Keep a Changelog 1.1.0 (MIT), Release Please README (Apache-2.0), Changesets README (MIT), git-cliff docs (MIT/Apache-2.0), decision 0002, GIT_CONSTITUTION GIT-011 / GIT-016; facts in source-notes-core.md §7-§12)

One release authority per repository (decision 0002)
- Each repository MUST name its release tool once, in `docs/adr/` at onboarding, and MUST NOT add a second one: Release Please (default for a GitHub-hosted single-product repository), Changesets (independently versioned JS/TS packages in one repository), git-cliff (changelog-only, no releases), or none (local proposal + manual tag by the owner).
- Release Please requirements the repository MUST meet before it is chosen: squash-merged Conventional Commits on the default branch; `release-please-config.json` + `.release-please-manifest.json` (manifest mode) or the action's `release-type`; a token with `contents: write` and `pull-requests: write` (and a PAT/App token if downstream CI must run on the release PR).
- `propose_release` MUST compute the bump and the changelog entry independently from the merged commits and MUST agree with the tool's output; a disagreement is `needs_review`, never auto-resolved.

The bump comes from commit types only (SemVer rules 6-8; Conventional Commits mapping)
- PATCH when every commit since the last tag is `fix` (or non-bumping types); MINOR when any `feat`; MAJOR when any commit has `!` or a `BREAKING CHANGE:` footer. No model picks a number.
- 0.y.z (SemVer rule 4): anything may change; Release Please's `bump-minor-pre-major` / `bump-patch-for-minor-pre-major` decide how breaking and feature commits bump before 1.0; the proposal MUST state which applies.
- MUST NOT propose 1.0.0 (SemVer rule 5: "defines the public API") unless the owner has declared the public API in writing (an ADR or README section); SemVer rule 1 requires a declared public API for versioning to mean anything.
- A released version's contents MUST NOT be modified (rule 3): a bad release gets a new PATCH (or a yanked entry), never a re-tag. Pre-release identifiers (`1.2.0-rc.1`) and build metadata (`+<sha>`) follow rules 9-10.

Changelog entry (Keep a Changelog 1.1.0)
- File `CHANGELOG.md`; latest version first; an `## [Unreleased]` section at the top; version headings `## [1.2.0] - 2026-10-07` with ISO 8601 dates; version headings linkable to the compare URL.
- Changes grouped under exactly these headings, in this order, only those that apply: `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`.
- Entries are written for humans from the commits' descriptions and bodies, deduplicated and rephrased where needed; "Using commit log diffs as changelogs is a bad idea" [KaC]: MUST NOT paste `git log`.
- `feat` -> Added or Changed; `fix` -> Fixed; `BREAKING CHANGE` -> noted in Changed/Removed with migration guidance; security fixes -> Security; deprecations announced before removal.
- A pulled release is marked `## [x.y.z] - YYYY-MM-DD [YANKED]` with the reason; it is never deleted from the file.

Tags and releases are separate from commits (GIT-011; high tier)
- `propose_release` (read-only) produces: `since_tag`, the bump with the commits that caused it, the changelog entry, `migrations_touched`, `rollback_plan_required`, the tool's own output (release PR url or `cliff --bumped-version`).
- `release` applies an approved proposal only: `approval_proof` for THIS proposal id; the tag is annotated (`git tag -a vX.Y.Z -m "<changelog heading>" ` with `Mix-Operation:` in the message), created from the merge commit on the default branch, pushed once; a tag that already exists is returned, never moved (tag rulesets / restrict updates where available).
- Release Please: the human approves by merging the release PR; the fleet never merges it on its own.
- Version strings in files (`pyproject.toml`, `package.json`, `__version__`) are changed only by the release tool or the approved `release` operation, never by a builder task.

Merge is not deploy (GIT-016)
- A merged PR changes the default branch; it deploys nothing. Release notes and PR bodies MUST say so when a deploy step exists.
- `migrations_touched` is set when the change adds or alters a migration (`alembic/versions/`, `migrations/`, `*.sql`) or a destructive schema change; then the proposal MUST contain a forward/rollback assessment (expand/contract steps, data backfill, how to roll back without data loss) before `release` is allowed.
- A failed release after a successful merge is two audit rows with two statuses; the proposal stays `proposed` and the merge stays `success` (test E10).
