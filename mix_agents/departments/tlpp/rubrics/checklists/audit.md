## TLPP audit checklist (what the auditor checks in scan reports and pyramid step documents; sources as in pyramid.md, scan_report.md, scanner.md)

Report each finding as `path:line - <rule> - one line`, grouped by file; `✓ pass` for clean files; no preamble. The mechanical
checks (`TLPP-*` from `python -m mix_agents.departments.tlpp.checks .`) run first and are authoritative.

Scope the rules by document: a scan report (`docs/tlpp/scans/<slug>/report.md`) is judged on the first block only; the pyramid
step documents (`docs/tlpp/products/<slug>/N-*.md`) on the first and second. The persevere / pivot / stop rule applies ONLY to the
`## Decision` section of steps 6 and 7; a scan report's Open questions are owner decisions in plain words and need no such verb
(2026-10-16: the first run lost five attempts to an auditor applying that rule to a scan report). Do not run or cite a fallback
audit; report what you checked.

MATERIAL in a scan report
- A number, quote, persona or need in a scan report that the export beside it does not hold; a person or quote with no handle.
- Headings missing or out of order (Summary, Market map, Underserved needs, Personas, Evidence, Scan record, Open questions).
- A Summary a partner cannot read in a minute (over about twelve sentences) or that names no opportunity.

MATERIAL (any document)
- A scan that ran above a department cap or on a platform outside the allowed list.

MATERIAL in a pyramid step document
- A need statement written as a feature or a solution (problem space before solution space), in steps 1-3 or in the Needs table of step 2.
- Importance or satisfaction stated as fact with no rating and no "estimated" label; a rating without a date or sample size.
- A Kano class without a date; a feature without the need it serves; an MVP scope with a feature outside the value proposition.
- A customer-test round planned outside 5 to 8 people without a stated reason; a script without the per-benefit questions;
  results without exact quotes marked as quotes.
- A step written before the earlier step has evidence (for example a feature set with no underserved-needs document).
- A decision that is not persevere / pivot / stop, or that does not end with `Decision: owner`.
- Metrics without a measurement method; a fit signal without a threshold and a date.
- Text that reproduces the book rather than restating the method from the owner's notes; names, emails or profile text beyond
  the public post; secrets or keys anywhere.

MINOR (listed, not blocking)
- Wording, missing dates on estimates that are otherwise labelled, a test round of 4 or 9 with a reason, long reports, missing
  links between a need and the persona that voiced it.

Close with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
