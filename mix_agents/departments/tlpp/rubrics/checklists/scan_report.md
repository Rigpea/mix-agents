## Scan report checklist (the written findings of one scan, market first; the export `docs/tlpp/scans/<slug>/export.json` written by the scanner tool is the only source of people, quotes, personas and needs; fleet rules)

File: `docs/tlpp/scans/<slug>/report.md`, beside `export.json`, the split files and `market.html`. A partner should understand the
market from the first screen and find the mechanics at the end. Sections in order:

- `## Summary`: five to eight sentences a partner reads in a minute: who the people are and where they talk (platforms, communities,
  roles where the text says), the two or three largest need clusters with their population, the two or three opportunities (important,
  poorly served, enough people), and how much to trust it (sample, how many needs carry scores, judge precision, what was omitted).
- `## Market map`: (a) a table `need | population | kano | importance | satisfaction` of the largest needs (by distinct people), scores
  only where the export has them, else "no score"; (b) the persona groups behind those needs (label, people, the need that binds them);
  (c) three to five sentences on the shape of the market: is it one problem or several, who is served by what today (the current
  solutions named in the quotes), where the text shows strong feeling. Every number from the export; importance and satisfaction are
  "estimated from online text" and the section says so once.
- `## Underserved needs`: a table `need | population | importance | satisfaction | why underserved` with the shortlist (five to ten)
  the product department can pick from; need statements verbatim from the export; estimates labelled; the why in one sentence grounded
  in the quotes; then one paragraph recommending which need to pick first and why, ending with `Decision: owner`.
- `## Personas`: the largest composites (label, people, needs with population, clustering reason), grounding "not yet scored" until a
  grounding rule is approved; one line stating how many composites hold one person (a scatter of singletons is a weakness to name).
- `## Evidence`: people's own words in quotation marks, each line with the handle (`platform:community:id` as exported) and platform,
  chosen to support the opportunities; a quote not in the export is MATERIAL; an invented person is MATERIAL; a quote without its
  handle is MATERIAL.
- `## Scan record`: the seed (or "seedless"), the platforms, the planned queries with community and the planner's reason, the stop
  rule, the models per stage (`report.routes`); a `### Limits` table `cap | department | this scan` (a scan above a department cap is
  MATERIAL); a `### Numbers` table `metric | value` with rows named exactly people, distinct people, personas, needs, then source
  counts per platform, elapsed time, cost, API calls, judge batches accepted / total, needs by Kano class (every value equals the
  export's); a `### Omissions` list of the engine's omissions and stop reasons, one per line, in plain words.
- `## Open questions`: what the owner must decide (which need, whether to apply the proposals in the application, retention,
  the next seed), each with an owner.

Rules
- Report what the scan found, never more: no extrapolated population, no sentiment the text does not carry, no invented current
  solutions.
- Pseudonymous handles only; no names, emails or profile text beyond the public post the engine kept (data_export.md).
- The report is written from `export.json`, not from the application's pages, so the checks can verify it; `market.html` is the
  interactive companion and is generated, never edited.
- Headings are required as listed; the mechanical checks read the Numbers, Evidence and Underserved needs tables.
