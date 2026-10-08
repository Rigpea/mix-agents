## Promotion checklist (distilled from the catalog's D14 policy topic "promote knowledge only after review and passing evals"; MADR 4 decision template (MIT, vendored under backend); the fleet's board and dispute-by-experiment policy (config/policies.yaml consensus block); GitHub Docs "About releases" (CC BY 4.0))

The ladder (knowledge moves up one rung at a time; each rung has an artefact)
1. Candidate: a search hit or a referral. Artefact: a line in the candidates list with URL and why it looked relevant. No authority.
2. Catalogued: the card is complete (sources.md). Artefact: the catalog entry. Still no authority: it may be read, not cited.
3. Read: the reading note exists with the untrusted-content findings (untrusted.md, notes.md). Artefact: the note. May be cited in discussion as "source X says ... (note N)".
4. Vendored: text copied at a pin with LICENSE and SOURCE.txt by the department's vendor script, manifest entry present. Artefact: the vendored directory. May be quoted by checklists within its licence terms.
5. Distilled: a checklist line or section restates the source with the bracketed citation; the proposal section 0 table names the source. Artefact: the checklist diff. Workers and auditors now see it.
6. Enforced: a mechanical check (a `checks.py` rule, a tool in `department.yaml`, a policy entry) implements the line and a test proves it fires. Artefact: the rule, its test, and a decision record. The auditor's verdict now depends on it.

Review gate between rungs 3 and 5
- Two readers, never one: the curator who wrote the note and a reviewer from the department the rule will land in. Both sign the note ("reviewed by" lines) before the checklist changes.
- The reviewer checks: the pin matches the manifest; the licence allows the intended use (quote vs restate); the citation is to a section that actually says what the line says; the line does not contradict an existing line (if it does, see conflicts below); the line is testable or observable by an auditor.
- Nothing is promoted on the strength of a curation entry, a star count, or popularity.

Evals gate between rungs 5 and 6
- A rule becomes enforced only when a benchmark task or a unit test demonstrates it: one fixture that must trigger the rule and one that must not. The test name carries the rule id.
- The rule runs on the department's existing benchmark tasks before it is turned on; a rule that fails previously accepted outputs is either right (the outputs were wrong; record it) or wrong (the rule is too broad; narrow it). Either way the result is written down before the switch is flipped.
- Measured before claimed: "passing evals" means the harness rows exist (bench results, audit reports under state/local), not that the curator believes it would pass.

Conflicts and disagreements
- Two adopted sources disagreeing, or a new source contradicting an enforced rule, produces a decision record in MADR shape under `docs/decisions/` (or the project's `docs/adr/`): Context and Problem Statement; Decision Drivers; Considered Options (each option names its source, pin and authority level); Decision Outcome with the justification; Consequences; Confirmation (the test or check that shows the decision holds); More Information (links to the notes). Status proposed -> accepted; superseded records say by which.
- When the board's two vendors disagree about which source is right, the dispute policy applies: a falsifiable hypothesis, a small experiment with recorded procedure, the result, and the line that resolves it; the decision record links the dispute entry.
- A conflict that cannot be settled by experiment is settled by authority level, then by recency at the same level, and the losing source's claim stays on the card as a known conflict.

Freshness and demotion
- Every catalog entry has a review interval set at promotion: 90 days for OFFICIAL docs of tools we run, 180 days for STANDARDs and PRACTICE guides, 365 days for TOOL / TEMPLATE pins, 30 days for anything marked "fast-moving" on the card.
- A freshness review re-reads the project's Releases page (not the default branch), compares the pinned tag or sha with the current release, and records "unchanged", "re-pinned" (with the diff read) or "superseded". A source whose repository is archived, whose licence changed, or whose maintainers stopped responding is demoted one rung and the checklists citing it get a "stale source" marker until a replacement is promoted.
- Demotion never deletes: the card, the note and the vendored text stay with a status line; the provenance map shows which rules now rest on a stale source.
