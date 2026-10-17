# TLPP department: organisation proposal (2026-10-16)

## 0. Why a department, not a product

Owner's direction (2026-10-16): "one thing I don't like about TLPP is that we tried to make it its own product, I don't think that
makes very much sense at all, we should instead make it a department and include the scanner that we built as a tool, and give it
proper ways to report back and make like a global limit on the number of scans it does and how many people to include in each
scan"; and "make sure that the TLPP agents cover all layers that are mentioned in the book and all the important parts of the book".

So the TLPP application stops being a product of its own and becomes the engine behind a fleet department. The application keeps
running on the owner's machine with its own `.env` (the fleet holds no keys); the department drives its scan engine over the loopback
API, caps how much it scans, turns every scan into an export and a report the rest of the fleet can read, and carries the whole
method up the pyramid: target customer, underserved needs, value proposition, feature set, UX prototype, customer test, iterate.

## 1. What we learned from the resources

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| The Lean Product Playbook (Dan Olsen) | The owner's method book: seven process steps and the product-market fit pyramid | Copyright Wiley 2015; the owner holds a copy | Nothing copied. The step and layer names as publicly listed are section names; the content of every checklist comes from the owner's own reading notes as already restated in the TLPP plans (`docs/plan/01-04`): hypotheses with status, the four segmentation dimensions, benefit ladders, the hierarchy of needs, importance versus satisfaction with the sample-size-zero rule, Kano with dates, the ranking formulas, 5 to 8 people per test round, pivot / persevere decisions, the fit signal and the business equation |
| The TLPP application (`~/Desktop/TLPP`, private GitHub) | The scan engine built 2026-10-09 to 10-13: official platform APIs (Hacker News, Stack Exchange; Reddit pending the owner's retention decision), public posts only, plan on GPT-6 Astra via Codex, judged extraction, dedupe, clustering, needs synthesis, a pool of people and composite personas with a grounding score, weekly admission window | Owner's own code | Used as a tool over `/api/v1/scans` (create, plan, start, poll, report, proposals) and `/api/v1/session` (CSRF); the pool and the home graph stay in the application; applying proposals stays the owner's decision there |
| The product department's `lean_product.md` and notes | The seven questions a PRD-lite must answer | fleet | The hand-off: the product department writes the PRD-lite from steps 1-4 of this department's documents |

## 2. Same shape as the other departments

`mix_agents/departments/tlpp/department.yaml`, evidence kind `artifact`, direct build, `codex_builder` writes under `docs/tlpp/`,
`tlpp.auditor` on the shared `dept.auditor` capability with `audit.md`. Task class `tlpp`. Audit covers Markdown, JSON and YAML.

The pack carries the department's **global caps** in a `limits` block, the only place the owner changes them:

| Cap | Default | Applies to |
|---|---|---|
| max_scans_per_week | 7 | scans this tool starts, counted in the ledger by ISO week (the application has its own admission window too) |
| max_scans_per_month | 31 | same, by calendar month |
| max_people_per_scan | 3000 | the request's `people_target` is clamped to this |
| max_posts_per_scan / posts_multiplier | 6000 / 3 | posts cap = min(cap, people × multiplier) |
| max_cost_usd_per_scan | 3 | model cost cap passed to the engine |
| max_time_seconds_per_scan | 7200 | time cap passed to the engine |
| max_api_calls_per_scan | 800 | platform API call cap |
| platforms | hackernews, stackexchange | a request naming another platform is refused |

## 3. The scanner tool (reporting back)

`python -m mix_agents.departments.tlpp.scanner` (stdlib only, loopback only, no keys):

| Command | Does |
|---|---|
| `status [root]` | caps, scans this week and month, the next request's clamped limits, refusals, the application's admission window |
| `run [root] --seed=... [--platforms=...] [--people=N] [--slug=...] [--wait-seconds=N]` | refuses on any cap before creating anything; creates the scan with clamped limits, asks for the plan, confirms admission without the owner override, waits, then writes `docs/tlpp/scan-<slug>.json` |
| `export [root] <scan-id> [--slug=...]` | exports an already finished scan (also used for scans the owner ran in the application) |
| `ledger` | prints `state/local/tlpp_scans.jsonl` (created / started / waiting / exported rows) |

The export holds the scan record and its limits, the department caps at the time, the engine's report (source counts, distinct
people, omissions, routes, judge batches, costs), counts, and every person (handle, platform, quotes, attributes, needs), persona and
need the scan proposed. Builders have no network, so the operator or the harness runs the scanner; the builder writes the report from
the export file, and the checks verify the report against it.

First real export (2026-10-16): the applied scan of 2026-10-11 ("flaky tests in CI", Hacker News + Stack Overflow) exported to
`~/Desktop/TLPP/docs/tlpp/scan-flaky-tests-in-ci-2026-10-11.json` (126 people, 87 personas, 108 needs) through the tool.

## 3b. Where findings live, how they read, what may leave (owner, 2026-10-16: "make sure that the way it shows us the findings is organized well and gives us a clear understanding of the market, and if we want to export the data has proper guidelines to do so and has proper places to store personas, needs, etc.")

One folder per scan, `docs/tlpp/scans/<slug>/`, written by the scanner tool: `export.json` (everything the engine returned),
`people.json`, `personas.json`, `needs.json` (one place per kind) with CSV twins for spreadsheets, `market.html` (a self-contained
interactive market view: an importance-versus-satisfaction map for the needs that carry scores with dot size by population, the
largest needs and personas, a sortable needs table with Kano filter, persona cards, a people browser with every quote and its handle,
and the scan record with caps, queries and omissions) and `report.md` (the written findings). `docs/tlpp/scans/index.md` lists every
scan; `docs/tlpp/README.md` is generated from `checklists/data_export.md` and states the layout and the export guidelines. Candidate
products live under `docs/tlpp/products/<slug>/` (steps 1 to 7). The application's pool stays the system of record across scans.

The report reads market first: Summary (who, where, the largest need clusters, the opportunities, how much to trust it), Market map,
Underserved needs (the shortlist and a pick recommendation ending `Decision: owner`), Personas, Evidence, then the Scan record
(queries, Limits, Numbers, Omissions) and Open questions. `scan_report.md` carries the rules; the checks verify Numbers, Evidence and
Underserved needs against the export and require a fresh `market.html` (its meta hash must match the export).

Export guidelines (`checklists/data_export.md`, also the generated README): handles not names; quotes keep their handle, platform and,
where known, URL, date and licence (Stack Exchange CC BY-SA attribution and share-alike; Hacker News attribution to handle and thread;
Reddit out until its disposal rule is settled); quotes not corpora; estimates stay labelled; 180-day retention mirrored in the scan
folders and erasures mirrored by re-rendering; what may go outside the two partners; JSON canonical, CSV twins, offline HTML; never
credentials, raw pages, the database or anything from the book.

## 4. What proves a TLPP task done (evidence the harness collects)

Artefact rules: at least one `docs/tlpp/*.md`; required headings per document (scan report: Seed and sources, Limits, Numbers,
Personas, Needs, Underserved needs, Evidence, Omissions, Open questions; steps 1-7 under `docs/tlpp/<product>/N-<step>.md` with the
sections listed in `checklists/pyramid.md`); 150 words minimum; placeholders.

The tool `python -m mix_agents.departments.tlpp.checks .`:

| Rule | Fires when | Severity |
|---|---|---|
| TLPP-NO-EXPORT / -EXPORT-INVALID | a scan report has no export.json in its folder, or the export is not JSON | material |
| TLPP-MARKET-MISSING / -MARKET-STALE / -SPLIT-MISSING | market.html missing or generated from an older export; split files missing | material / material / minor |
| TLPP-CAP-EXCEEDED | the exported scan ran above a department cap or on a platform outside the list | material |
| TLPP-NUMBER-MISMATCH / -NUMBERS-MISSING | the Numbers table disagrees with the export, or lacks people / personas / needs | material |
| TLPP-QUOTE-NOT-IN-EXPORT / -QUOTE-UNATTRIBUTED / -NO-EVIDENCE | a quoted sentence is not one the export holds, is not attributed to its handle, or there are no quotes | material |
| TLPP-NEED-NOT-IN-EXPORT / -NO-UNDERSERVED | an underserved need is not a need statement from the scan, or the table is missing | material |
| TLPP-UNLABELLED-ESTIMATE | importance / satisfaction without an "estimated" label (report) or without a sample size (step 2) | material |
| TLPP-FEATURE-SHAPED-NEED | a need statement names a solution (button, dashboard, API, ...) | minor |
| TLPP-KANO-NO-DATE | Kano classes without a date | material |
| TLPP-FEATURE-NO-NEED(-COLUMN) | a feature that cites no need | material |
| TLPP-TEST-NO-COUNT / -TEST-COUNT | the test round does not say how many people, or plans outside 5 to 8 | material / minor |
| TLPP-DECISION / -DECISION-OWNER | a decision that is not persevere / pivot / stop, or without `Decision: owner` | material |
| TLPP-METRIC-NO-METHOD(-COLUMN) | a metric without a measurement method | material |
| TLPP-PLACEHOLDER | TODO, TBD, FIXME, "someone", "???" | material |

Then the auditor applies `audit.md`. Reports land in `state/local/tlpp_evidence/<objective>/<task>/attempt-N/audit.md`.

## 5. Coverage of the method (every layer, every important part)

| Book part (as the owner's notes name it) | Where the department covers it |
|---|---|
| Problem space before solution space | plan rules, pyramid.md intro, TLPP-FEATURE-SHAPED-NEED |
| Target customer: hypothesis, four dimensions, user vs buyer, adoption segment, persona, screener | `1-target-customer.md` |
| Underserved needs: benefit ladder, hierarchy, importance vs satisfaction (sample size zero), Kano with date, rankings | `2-underserved-needs.md`, scan report Underserved needs |
| Value proposition: needs vs alternatives, must-haves / performance / delighters, differentiation | `3-value-proposition.md` |
| MVP feature set: chunking, stories with the need as "so that", value vs effort, smallest scope, out | `4-feature-set.md` |
| UX / prototype: fidelity and breadth for the question, flows, principles | `5-ux-prototype.md` (built by the design department) |
| Test with customers: screener, 5 to 8 per round, script per benefit, measures, learnings, pivot / persevere | `6-customer-test.md` |
| Iterate to fit: fit signal, metrics with method, retention curve, business equation, experiments | `7-iterate.md` |
| Market scans and personas as evidence (the owner's extension of step 1-2) | scanner tool, scan report, the TLPP pool |

## 6. Measurement

Benchmark task `config/bench_tasks/tlpp_scan_report.yaml` (category `tlpp`, scoring `artifact`): a small synthetic export is
placed in the workspace; the builder writes the scan report and step 2 from it; both commands must be clean. Not yet run live.

## 7. Status and decisions

2026-10-16: built (pack with caps, scanner, checks, five checklists, tests, this proposal); first export taken from the applied scan.
Validated the same night: the scanner's write path against the live application, two fleet runs of the department (the first succeeded
on attempt 7; the second failed because its worktree predated the re-keyed folder, its report was salvaged by hand and passes the checks),
and the first live scan driven by the tool (see `tlpp-build/STATUS.md`, 2026-10-16 23:50). Tool defects fixed during validation: If-Match
revisions on commands, waiting for the reasoning model on plan/start, empty cancellation body, `--scan-id` to continue, `--resume` for a
PARTIAL job, no double-counting of a continued scan against the weekly cap. Engine findings for the TLPP backlog: the planner allocates
far below the posts cap (317 of 750 fetched) and date-narrows Stack Overflow queries until they run dry; 46 posts dropped for missing
attribution; an attempt was marked interrupted without an application restart (cause open).
Not done: no live scan started by the tool yet (the weekly window is open; the owner says when); no sync of applied proposals
back from the application into the export (the owner applies in the app); the TLPP application's own UI stays as the pool's home.

Decisions for the owner:
1. Where discovery artefacts live: the TLPP repository under `docs/tlpp/` (today) or a dedicated discovery repository per studio.
2. The cap numbers above (defaults from the first live scans).
3. Reddit: stays out until the retention rule is settled.
