# TLPP layer 1 (revised 2026-10-09 14:10): the persona pool and market scans

Owner's direction (2026-10-09, in the owner's words): "the only thing that should face me is a page in the product I can add
descriptions of real people"; "a strong pool of personas that all products in the future can pick from and a good graphical way of
showing each persona as nodes and connecting them in meaningful ways and clustering them in graphs in the home page"; "each scan
does a thorough scan of who the customers are and what need they want addressed ... gather actual people talking on online
spaces ... cluster them, do the importance vs satisfaction analysis, then choose underserved needs to address"; "we are rotating
personas on each scan that reflect the current market"; "one loop is scan market, cluster needs, pick need, build top half of
pyramid, deploy, test, feedback, keep or delete." Reason: build fast (safely), send products to the people who needed them, get
quick feedback, loop.

Supersedes the per-product persona space of `03-persona-space-plan.md`; keeps its grounding score, Person records, matching and
retirement rules; drops product scoping and owner-upload generation as the main input.

## 1. The pool (global)
- **Person**: one real person found in an online space or added by the owner: pseudonymous id, platform handle, source links to
  their public posts, their own words as quotes (with the post URL and date), inferred attributes in the four dimensions (each
  with the quote it came from), the need statements they express in benefit language, their current solution and a
  satisfaction signal, consent/terms basis (public post under the platform's API terms, or owner-entered with consent), the scan
  that found them. People are never merged; they are the evidence.
- **Persona**: a composite of a cluster of people: representative attributes, the needs the cluster expresses with counts, the
  grounding score (0-100; from the number and diversity of distinct real people behind it, raised by confirmed encounters and
  owner-recorded people, lowered by contradictions; log rows; threshold 60 for anything a product relies on), the scans it
  appeared in. Personas rotate: each scan re-clusters; a persona that persists across scans gains history, one that vanishes is
  retired with its evidence kept.
- **Products pull from the pool**: a product references personas and people; nothing in the pool is product-scoped.

## 2. Scans (the strong part)
- A scan has a seed (a market, a topic, a phrase, a platform list, or "what is people's pain this week" with no seed), a budget
  (API calls, model cost cap, time), and a plan the assistant writes and iterates: which spaces, which queries, which
  communities, breadth-first, with relevance scoring and stop rules (new-people-per-page falling below a threshold).
- **Source adapters, official APIs only, within each platform's terms**, rate-limited, public posts only, pinned endpoints:
  first three: Reddit (API), Hacker News (Algolia API), Stack Exchange (API); then product-review and app-store sources,
  GitHub issues/discussions, forums with RSS, YouTube comments, as adapters with the same interface. No scraping behind logins,
  no private data, no bypassing rate limits; every fetched item keeps its URL, author handle, date, platform.
- **Extraction** per post (OpenRouter batch, cost-capped): is a real person describing a problem? → Person (or an existing one,
  by handle), quotes, attributes with sources, need statements, current solution, satisfaction signal, confidence. Composites
  only in personas; no invented facts.
- A scan produces: new/updated people (the target number of people per scan is a setting, `scan.people_target`, default 2,000, raised later by the owner without code changes; the post budget, cost cap and time cap scale with it), re-clustered personas, need clusters with population, and a
  scan report (sources, counts, costs, what the assistant chose and why). Scans are jobs (persisted, resumable, in-process
  runner as ADR 0014).

## 2b. Models, judges and cadence (owner's direction 2026-10-09 14:20)
- **Highest model for the thinking**: the scan plan, the judging of every extraction batch and the final needs synthesis run on
  GPT-6 Astra at the highest reasoning effort the Codex CLI accepts (xhigh), on the subscription; the per-post extraction
  across thousands of posts runs on cheap OpenRouter workers under the scan's cost cap. Judges sample each batch (at least 5%
  and 20 items), score precision (is this a real person describing a real problem? are the quotes verbatim with URLs? are the
  need statements in benefit language?), reject a batch below the bar and send it back with the reasons; a scan report records
  every judge decision. Helpers dedupe people across platforms by handle and by near-duplicate quotes, merge need statements
  that mean the same thing, and keep counts honest (distinct people, not posts).
- **Efficient algorithms**: breadth-first query expansion with relevance scoring and early stop; MinHash/shingling for
  near-duplicate posts; embedding-free first pass (TF-IDF over need statements) for clustering with a model-judged merge step;
  incremental: a scan only fetches items newer than the last scan per source.
- **Cadence**: scans are limited to one per week (a scheduler with a weekly window; a manual override requires the owner's
  explicit flag and is logged). Between scans the pool is read-only except for owner-added people.
- **TLPP is the base, not a product**: no dogfooding record; the first products are created from picked needs.

## 3. Needs from the pool (layer 2 brought forward, automated)
- Need statements clustered into needs (one vocabulary, per-scan instances); each need: population (distinct people), the
  personas behind it, importance estimate (how many and how strongly, from the text), satisfaction estimate (sentiment about
  the current solutions named), both marked **estimated from online text** until real ratings exist (the owner's notes:
  sample size zero gives direction; interviews and surveys give confidence); Kano class proposal with a date.
- The importance-vs-satisfaction chart over needs with population as dot size; the opportunity quadrant; rankings (gap,
  opportunity score, value delivered/opportunity) as in the layer-2 plan.
- **Pick a need** → creates a product in TLPP bound to the need, its personas and people (the bridge to layers 3-4 and the
  fleet's product department), and later to deploy/test/feedback.

## 4. The home page (the customer)
- The pool as a graph: persona nodes sized by population, coloured by cluster, edges for shared needs and attributes; clusters
  labelled by their top need; hover/select shows the persona card and the real quotes behind it; filters by scan, platform,
  need, score; hairline SVG/canvas in the DESIGN.md style.
- Scan controls: seed, budget, start, progress, report; a needs panel with the chart and the "pick" action.
- **People page**: the one manual input: add a description of a real person (free text, the assistant structures it into the
  four dimensions and need statements, you confirm), consent noted; they join the pool and matching.

## 5. Build order (pipeline)
product (stories) → architecture (ADRs: global pool and rotation; scan engine and adapters with terms-of-use rules; needs
estimation from text; graph page) → backend (pool, scan jobs with the first three adapters, extraction, clustering, needs,
chart data, pick-a-need) → design (home graph page, People page, scan panel) → database, api, qa, security, compliance (terms
of use, personal data from public posts, retention), docs, delivery.

## 6. Decisions for the owner
1. First three sources: Reddit, Hacker News, Stack Exchange (all have public APIs with terms that allow this read use;
   Reddit's API needs a registered app and keys you create). Agree?
2. Retention for scanned people: proposal 180 days unless matched to a product, then as long as the product lives.
3. Scan budget defaults: people target 2,000 (a setting the owner can raise later), posts up to 3x the people target, $3 model cost, 20 minutes per scan; all four are settings, not constants.
