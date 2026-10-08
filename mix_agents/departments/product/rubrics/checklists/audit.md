## Product audit checklist (what the product auditor checks on a PRD-lite, pitch, story set or MVP definition; sources as in prd.md, stories.md, scope.md, discovery.md, lean_product.md)

Report each finding as `file:section - rule - one line`; `✓ pass` for sections that hold; no preamble.

MATERIAL (any one fails the verdict)
- No problem statement, or a solution dressed as a problem ("users need feature X").
- Problem/needs with no evidence and no `assumption:` label; discovery evidence or owner's notes not cited.
- Target users missing or only "users"; access needs ignored where the product serves the public.
- Any requirement or story without an acceptance criterion a reviewer can check (Given/When/Then or equivalent).
- Scope undefined: no `In`/`Out`/appetite; rabbit holes unaddressed; no-gos missing.
- Success metrics missing, unmeasurable, or without a measurement method; no rejection condition.
- Contradictions between sections (a metric that measures something out of scope; a need the value proposition does not address).
- Copied text from a copyrighted source (The Lean Product Playbook, Shape Up, Atlassian) instead of the owner's words.
- Ambiguity resolved silently (an assumption presented as a decision) instead of listed under Open questions.

MINOR
- Wording, ordering, length; missing links to issues; hypotheses phrased loosely; metrics without a baseline when "no baseline yet" would do.

Artefact checks the harness runs before the auditor (authoritative): required file present under `docs/product/`; required headings present; each `## Requirements` item has a `Given`/`When`/`Then` line; `## Success metrics` has at least one metric line with a measure; `## Open questions` present.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
