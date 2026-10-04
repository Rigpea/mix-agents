# Design department: organisation proposal (2026-10-02, for decision)

Status: proposal, nothing built yet. Answers the owner's four questions, then lays out the user-facing design
decision tree and a phased build. Every claim about our own fleet is from the code or the measured benchmarks;
every claim about the external resources is from reading their files today.

## 0. What we learned from the four resources

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| Leonxlnx/taste-skill (`skills/*/SKILL.md`) | Prompt packs: `gpt-taste` (frontend taste: anti-default rules, 2-line hero rule, AIDA structure, no Inter, GSAP motion, seeded layout variance), `image-to-code` (image first, deep analysis, then code; dials DESIGN_VARIANCE, VISUAL_DENSITY, ART_DIRECTION, SPACING_GENEROSITY...), `redesign-existing-projects` (scan, diagnose against an audit list, fix without rewriting), `brandkit` / `imagegen-*` (image generation; needs an image model), `full-output-enforcement` (bans `// ...` placeholders), minimalist / brutalist / soft style packs | MIT | Rules become worker and reviewer rubrics; the dials become the interview's style sliders; the redesign audit becomes the "redesign existing" branch |
| vercel-labs `web-design-guidelines` | A 4-line skill that fetches `web-interface-guidelines/command.md` fresh and reviews files against ~100 concrete rules (a11y, focus, forms, animation, typography, content, images, performance) with terse `file:line` output | MIT | Becomes the design auditor's checklist, fetched at run time with a pinned copy as fallback. Mechanical, so a cheap model can apply it |
| VoltAgent/awesome-design-md | 73 `DESIGN.md` files in Google Stitch format (colors, typography scale, components, layout, elevation, do/don't, agent prompt guide), each with `preview.html` and `preview-dark.html` | MIT | The style catalogue for the decision tree: ready-made samples to show the user, and the output format of our own brief |
| senlindesign/taste-skill (`/taste <url>`) | Playwright screenshot + DOM extraction -> `{domain}.md` (Design Map tokens + Taste DNA trade-offs) + `{domain}.json` | MIT | The "I have a reference URL" branch: extract tokens and taste from a live site |
| abi/screenshot-to-code | A separate React + FastAPI app that needs paid provider keys (OpenAI/Anthropic/Gemini) | MIT | Not run as-is (paid keys, separate server). We borrow the approach: screenshot -> vision model -> code, using Gemini on our existing `OPENROUTER_KEY_VISUAL` |

What our fleet has today for design: a `visual_worker` capability (Gemini 3.1 flash-lite, Gemini 3.8 flash on
`OPENROUTER_KEY_VISUAL`, $0.000006 spent, effectively unused), a two-line role prompt, no image input anywhere
in the provider layer (`Message.content` is a string), no screenshot tool, no design skills, no design bench
tasks. The chat benchmark did measure the `design` task class: cheap path 0.455, frontier 0.8, so design
*answers* already route to Opus. That measurement is the main evidence for how to staff this department.

## 1. Swarm, or one design agent? Neither: a small department with the same shape as engineering

Recommendation: four roles, one shared artifact, the existing manager loop.

| Role | Model | Why this tier | Does |
|---|---|---|---|
| Design lead | Opus 5.5 (subscription) | Taste judgements are where the cheap tier measured 0.455 vs 0.8 | Runs the interview, writes `DESIGN.md` + `design/brief.json`, decomposes the build into tasks, evaluates every accepted task against the brief |
| CTO oversight | Fable 5.1 (subscription) | Same rule as engineering: reviews plans, guides any task failing from attempt 2, diagnoses integration failures | Reviews the brief and plan before anyone builds; arbitrates when the lead and auditor disagree |
| Extraction worker (`design.extractor`) | Gemini flash via `OPENROUTER_KEY_VISUAL` (vision) | Cheap, multimodal, already keyed and capped | Screenshots/URLs/images -> tokens, layout grid, component inventory, Taste DNA (senlindesign + image-to-code analysis steps) |
| Frontend worker (`design.frontend`) | Qwen coder / DeepSeek via `OPENROUTER_KEY_CODING` | Implementation is token-heavy and measured fine on the cheap tier | Builds pages/components strictly from `DESIGN.md`, with the taste-skill rules as its prompt pack |
| Auditor (`design.auditor`) | DeepSeek flash via `OPENROUTER_KEY_DEBUG`, plus Gemini for screenshot checks | Mechanical rule checking | Vercel guidelines audit (`file:line`), token adherence (colours/fonts used must be in the palette), 3-viewport screenshot review against the brief |

Why not a swarm: a free-form swarm has no measured advantage here and every extra hop costs tokens and
introduces disagreement about taste. Why not one agent: one frontier agent doing everything is exactly the
"Opus alone" arm we measured at 7-14x the frontier tokens. The engineering pipeline's measured shape (frontier
decides, cheap grinds, evidence gates every step) transfers directly; only the roles, rubrics and the evidence
change (screenshots and audits instead of pytest).

## 2. How the agents talk to one another

Keep the ADK session-state bus exactly as today (`objective`, `plan`, `task`, `task_result`); it is what the
manager loop, parallel waves, checkpoints and receipts already understand. Add one department artifact set that
lives in the sandbox worktree, never in chat:

```
<repo>/DESIGN.md                 # Stitch-format brief: the contract every worker reads (same file Stitch/other agents read)
<repo>/design/brief.json         # structured interview answers + dials + chosen catalogue bases + constraints
<repo>/design/references/        # user-supplied screenshots/URL captures (copied in; never .env, keys, other repos)
<repo>/design/audits/<task>.md   # auditor output per task (file:line findings, token adherence, screenshots)
<repo>/design/shots/<task>/*.png # 3-viewport screenshots the evaluator looks at
```

Flow: interview -> lead writes `DESIGN.md` + `brief.json` -> CTO reviews -> tasks (each task prompt embeds the
relevant `DESIGN.md` sections, never the whole chat) -> frontend worker builds in the worktree -> auditor writes
`design/audits/<task>.md` and shots -> lead evaluates against brief + audit -> accept or send back with the
audit as the correction. Workers never see each other's conversations; they see the artifact files. This is
the same "evidence-backed" rule as engineering, with the audit replacing the test run.

## 3. Is the current folder layout right for department-based systems? Partly

The package is organised by *mechanism* (`agents/`, `routing/`, `tools/`, `budgets/`, `telemetry/`), which
is correct for shared infrastructure and should stay. What is not department-ready is that every
engineering-specific thing is hard-coded in shared files: `ROLE_PROMPTS` in `agents/prompts.py`, the
`required_role` enum in the decompose schema, reassign chains in `policies.yaml`, capability names in
`capabilities.yaml`, bench categories in `bench/`. Adding design there would double the size of each and
tangle the two.

Proposed layout:

```
mix_agents/
  departments/
    __init__.py                 # registry: load_department("design") -> roles, prompts, rubrics, chains
    engineering/                # move existing ROLE_PROMPTS/decompose/review prompts here over time (no behaviour change)
    design/
      roles.yaml                # capabilities, reassign chains, which Claude role leads/oversees
      prompts.py                # lead interview, extractor, frontend, auditor, evaluator prompts
      interview.py              # the decision tree (section 4)
      brief.py                  # brief.json <-> DESIGN.md writer/validator
      rubrics/                  # vendored MIT rule packs with LICENSE + pinned commit + fetch script
        vercel_web_interface_guidelines.md
        taste_frontend_rules.md, redesign_audit.md, image_to_code_analysis.md, taste_dna_extraction.md
      catalogue/                # awesome-design-md: DESIGN.md + previews we ship (MIT, pinned), index.yaml with tags
      audit.py                  # runs guidelines check + token adherence + screenshots
  tools/screenshot.py           # headless Chrome capture at 3 widths (Chrome already used for the PDF build)
  providers/base.py             # Message.content: str | list[part]; image parts (OpenAI image_url format via OpenRouter)
config/capabilities.yaml        # design.extractor, design.frontend, design.auditor (department-prefixed)
config/bench_tasks/design_*.yaml
```

The manager gets one new parameter, `department`, and asks the registry for prompts/roles instead of
importing engineering's. Everything shared (budget guard, router, telemetry, sandbox, parallel waves, CTO
escalation, receipts) is untouched. Later departments (docs, data, QA) follow the same pattern.

## 4. The user-facing decision tree ("design interview")

Entry: `fleet.py design --repo PATH` or the chat front desk classifying intent `design_brief`. Each step shows a
sample before asking, because the terminal cannot show images: samples are rendered with headless Chrome to
PNG and shown on a dashboard page `http://127.0.0.1:8765/design/<session>` (opened in the browser), with
file paths printed as fallback.

```
Q0  What are we designing?           marketing site | web app / dashboard | mobile web | redesign of an existing project
      redesign -> extractor scans the repo, runs the redesign audit, shows "today vs proposed" before Q2

Q1  Do you have references?          (multi)
      a) URLs            -> extractor captures screenshots + DOM, produces Design Map + Taste DNA (senlindesign method)
      b) screenshots/images (paths) -> extractor runs image-to-code deep analysis: grid, tokens, components, states
      c) existing code / brand kit   -> extractor reads it and lists tokens found
      d) none            -> go to the catalogue
      Output: a reference sheet (tokens + 3-4 trade-offs) the user confirms or edits

Q2  Style direction (shown as samples) 3-4 catalogue candidates ranked by Q0/Q1 (e.g. Linear, Stripe, Notion, Claude
      for a SaaS app), each as a rendered preview. Pick one, or "mix: typography from A, colour from B".

Q3  Dials, each with two rendered variants of the same hero (low vs high):
      DESIGN_VARIANCE 1-10 (conventional -> art-directed), VISUAL_DENSITY 1-10 (airy -> dense),
      MOTION_INTENSITY 1-10 (static -> GSAP scroll), THEME light | dark | both

Q4  Constraints                       stack (plain HTML/CSS, React+Tailwind, Next.js, ...), fonts allowed (licensing),
      fixed brand colours, accessibility target (WCAG AA default), target viewports, no-go list

Q5  Confirm                           lead writes DESIGN.md + brief.json, renders ONE sample page (hero + component sheet)
      from the brief, user approves or loops back to Q2/Q3. Only then does the build objective start.
```

Variants in Q3 are generated once per dial from the chosen catalogue base by a frontend worker (cheap) and
cached; the user never waits on a frontier call for a sample. The brief is the product of the interview; the
build is an ordinary objective with `department: design`.

## 5. Build phases, costs, and what needs your decision

| Phase | Work | Evidence it is done |
|---|---|---|
| A. Foundations | `departments/` registry (engineering moved with zero behaviour change, 155 tests still green); image parts in the provider layer (price check for image tokens, fail-closed as today); `tools/screenshot.py`; vendored rubrics + catalogue with licences and pinned commits | tests; one real screenshot -> Gemini description round-trip on `OPENROUTER_KEY_VISUAL` with a receipt |
| B. Interview + brief | `interview.py`, `brief.py`, dashboard sample page, catalogue index, DESIGN.md writer/validator | a recorded interview producing a valid DESIGN.md and a rendered sample |
| C. Design build loop | design roles in the manager (lead/CTO/frontend/auditor/evaluator), audit as evidence, 3-viewport shots | one real objective from brief to branch with audits and receipt |
| D. Measurement | `design` bench category: guideline-violation count, token adherence (computable), viewport checks, rubric judge for taste (caveated as subjective) | report page section; learned policy for design roles |

Expected API cost: extraction and audits are a few cents per page on Gemini/DeepSeek; samples are cheap-tier;
the frontier spend is the interview, the brief, plan review and evaluation (same oversight pattern as
engineering). Image-token pricing on OpenRouter is checked before enabling (the guard refuses unpriced models).

Decisions needed:
1. Department refactor (section 3) now, or bolt design onto the flat layout first? Recommendation: refactor now; it is mechanical and keeps the two departments from tangling.
2. Where samples are shown: dashboard page in the browser (recommended) or only PNG paths.
3. First target stack for the frontend worker: plain HTML/CSS/JS, or React + Tailwind? (The catalogue previews are plain HTML; taste-skill rules assume Tailwind classes.)
4. Vendor the skill texts verbatim (with MIT notices) or distil them into our own rubric files? Recommendation: vendor verbatim + a short distilled checklist each, pinned to a commit, with a refresh script.
5. Image generation (brandkit, imagegen skills, "generate the design image first") needs an image model; nothing is bought or enabled without your say. Recommendation: skip in phases A-D; use catalogue previews and screenshots as the visual source of truth.
6. URL extraction needs a browser: headless Chrome (already on this machine, used for the PDF) rather than installing Playwright MCP. Recommendation: Chrome.

## 6. Status

- 2026-10-02: owner decisions: refactor now; samples on a browser page; plain HTML/CSS first; vendor skills verbatim plus
  distilled checklists; no image generation; URL capture with headless Chrome.
- 2026-10-02: **Phase A done.** `mix_agents/departments/` registry; engineering pack reproduces the old fleet byte for
  byte (prompt dict equality is tested; the full suite stayed green throughout); design pack with roles, prompts,
  three distilled checklists, vendored MIT texts (taste-skill x7, Vercel guidelines, senlindesign taste method) and the
  74-file DESIGN.md catalogue, all pinned by commit in `VENDORED.yaml` (`scripts/vendor_design_assets.py` refreshes);
  image content parts in the provider layer (worst-case 2,000 tokens reserved per image; the ledger records the real
  cost); `tools/screenshot.py` (headless Chrome, throw-away profile, three viewports, DOM dump, local files only inside
  allowed roots); capabilities `design.extractor` / `design.frontend` / `design.auditor`.
  Proof: `scripts/design_roundtrip.py` screenshot -> Gemini 3.8 Flash measured the sample correctly; receipt 1,748 in /
  1,101 out tokens, $0.0054, 12 s.
- Finding: awesome-design-md no longer ships `preview.html` (previews moved to getdesign.md), and 11 of 74 files are the
  older prose format without token front matter. Phase B therefore renders previews locally from the tokens (and, for
  prose files, from colours found in the body) rather than relying on upstream previews.
- 2026-10-02: **Phase B done.** `tokens.py` (catalogue/extraction -> one token vocabulary, WCAG contrast, theme flip,
  overrides), `preview.py` (deterministic marketing/app previews with dials, component sheet, reduced-motion),
  `brief.py` (Brief, DESIGN.md composer, validator, Opus lead refinement guarded by palette + front-matter equality),
  `interview.py` (session state machine, URL/image/code extraction via `design.extractor`, candidate ranking,
  approval writes files), dashboard page `/design/<id>` + API, `fleet.py design`. Proof, run end to end in Chrome:
  linear.app captured and extracted (Gemini 3.8 Flash, $0.030, Taste DNA with measured hex steps), direction =
  extracted tokens, variance 8, no-go notes, approve -> DESIGN.md/brief.json/preview.html written and validated;
  lead pass (Opus, ~$0.14 nominal) was rejected by the validator because it named colours in prohibitions, which
  the validator now allows; rejected rewrites are kept as `DESIGN.lead-rejected.md` in the session folder.
  Fixed on the way: fenced front matter from the extractor, concurrent session loads racing on the state file
  (atomic writes, no save on load), the Analyse button advancing the step, previews shown at mobile width in cards.
- 2026-10-02: **Phase C done.** Design objectives run through the unchanged Manager loop with the design pack
  (`fleet.py objective ... --department design`): design prompts, audit evidence instead of pytest (DESIGN.md adherence,
  browser layout probe at 390/834/1440, screenshots, Gemini auditor with a strict definition of "material"), worker tools
  `check_layout` / `check_tokens` (the design analogue of running the tests), round-cap self-heal (an attempt that dies on
  the cap gives the next one 1.5x rounds), audit findings verbatim in retry feedback, evidence kept per attempt outside the
  worktree. Measured on the Northwind home page from the Phase B brief, small profile:
  run 1 (12-round cap, no probe): failed at 8 attempts, $0.23 API + $0.62 nominal CTO/Opus;
  run 2 (24-round floor, no probe): failed at 8 attempts, $0.36 API + $0.63 nominal;
  run 3 (probe + worker checks + true 390px frames + audit feedback): accepted on attempt 2, see receipt in ARCHITECTURE.md.
  Findings: headless Chrome clamps windows to 500px, so "390px" screenshots were cropped 500px layouts (fixed with an
  iframe wrapper + Pillow crop); flash-lite as auditor reported best-practice nitpicks as material (3.8 Flash first now);
  text-only workers cannot fix what they cannot see, so a mechanical probe with exact selectors is what makes the loop
  converge, exactly as pytest does for engineering.
- 2026-10-03: **Phase D done.** `uidesign` benchmark category (three page builds from composed DESIGN.md fixtures, scoring
  `design_audit` = required files + layout probe + adherence + auditor), department-aware arms, chat routing of design
  builds to the department (requires DESIGN.md; otherwise points to the interview). Measured (suite uidesign2 + one re-run):
  pipeline 3/3 at 50k frontier tokens / $1.84 nominal / $0.45 API / 43 min; Opus alone 3/3 at 930k / $2.52 / 13 min;
  Fable alone 3/3 at 1.0M / $8.4 / 19 min; one cheap worker 1/3. Scorer fixed twice from measured false positives
  (content hex, id selectors); every artefact caveated in bench_notes. Remaining ideas, not built: dashboard page for
  design evidence; routing a vision-capable worker for layout fixes; downgrading stray radii to minor (no run failed on
  radii alone, so the strict rule stays).
- 2026-10-03: **Polish pass.** Department persists across `--resume`; a failed audit routes the next attempt to a
  vision-capable worker (`design.frontend_vision`, Gemini 3.8 Flash with tools) with the desktop and mobile screenshots
  attached; stray radii downgraded to minor; evidence browser at `/design/evidence`; blind taste judge (secondary metric)
  and three more uidesign tasks (docs page, settings screen, long-form article); headless interview smoke: the Opus lead
  rewrite is now accepted and validated (specific, checkable do's and don'ts, ~$0.14 nominal).
- 2026-10-04: **Scroll craft round.** Vendored GSAP 3.15 (all plugins, standard no-charge licence), Lenis, Vanta with
  licences and a libraries checklist (dial -> toolset); react-bits as concept names; probe reports live libraries and
  pinned scenes; dial 7+ requires a scroll scene; lead pass 2 on PromoPlay delivered pinned hero, rail, pile, reveals,
  count-ups; motion frames for the judge attempted (unreliable for pinned scenes in headless Chrome, off by default);
  model survey + `bench --worker-model`; truncated tool calls retried with a bigger budget (three candidate models had
  failed on 8k-token single writes); living research log `RESEARCH.md`.
