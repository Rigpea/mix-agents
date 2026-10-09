# TLPP layer 2: Underserved Customer Needs (plan draft, revised 2026-10-09 for scale, for the owner's approval)

Source of the concepts: the owner's chapter 4 reading notes (Learning vault). Nothing from the book is reproduced; the app
encodes the method in the owner's words and works on the owner's and users' own data. Layer 1 (target customer) is built and
merged; this layer consumes its primary persona, needs-based segment and screener.

## 0a. Scale (owner's target, 2026-10-09)
The engine works across many customer spaces at once, not one product's primary persona. Layer 2 therefore: (a) takes its
people from the persona space (layer 1b): every Person with encounters is an interview candidate, matched to personas and
spaces; (b) captures interviews in batches with the same per-benefit script and benefit ladders, across spaces; (c) keeps needs
comparable across spaces (one need vocabulary with per-space instances, same rating scales), so the importance-vs-satisfaction
chart and the rankings can be read per space and across all spaces; (d) outputs a ranked **market map of underserved needs**:
need, spaces, personas and people behind it, ratings and sample size, Kano class with date, evidence links; (e) feeds the
grounding score back: an interview is an encounter. Start small (one or two spaces), widen as evidence confirms.

## 0. What the chapter gives the app (owner's six points)

1. **A need is a benefit in customer language**, never a feature. Feature → benefit → need: the need exists first, the feature
   is one solution, the benefit is the feature written in need language. The "so that" clause of a user story is the need.
2. **Gather needs from real people who match the persona**, and let what they say refine the persona (loop-back into layer 1).
3. **Dig with the benefit ladder** ("why is that important to you?") until the root need is reached; group leaves that share a
   root before rating them.
4. **Organise with a hierarchy of needs**: lower levels must be met before higher ones count; the bottom levels only remove
   dissatisfaction, the top ones create satisfaction.
5. **Prioritise on importance versus satisfaction**: importance on a unipolar scale, satisfaction with the current solution on a
   bipolar scale, same labelled scale across needs; the opportunity sits where importance is high and satisfaction low; a sample
   of zero is a legitimate start (team estimates), small samples give direction, large ones give confidence; re-plot on a
   schedule because competitors raise satisfaction and the chart drifts.
6. **Classify with Kano**: must-haves to parity, performance to compete, delighters to differentiate; needs migrate down over
   time, so a classification carries a date.

Plus the ranking formulas the owner recorded: gap = importance − satisfaction (with its two flaws), the opportunity score
= importance + max(importance − satisfaction, 0) with its thresholds, value delivered = importance × satisfaction, opportunity to
add value = importance × (1 − satisfaction), value created = importance × (satisfaction after − before).

## 1. What layer 2 has to do

### 1a. Needs as first-class hypotheses (core reuse)
- A **Need** is a layer-2 hypothesis: statement in customer language, the persona it belongs to, parent need (ladder), root flag,
  hierarchy level (owner-defined levels, default the five from the notes), status/confidence/evidence from the core.
- The **problem-space guard** from layer 1 applies to every need statement (a feature-shaped statement is rejected with the
  feature → benefit → need hint).
- **Feature → benefit → need translator**: when a user types a feature ("imports my W-2"), the app asks for the benefit and the
  need and stores all three linked, so the feature is kept as a candidate solution for layer 4, not lost and not mistaken for a need.

### 1b. Interviews (the evidence of this layer)
- **Interview records**: one per person, screened against the layer-1 screener (the screener's answers are stored), one-to-one,
  with a separate note-taker field, date, consent flag, pseudonym only.
- **Per-benefit question set** as a reusable script: what does this mean to you; how might this help you; how valuable would it
  be; why (the "golden nuggets", captured as exact quotes marked as quotes).
- **Benefit ladder capture during the interview**: a ladder is a tree; each "why" creates a parent; the root is the top.
- **Stop rule**: the app shows when interviews stop producing new needs per segment (new-need count per interview trending to
  zero) and suggests moving on.
- Observed interviewees feed layer 1's respondents automatically (expected candidate vs observed), closing the loop-back.

### 1c. Rating (sample size zero first)
- **Estimate mode**: the team rates each need's importance (unipolar, labelled, e.g. 1-5) and satisfaction with today's
  solution (bipolar, labelled) with no interviews; the chart is a thinking tool first.
- **Survey mode**: ratings per interviewee per need on the same scales; averages, counts and a confidence note by sample size
  (0 / direction / confidence bands the owner sets).
- **Drift**: ratings carry dates; a re-plot reminder on a schedule the owner sets; a before/after view when a competitor or a
  product change moves satisfaction.

### 1d. The chart and the rankings
- **Importance vs satisfaction chart** (SVG, hairline style): one dot per need, quadrant labels (opportunity, competitive, not
  worth it), axis ranges always visible (the notes' lesson: check the axis range), trend-breaker highlighting in mature markets
  (the dot below the importance/satisfaction correlation line).
- **Rankings** side by side: gap, opportunity score (with the thresholds), value delivered, opportunity to add value, value
  created (needs a before and an after); the app explains the two flaws of the gap score inline.
- **Hierarchy view**: needs grouped by level, with the rule that a higher level's satisfaction counts only once lower levels are met.

### 1e. Kano classification
- Each need gets a Kano class (must-have, performance, delighter) with a date and an evidence note; the chart can colour by class;
  the app shows which must-haves are unmet (parity gap), which performance needs are under-served (compete), and which
  delighters exist (differentiate); a reminder that delighters decay.

### 1f. Cross-space views (scale)
- Needs board per space and across spaces; a need that appears in several spaces is one need with several instances; the
  chart can overlay spaces; rankings can be filtered by space, persona cluster, grounding score of the personas behind it.
- The market map export (HTML/PDF and JSON) is the artefact the owner reads to choose where to build.

### 1g. What layer 2 hands to layer 3
- The **ranked underserved needs**: the opportunity quadrant plus the Kano classes, exportable as a one-page needs sheet
  (HTML/PDF like the persona), which layer 3 (value proposition) consumes as its rows.

### 1h. Assistant (same rules as layer 1: suggest, never write)
- Turn a transcript paragraph into candidate benefit statements (customer language, guard applied); propose ladder parents
  ("why might this matter?") as suggestions; propose a Kano class with a rationale. Everything stored as assistant evidence,
  applied only by the operator through the normal endpoints.

## 2. Not in layer 2
- Competitor mapping and the value proposition table (layer 3). Feature selection (layer 4). Market sizing (still open).
- Statistical significance testing of ratings beyond counts and simple bands (the notes do not ask for it).

## 3. Software shape (reuses layer 1)
- New package `tlpp/needs/`: models Need (hypothesis-backed), Benefit/Feature links, Interview, InterviewNote (quote vs
  interpretation), Rating (need, source estimate|interview, importance, satisfaction, date), KanoClass (need, class, date,
  note); services for the ladder, the rankings, the chart data, the stop rule; API under /api/v1/products/{id}/needs,
  /interviews, /ratings, /kano; pages: needs board, interview capture, ladder view, chart and rankings, Kano view, needs sheet.
- Two ADRs: rating scales and formulas (owner-defined labels, stored raw, computed on read); evidence model for interviews
  (quotes are evidence, interpretations are not).

## 4. Build order through the fleet (same as layer 1, shorter)
product (stories for layer 2, ~15 min) → architecture (2 ADRs, ~15 min) → backend direct build (~40-60 min) → design pages
direct build (~60 min; chart as hairline SVG) → database, api, qa, security, compliance, docs passes (~10-20 min each) →
delivery. Estimate: half a day of pipeline time.

## 5. Decisions for the owner before step 1
1. Rating scales: 1-5 with the notes' labels, or 0-10 to match the opportunity-score thresholds the notes recorded? (Recommend
   0-10, converted to 0-100 for the chart, since the thresholds are stated on that scale.)
2. The hierarchy levels: the five from the notes as the default, editable per product? (Recommend yes.)
3. The stop rule's definition: "two consecutive interviews with no new root need" as the default? (Recommend yes, editable.)
4. Assistant on from the start for transcripts, as in layer 1? (Recommend yes, same guard and evidence rules.)
