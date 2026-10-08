## Docs audit checklist (the docs auditor applies diataxis.md, readme.md, reference.md, onboarding.md and contributing.md to the changed documentation files, the diff, and the code they describe; mechanical checks from the harness first)

Report each finding as `path:line - <rule> - one line`, grouped by file; `✓ pass` for clean files; no preamble. Then the verification block and the structure block.

Mechanical checks (the harness runs these; every finding is MATERIAL and authoritative)
- Required files present for the task (README sections, `docs/` pages, CONTRIBUTING) and required headings present.
- No placeholders: `TODO`, `TBD`, `FIXME`, `lorem ipsum`, "coming soon" as content, empty sections.
- Local links resolve to files that exist at this commit; anchors point at headings that exist.

Verification block (truth against the code; MATERIAL)
- Every command, flag, subcommand, environment variable, config key, endpoint, function and file path mentioned in the changed docs exists in the code at this commit with the same name and default; cite the `--help` output, the settings module, the OpenAPI document or the file that proves it. A documented flag or endpoint that does not exist, or a default that differs, is MATERIAL ("fabricated or stale").
- The quick start's commands run in order on a clean machine and produce the stated result; a quick start that depends on an undeclared prerequisite or an unstated environment variable is MATERIAL.
- Docs that contradict the implementation (a described behaviour the code does not have, a removed feature still documented, a renamed concept) are MATERIAL.
- Examples are complete and their shown output matches what the code produces; a truncated or invented output is MATERIAL.

Structure block (Diátaxis; MATERIAL when a page mixes kinds in a way that misleads, MINOR when merely untidy)
- Each changed page is one kind (tutorial, how-to, reference, explanation) and lives in the section for that kind; a how-to that teaches, a reference that instructs, or a tutorial that explains at length is MATERIAL when the reader cannot complete the task because of it, MINOR otherwise.
- README has the required sections in order (what, quick start, usage, configuration, development, licence); a missing quick start is MATERIAL.
- Onboarding is a how-to with expected results per step and a stated time budget; CONTRIBUTING describes a workflow the repository actually enforces.

MINOR (reported, never grounds for FAIL alone)
- Style, tone, headline wording, inconsistent capitalisation, missing version note on a page that otherwise verifies, long paragraphs, missing cross-links, FAQ-style sections that should become how-tos.

Never report
- Code the task did not touch, except where a changed doc describes it; marketing opinions; preferences between Markdown and reStructuredText.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
