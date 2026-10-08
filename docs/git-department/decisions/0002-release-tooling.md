# 0002. Release tooling: one source of truth per repository, Release Please as the default

- Status: proposed (2026-10-07), for the owner's decision
- Deciders: owner; drafted by the fleet's architect session
- Sources: Release Please README, Changesets README, git-cliff README, Conventional Commits 1.0.0, SemVer 2.0.0, Keep a
  Changelog 1.1.0 (see source-notes-core.md)

## Context and Problem Statement

The department must turn merged Conventional Commits into versions, changelog entries and tags without inventing version
numbers, and without three competing tools each claiming to own the release. Repositories differ: a single Python service,
a JS/TS monorepo with independently versioned packages, a repository that only wants a changelog.

## Decision Drivers

- One authority per repository for "what is the next version" and "what goes in the changelog".
- Versions derived from commit types (fix -> PATCH, feat -> MINOR, `!`/BREAKING CHANGE -> MAJOR), never from a model's guess.
- Human review before the first release and before every tag (GIT-010/011).
- Works with GitHub-hosted repositories through `gh`; degrades to a local proposal when the host features are unavailable.

## Considered Options

1. Release Please (release PR + CHANGELOG + tag from Conventional Commits; config + manifest files; GitHub Action).
2. Changesets (`.changeset/*.md` intent files; `version` and `publish` commands; built for multi-package JS/TS).
3. git-cliff (changelog generation from commits with `cliff.toml`; optional `--bump`).
4. Our own `propose_release` only (compute the bump and a Keep-a-Changelog entry; no third-party tool).

## Decision Outcome

Chosen option: **select one per repository at onboarding, with Release Please as the default for a GitHub-hosted
single-product repository**; Changesets only when the repository holds independently versioned JS/TS packages; git-cliff only
for changelog-only repositories without releases. In every case the fleet's `propose_release` computes the same bump
independently from the commits and the proposal must agree with the tool's output before a human approves the release.

### Consequences

- Good: the next version is a function of the merged commit types, auditable from `git log`; the changelog is human-centred
  (Keep a Changelog sections), not a raw log dump.
- Good: Release Please's release PR is itself a review checkpoint; the human approves by merging it.
- Bad: Release Please needs squash-merged Conventional Commits and a token with contents + pull-requests write; where the
  account or repository cannot grant that, the department falls back to the local proposal and a manual tag by the owner.
- Bad: three tools remain in the knowledge base; the onboarding step must record the choice in the repository's
  `docs/adr/` so no second tool is ever added.
- Pre-1.0 repositories: SemVer's 0.y.z rule applies (anything may change); the department must not declare 1.0 without an
  explicit public-API statement from the owner.
