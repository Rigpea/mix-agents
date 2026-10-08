## User stories checklist (distilled from Atlassian's user-story guide (notes), GOV.UK user needs (OGL v3.0), GitHub Issues docs (CC BY 4.0))

- Format: `As a [persona], I want [goal], so that [reason].` One persona, one goal, one reason; the story states the end goal, not the implementation.
- INVEST: each story MUST be Independent (no hidden ordering), Negotiable (details can change), Valuable (names who benefits), Estimable (a builder can size it), Small (one task for one builder; otherwise it is an epic to split), Testable (acceptance criteria exist).
- Acceptance criteria MUST be written before work starts as Given / When / Then scenarios; MUST cover the happy path, at least one error path and, where relevant, an authorisation or permission path; each MUST map to a test or evidence record the harness can produce.
- Example mapping SHOULD accompany non-trivial stories: rules -> examples -> questions; open questions become `Open questions` in the PRD, not guesses.
- A story MUST reference the PRD section (problem/need) it serves and the issue that tracks it; a story with no acceptance criteria is not ready (MATERIAL).
- Stories MUST NOT contain solution-level detail that belongs to a task prompt (file names, libraries) unless it is a constraint.
- Issue hygiene (GitHub): title = the story sentence; body = acceptance criteria + links; labels for department and risk; templates/forms from `.github/ISSUE_TEMPLATE` where the repository has them.
