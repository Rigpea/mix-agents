# Lean Product app, layer 1: Target Customer (plan, 2026-10-08)

Source of the concepts: the owner's own reading notes (Learning vault, chapters 1 to 5). Nothing from the book is reproduced here
or in the product; the app encodes the *method* in the owner's words and the owner's and users' own data.

## 0. What the whole application is

One application that walks a product idea up the product-market fit pyramid, one layer at a time, and keeps every layer honest.
From the notes, three facts shape the architecture of the whole thing, not just today's layer:

1. **Every layer is a hypothesis.** The target customer, the underserved needs, the value proposition, the feature set are
   written down as a best guess first, then corrected by evidence (interviews in step 2, MVP tests in step 6). So the core
   domain object is a *hypothesis with evidence and a status*, and every layer's module is a specialised view of it.
2. **Loop-back goes to the layer that broke**, not to the start. So each layer must know which later evidence invalidated it, and
   the app must make "go back to layer N" a first-class move rather than a restart.
3. **Problem space before solution space.** Layers 1 to 3 are the customer's world (who, what need, what promise); layers 4 to 6
   are ours (features, prototype, test). The app should label every field with the space it belongs to and refuse to let a
   solution ("add a dropdown") be written where a need belongs.

The giant app is therefore a **monolith with one module per layer** on a shared "hypothesis ledger" core, built in the pyramid's
order. Today: the core plus module 1.

## 1. What layer 1 has to do (from the chapter 3 notes)

The module helps a product person write, sharpen and later correct the **target-customer hypothesis**. Everything below comes
from the notes' five points: hypothesis not fact; segment on four dimensions; user vs buyer; adoption segment; persona.

### 1a. Write the hypothesis fast ("fishing")
- A product has one or more **candidate target customers**. The first one is a guess written in minutes, not a research
  project; the app must make the empty state cheap to fill (a few prompts, sensible defaults, nothing mandatory beyond a name).
- Each candidate carries a **status**: guess, interviewing, supported, refuted, replaced; and **confidence** (owner's own scale).
- "Who actually bit" is data: the module records **observed respondents** (who answered the landing page, who agreed to an
  interview, who used the prototype) against the segment they were expected to come from, so a mismatch is visible and can
  spawn a new candidate instead of being ignored.

### 1b. Segment on four dimensions, then combine
- **Demographic** (B2C: age band, gender, household, income band, education, location) or **firmographic** (B2B: industry,
  company size, revenue band, location, plus the person's role/title). The app switches the field set on a B2C/B2B toggle.
- **Psychographic**: attitudes, opinions, values, interests, as free tags with a short note each.
- **Behavioural**: usage frequency (light/heavy), related or competing products already used or paid for, purchase behaviour.
- **Needs-based**: the benefit this group is seeking (the most important dimension, because it feeds layer 2). Same product,
  different benefit sought, different segment.
- A segment definition is the **combination**: the app renders a one-sentence statement from the chosen attributes
  ("parents of toddlers who already use a baby monitor and worry about safety when away") and the owner edits the sentence.

### 1c. User versus buyer
- A candidate declares whether the **user and the buyer are the same person**. If not, both are defined (the buyer cares about
  cost, control, risk; the user about ease and getting the job done) and each gets its own persona. The module shows the pair
  side by side with the rule "satisfy the buyer to get in, the user to stay".

### 1d. Adoption segment
- Each candidate is tagged with where it sits on the technology adoption curve: innovators, early adopters, early majority,
  late majority, laggards; with the rough population shares shown for scale and the chasm marked between early adopters and
  early majority.
- Guidance built into the UI, not a lecture: a new product usually starts with innovators or early adopters, and the app flags
  that their feedback does not represent the mainstream segment the owner may eventually want.

### 1e. Persona (the output of the layer)
- A **one-page archetype**: name, picture (upload or placeholder), a quote in their voice, the few demographic/firmographic facts
  that matter, goals and needs, current behaviour and pain points, comfort with technology, adoption segment.
- Only attributes that matter for *this* product: every field is optional and the page shows what is filled, not a form of
  blanks. One persona per user and buyer when they differ. Exactly one **primary** persona per product.
- The persona is the thing the team designs for: the module exports it as a single page (HTML and PDF) and the later modules
  (needs interviews, value proposition, MVP tests) link back to it ("would [persona] want this?").
- A persona has **provenance**: which attributes are guesses and which are backed by evidence (interview ids, data), so "based on
  real research, not invention" is checkable rather than hoped for.

### 1f. What layer 1 hands to layer 2
- The primary persona and the needs-based segment are the **screening criteria** for step-2 interviews (interview people who
  match the persona). The module exposes a screener: the five to eight questions that decide whether an interviewee is in the
  segment, generated from the segment's attributes and editable.

## 2. What the module is not (today)
- No market sizing (the notes say chapter 1 mentions it and does not explain it; it stays an open question in the app too).
- No needs ranking, importance/satisfaction, Kano: those are layer 2.
- No AI drafting of personas in the first cut. The point of the layer is that the owner writes the guess; an assistant can come
  later as an optional "suggest attributes from the product idea" button once the manual flow is right.

## 3. Shape of the software (proposal for the architecture department to confirm)

- **One repository**, Python 3.12, FastAPI, server-rendered HTML (Jinja + HTMX), SQLite via SQLAlchemy + Alembic. Monolith
  first; modules are Python packages: `core` (products, hypotheses, evidence, status, loop-back), `target_customer` (today),
  later `needs`, `value_prop`, `mvp`, `prototype`, `test`.
- **Core model**: Product; Hypothesis(layer, title, statement, status, confidence, created_from, superseded_by); Evidence(kind,
  source, link, summary, supports/refutes, hypothesis_id). Layer 1 adds: Candidate(hypothesis_id, b2b, user_buyer_same,
  adoption_segment, primary); SegmentAttribute(candidate_id, dimension, key, value, is_guess, evidence_id); Persona(candidate_id,
  role user|buyer, fields..., primary); Respondent(product_id, expected_candidate_id, observed attributes, source).
- **API + pages**: CRUD for candidates, attributes, personas, respondents; the segment sentence; the one-page persona export;
  the screener; a "fit so far" panel showing hypothesis status and evidence count per candidate.
- **Dogfooding**: the first product entered in the app is this app, and its first target-customer hypothesis is written by the
  owner on day one (the solo builder learning a product method, early adopter). Everything layer 2 needs will then exist.

## 4. How the fleet builds it (pipeline order)

| Step | Department | Produces | Board gate |
|---|---|---|---|
| 1 | product | PRD-lite + stories for layer 1 (problem, users, hypotheses, scope, acceptance criteria, metrics, open questions) | both managers judge the artefacts; owner reviews before step 2 |
| 2 | architecture | C4 context/container views, ADRs: monolith-by-layer, hypothesis core, SQLite+Alembic, server-rendered UI | board |
| 3 | backend (direct build) | core + target_customer models, migrations, API, persona export, tests | harness evidence + board |
| 4 | design (interview, then build) | DESIGN.md from the owner's interview; pages for candidates, segment builder, persona page, respondents | design audit + board |
| 5 | qa, security, docs, compliance | regression tests, hardening, README/how-to, accessibility of the persona page | each department's checks |
| 6 | delivery | plan with task table, release readiness for "layer 1 usable" | checks |

Git: everything on `mix/<objective>` branches in the product repo; the owner merges.

## 5. Decisions needed from the owner before step 1
1. Repository name and location (default: `~/Desktop/leanlab`, a new git repo; name is yours).
2. The design interview takes about 20 minutes of your time in the browser; run it today after the backend, or use a plain
   default look and interview later.
3. Confirm "no AI drafting in the first cut" (recommended) or include a suggest-attributes assistant now.
