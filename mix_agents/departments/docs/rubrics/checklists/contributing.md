## Contribution standards checklist (distilled from GitHub Docs "Setting up your project for healthy contributions" (github/docs @ 7b807926, CC BY 4.0) and the Write the Docs docs-as-code notes; fleet rules marked [fleet])

Community health files (GitHub reads them from the repository root, `docs/` or `.github/`; an organisation-level `.github` repository supplies defaults when a repository has none)
- MUST have `CONTRIBUTING.md` (GitHub links it when someone opens an issue or pull request): how to set up (link the onboarding guide), how to propose a change (issue first or PR directly), branch and commit conventions [fleet: Conventional Commits with the Task-ID trailer, see the vcs department], how to run tests and linters, review expectations and turnaround, how a PR gets merged (who approves, which checks must be green).
- MUST have `LICENSE` at the root in a form GitHub detects (a standard OSI text) so the community profile and dependents see the licence; a repository without a licence is "all rights reserved".
- SHOULD have `CODE_OF_CONDUCT.md` (adopt a standard one such as the Contributor Covenant; name the enforcement contact), `SECURITY.md` (how to report a vulnerability privately, what to expect and when), and `SUPPORT.md` (where to ask questions); MAY have `ACCESSIBILITY.md` describing accessibility goals, known barriers and the reporting process.
- SHOULD use issue templates / issue forms and a pull request template so reports arrive with the fields maintainers need (steps to reproduce, expected vs actual, versions; for PRs: what changed, why, how it was tested, linked issue); SHOULD label starter work (`good first issue`, `help wanted`) and say what each label means.

Review expectations
- MUST say what a reviewable PR contains: small scope, passing checks, tests for new behaviour, updated docs in the same PR (docs-as-code), a description that a reviewer can verify from.
- MUST say who reviews what (CODEOWNERS for sensitive paths) and how disagreements are settled; SHOULD give a response-time expectation and say that silence is not approval.
- MUST state that generated files, secrets and large binaries are not accepted in PRs, and what to do instead.

Keeping it true
- MUST update CONTRIBUTING when the workflow changes (new check, new branch rule, new command); the docs auditor treats a described workflow that the repository does not actually enforce as MATERIAL [fleet].
- SHOULD keep CONTRIBUTING short and link to the detailed how-to pages rather than duplicating them (one fact in one place).
