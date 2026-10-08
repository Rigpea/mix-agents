## Reading notes checklist (the department's note format; distilled from the catalog's D14 possible reference outputs "department reading notes, source scorecards, citations/provenance map"; MADR metadata header (MIT); the Awesome manifesto's "comment on why something is awesome" and "make it clear what the list is about" (CC0))

One note per source per reading (file `docs/research/notes/<source-slug>-<YYYY-MM-DD>.md` in the project, or the department's own notes directory)
- Header (YAML front matter, MADR style): `source` (name), `url`, `repo`, `pin` (tag or sha), `pin_date`, `licence` (SPDX id or "none stated"), `authority` (OFFICIAL | STANDARD | PRACTICE | TOOL/TEMPLATE | CURATION | EXISTING USER REFERENCE), `read_by`, `reviewed_by` (empty until reviewed), `status` (candidate | catalogued | read | vendored | distilled | enforced | stale), `applies_to` (departments and checklist files), `review_interval_days`.
- Section "What it is": two or three sentences, objective, no marketing language, what the source actually covers and what it does not [Awesome manifesto: a succinct description of the scope]. State the version the text describes.
- Section "What we take from it": the specific claims, rules or definitions we intend to use, each with the file path and heading or section id in the source, quoted only within the licence (share-alike sources are restated, never pasted). Each item ends with the checklist file and line it will land in, or "discussion only".
- Section "What we reject or defer": claims we read and chose not to adopt, with one line each on why (unsupported, conflicts with X, out of scope, version-specific, needs an experiment).
- Section "Untrusted-content findings": the untrusted.md pass as a list of file:line findings, or the explicit sentence "no embedded instructions, no unpinned installs, no secrets found".
- Section "Conflicts": every disagreement with a source already in the catalog, as "source A says ... (section); source B says ... (section); resolution: pending | decision record NNNN | authority rule".
- Section "Trust signals": for tools and dependencies, the Scorecard score and date and the SLSA build level claimed and verified; for texts, the last commit date and release cadence. "Not applicable" is a valid value; "unknown" is a valid value; a blank is not.
- Section "Freshness": next review date, what to re-check (releases page, specific pages that change often), and what in our checklists depends on this source.

Style
- Facts first, then interpretation, each clearly marked; "the source says" versus "we conclude". No "best practice" without the source that calls it that.
- Dates in ISO format; versions exactly as the project writes them; file paths relative to the vendored directory so the reviewer can open them.
- Keep the note short enough to review in ten minutes; long extracts go into the vendored copy, not the note.
- Never paste a secret, a token, a real-looking key or personal data found in a source into a note; describe it ("an AWS-style key in examples/config.py:12") and flag it.

Source scorecard (a one-page summary kept beside the catalog; one row per source)
- Columns: source, authority, pin, licence class, last checked, next review, Scorecard score (tools), untrusted findings count, status, used by (checklist files).
- A row with an empty pin, an empty licence or a past-due next review is a finding in the department's own audit (audit.md).
