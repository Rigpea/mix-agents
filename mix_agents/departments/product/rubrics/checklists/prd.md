## PRD-lite checklist (distilled from GOV.UK Service Manual user research (OGL v3.0), Shape Up (notes), GitHub Issues docs (CC BY 4.0), The Lean Product Playbook (owner's notes only); fleet rules marked [fleet])

Required sections, in this order; each MUST contain what the line says or the artefact is not ready.
- `## Problem` MUST state the user's problem in the user's words with EVIDENCE (research notes, analytics, support data, owner's notes); opinions without evidence are assumptions and MUST be labelled `assumption:` [GOV.UK]. A feature described as a problem ("users need a dashboard") is MATERIAL.
- `## Target users` MUST name the user types (personas) including non-typical users, people with access needs and low digital skills where relevant [GOV.UK]; each with what they are trying to do.
- `## Needs` MUST list user needs as `As a [user type], I need [to do], so that [outcome]` (optional `when`/`because`), each tied to evidence, focused on the problem not a solution [GOV.UK].
- `## Hypotheses` MUST state falsifiable hypotheses (`We believe [users] will [behaviour] because [reason]; we will know when [measure]`) [fleet].
- `## Value proposition` MUST say what the product does better than the alternatives the users have today, for which need [Lean Product Process step 3, names only].
- `## Scope` MUST have `### In`, `### Out` (explicit no-gos) and `### Appetite` (the time/effort the problem is worth, stated before the solution) [Shape Up]; MUST name rabbit holes and how they are avoided.
- `## Requirements` MUST be a numbered list where EVERY requirement has an acceptance criterion in Given/When/Then form that a reviewer can check [fleet]; requirements without one are MATERIAL.
- `## Constraints and dependencies` MUST list technical, legal/privacy, accessibility and timing constraints and the departments/systems depended on.
- `## Success metrics` MUST define measurable outcomes with a baseline or "no baseline yet", a target and a measurement method; "engagement up" without a definition is MATERIAL.
- `## Rejection conditions` MUST say what result would make the owner stop or pivot [fleet].
- `## Open questions` MUST list every ambiguity found while writing, each with an owner; ambiguity is listed, never resolved silently [fleet].

Rules
- MUST write the problem before any solution; the first draft is reviewed with the solution sections removed [Shape Up, GOV.UK].
- MUST keep the PRD-lite to what fits the appetite; everything else goes to `### Out` or Open questions.
- MUST NOT copy text from The Lean Product Playbook or any copyrighted source; cite the owner's notes as "owner's notes" [fleet].
- SHOULD link each requirement to the GitHub issue or task that will implement it, and each metric to the event that measures it.
- The artefact lives at `docs/product/PRD-<slug>.md` in the project repository [fleet].
