# TLPP layer 1b: Persona space (approved by the owner 2026-10-09 12:35: threshold 60; build starts now)

Owner's intent (2026-10-09): "create thousands of personas with the help of AI and data analysis, fill the persona list, then when we
reach out to actual people select the personas that fit them or make new ones and adapt." Owner's rules: a real 0-100 scale, not a
binary flag, that moves toward "more human" each time a similar real person is encountered and the persona is updated; generated
personas must be heavily researched and reflect actual people (composites built from sources, never invented).

## 1. Generation (researched, not invented)
- Inputs: the owner's data exports (CSV/JSON), documents, public datasets and statistics, market descriptions; every input is
  catalogued with the research department's rules (source, pin, licence, untrusted-content screening).
- The generator proposes segments and personas in the layer-1 structure (four dimensions, user/buyer, adoption tag, persona
  fields). **Every attribute carries a source reference** (dataset row/column, document section, statistic with its publisher,
  or "inferred from <attribute>"). Attributes without a source are assumptions and are shown as such.
- Composites only: the generator may not describe a real identifiable person; names are invented, facts are sourced.
- Batch runs go through the OpenRouter provider (cents per persona); the local subscription providers are for interactive work.
- Dedupe and cluster by attribute similarity; a cluster keeps one representative persona and the count behind it.

## 2. Grounding score (0-100, per persona)
- Starts from the share of sourced attributes and their source quality (owner's weights), typically low for synthetic personas.
- Each confirmed encounter with a similar real respondent raises it with diminishing steps (for example +15, +10, +7, ...);
  a contradiction lowers it; each move is logged with the respondent id (pseudonymous), date and what changed.
- A persona's attributes updated from a real encounter get evidence provenance; the score reflects how much of the persona has
  been met in a person, not how many times it was generated.
- The primary persona must exceed the threshold of **60** (owner's decision 2026-10-09) before it drives layer 2 interviews; the UI shows the
  score, its trend and the last encounter date.

## 3. Real people are records of their own (owner's rule, 2026-10-09)
- Every real person encountered is a **Person** record, separate from any persona: pseudonymous id, source of contact
  (landing page, interview, prototype test, referral), consent (what was agreed, when), the observed attributes in the four
  dimensions, quotes marked as quotes, each encounter as an event with date and notes, and optional contact details kept in a
  separate table with restricted display and the retention rule from PRD Q9. People are never merged into personas; they match
  personas and improve them, and their own data stays intact and exportable per person.
- A person's encounters feed the matched persona's grounding score and attributes (logged), and feed layer 2 as interview
  candidates and layer 1's respondents view (the existing Respondent becomes an encounter of a Person).

## 3b. Matching real people
- Recording a respondent scores them against the persona space on the observed attributes; the nearest few are shown with the
  matched and unmatched attributes; the owner confirms a match, adapts the persona (logged), or creates a new persona from the
  mismatch with lineage.
- Never-matched personas after N encounters in their segment are flagged "untested" and can be retired in bulk.

## 4. UI
- A persona space page: filters by dimension values, cluster view, grounding-score sort, "matched by N people", bulk retire.
- The persona page gains the score, its log, the sources per attribute and the match history.

## 5. Build
product (stories) -> architecture (one ADR: grounding score rules; one ADR: generation provenance) -> backend (generation jobs,
clustering, matching, score) -> design (persona space page) -> passes. Through the same pipeline; estimate half a day.

## 6. Decisions for the owner
1. Score start and step sizes (proposal above), decay over time (proposal: none; dates shown instead).
2. The primary-persona threshold (proposal: 60).
3. Which inputs come first (your own exports? public datasets?) and whether batch generation runs on OpenRouter only.
