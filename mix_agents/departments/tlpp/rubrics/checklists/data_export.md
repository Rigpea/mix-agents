## Data layout and export guidelines (where findings live, what may leave, and how; from TLPP's compliance record `docs/compliance/sources.md` and `data-inventory.md` (2026-10-09), the platforms' terms as recorded there, and fleet rules)

### Where things live (one place per kind)

| What | Where | Written by |
|---|---|---|
| A scan, everything the engine returned | `docs/tlpp/scans/<slug>/export.json` | the scanner tool |
| The people a scan found (pseudonymous handle, platform, quotes, attributes, needs) | `docs/tlpp/scans/<slug>/people.json` + `people.csv` | the scanner tool (split from the export) |
| The composite personas a scan proposed | `docs/tlpp/scans/<slug>/personas.json` + `personas.csv` | the scanner tool |
| The needs a scan proposed (statement, Kano, population, scores where the text supported them) | `docs/tlpp/scans/<slug>/needs.json` + `needs.csv` | the scanner tool |
| The interactive market view (map, needs, personas, people, scan record) | `docs/tlpp/scans/<slug>/market.html` | the scanner tool (`scanner render`) |
| The department's written findings | `docs/tlpp/scans/<slug>/report.md` | the builder, checked against `export.json` |
| The list of every scan | `docs/tlpp/scans/index.md` | the scanner tool |
| A candidate product's pyramid (steps 1 to 7) | `docs/tlpp/products/<slug>/1-target-customer.md` … `7-iterate.md` | the builder |
| The pool itself (people, personas, grounding, erasure, retention) | the TLPP application's database, applied by the owner in the app | the engine |
| The ledger of scans the fleet started | `state/local/tlpp_scans.jsonl` in the fleet | the scanner tool |

The application's pool is the system of record for people and personas across scans; a scan folder is a dated snapshot of what one
scan proposed. Never edit `export.json`, the split files or `market.html` by hand: re-run `scanner render` after a new export.

### What may be exported, and how

- **Handles, not names.** People are identified by the pseudonymous handle the engine stored (`platform:community:id`). No real names,
  emails, profile text, contact details or cross-platform identity links leave the application; the export carries none.
- **Quotes keep their attribution.** A quote travels with its handle and platform; where the application has the post URL, date and
  licence (the pool's evidence pages), use them. Stack Exchange posts carry a version-specific CC BY-SA licence: quoting requires
  attribution (author handle, link to the post) and share-alike for adaptations; Hacker News text is quoted with attribution to the
  handle and the thread. Reddit is not scanned until the owner settles its 48-hour disposal rule.
- **Quotes, not corpora.** Exports carry the short quotes the engine kept as evidence, never the stored raw pages; a report quotes a
  sentence or two per person. Bulk redistribution of posts is out of scope.
- **Estimates stay labelled.** Importance and satisfaction in any export or report are "estimated from online text" until real
  ratings exist; a spreadsheet that drops the label misleads.
- **Retention.** Scanned people are kept at most 180 days from first collection in the application (earlier if a source policy
  expires or a person is erased). A scan folder older than 180 days is deleted from the repository or reduced to counts and need
  statements with no handles or quotes; an erasure in the application is mirrored by removing that handle from every scan folder
  (`scanner render` after editing the application; the fleet never edits exports by hand).
- **Audience.** Scan folders live in the private product repository. Sharing a report outside the two partners (a customer, a
  public post) means: counts, personas, need statements and labelled estimates may go; handles and quotes only with the platform's
  attribution rules met and the retention clock noted.
- **Formats.** JSON is canonical (`export.json`, split files); CSV twins are for spreadsheets and carry the same rows (lists joined
  with ` | `); `market.html` opens offline in a browser with no network access; `report.md` is the readable account.
- **Never exported.** Credentials, `.env` values, raw stored pages, the application's database, the judge's full item checks beyond
  counts, anything from The Lean Product Playbook.
