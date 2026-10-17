## Scan report checklist (the report a scan export becomes; the export `docs/tlpp/scan-<slug>.json` is written by the scanner tool and is the only source of people, quotes, personas and needs; fleet rules)

File: `docs/tlpp/scan-<slug>.md` beside its export. Sections in order:
- `## Seed and sources`: the seed (or "seedless"), the platforms, the communities and queries the planner chose with its reasons
  (from `scan.plan.queries`), the stop rule, the models used for planning, extraction and synthesis (`report.routes`).
- `## Limits`: a table `cap | department | this scan` for people, posts, cost, time, API calls and platforms, from `caps` and
  `scan.limits`; a scan that ran above a department cap is MATERIAL (the tool should have refused it).
- `## Numbers`: a table `metric | value` with at least `people`, `distinct people`, `personas`, `needs`, the source counts per
  platform, elapsed time, cost, API calls, judge batches accepted / total; every value equals the export's.
- `## Personas`: the composite personas found (`label`, number of people, the needs behind them with population, the clustering
  reason), grounding noted as "not yet scored" until a grounding rule is approved.
- `## Needs`: the need statements with Kano proposal and population; counts by Kano class match `counts.needs_by_kano`.
- `## Underserved needs`: a table `need | population | importance | satisfaction | why underserved` where the need column holds
  need statements from the export verbatim; importance and satisfaction are "estimated from online text" (no ratings exist yet) and
  say so in the section; the shortlist is what the product department can pick from.
- `## Evidence`: people's own words in quotation marks, each with its handle (`platform:community:id` as exported) and platform;
  a quote not in the export is MATERIAL; an invented person is MATERIAL.
- `## Omissions`: the engine's omissions and stop reasons (`report.omissions`), one per line, in plain words.
- `## Open questions`: what the owner must decide (which need to pick, whether to apply proposals to the pool, retention).

Rules
- Report what the scan found, never more: no extrapolation of population, no sentiment the text does not carry.
- Pseudonymous handles only; no names, emails or profile text beyond the public post the engine kept.
- The report is written from the export file, not from the application's pages, so the checks can verify it.
