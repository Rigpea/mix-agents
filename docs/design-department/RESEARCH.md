# Design department: living research log

Purpose: every iteration on a real site is measured (audit, fidelity/taste judge, cost) and what we learned changes the
department (rubrics, tools, routing). This file is the record; `state/local/design_judge.jsonl` holds every judge run.
Target for a site: audit PASS, judge fidelity 6/6 and taste 4/4 on two consecutive runs, and the owner's approval.

## Iteration log: PromoPlay (owner's "Main Idea" note), Eduwerks concept

| # | date | what ran | audit | fidelity | taste | API | nominal | what we learned, what changed |
|---|---|---|---|---|---|---|---|---|
| 0 | 10-03 | plain build (Clay direction), pipeline medium | PASS 0/0 | n/a | n/a | $0.28 | $3.56 | "simple, AI-looking": restraint rules + no motion measurement produce correct but flat pages |
| 1 | 10-03 | reference-driven pipeline build (3 Dribbble images attached to the vision worker) | PASS 0/0 | 3/6 | 2/4 | $1.62 | $7.49 | language copied (canvas, type, pills, nav), craft not (flat shapes, no motion); copy drift was the main rejection cause; CTO's "integration pass" task looped; per-task cap stopped a task |
| 2 | 10-03 | Opus lead pass on hero + motion (`design_lead_pass.py`) | PASS 0/0, motion measured 28 anim / 20 trans | 5/6 | 3/4 | $0 | $3.61 | craft is a frontier job today; screenshots must force reduced motion or judges see blank heroes; motion became a measured requirement |
| 3 | 10-04 | Opus lead pass 2 with vendored GSAP (ScrollTrigger, SplitText, DrawSVG) + Lenis: pinned scrubbed hero, horizontal rail, bounce-in pile, word reveals, count-ups, section nav, progress bar | PASS 0/0; probe: gsap+ScrollTrigger+Lenis loaded, 2 pinned scenes, 21 animations, 34 transitions | 5/6 | 3/4 | $0 | $7.54 | 132 turns / 28 min; static screenshots cannot see scroll choreography, so the judge's score did not move: motion frames were added to the judge; remaining judge gaps: placeholder frame cards, docked nav overlapping content; Opus skipped Vanta on readability and weight |

## Rules the log produced (now in the department)
8. Dial 7+ ships vendored GSAP/Lenis/Vanta into the sandbox and the audit expects a scroll-linked scene; the probe runs after load so deferred libraries count.
9. Judges can get mid-scroll frames (`design_judge.py --scroll-frames N`), but headless Chrome cannot place pinned ScrollTrigger scenes under programmatic scroll (frames beyond the hero come out blank on PromoPlay), so scroll choreography is judged by the probe's measurements (libraries loaded, pinned scenes, animations, transitions) and by a person in a real browser until a driven browser (CDP/Playwright) replaces the frame capture. Open question, not solved.
1. Motion dial is a requirement: audit fails a page whose brief asks for motion and has no reveal system / transitions / reduced-motion block; dial 7+ expects a scroll-linked scene (ScrollTrigger pin or scrub) or CSS animations.
2. Reference images reach the builder from attempt one (vision worker); failed audits send screenshots back.
3. Screenshots are taken with `prefers-reduced-motion` forced so pages are judged in their final state; the probe measures motion without it.
4. Hidden start states only under `html.js`; content is visible without JavaScript.
5. Decorative assets come from `make_svg` or CSS, never raster placeholders that read as clip-art.
6. Copy comes from CONTENT.md; invented copy is a material finding in review (next: make it mechanical).
7. Craft passes (hero objects, scroll scenes) go to the lead (Opus) when the audit passes but the judge's "would ship" is 0.

## Sources mined
Motion Primitives (patterns -> motion pack), Haikei (generators -> make_svg), Watermelon UI (section archetypes),
Lenis + GSAP (all plugins, standard no-charge licence) + Vanta (vendored under rubrics/vendor/libs with licences; rules in
checklists/libraries.md), react-bits (MIT + Commons Clause: concept names only, no code).

## Models (OpenRouter survey 2026-10-04, vision + tools, prices per 1M in/out)
Candidates to measure for design work: google/gemini-3.8-flash ($0.75/$3.75, current), moonshotai/kimi-k2.7-code
($0.67/$3.35, coder with vision), z-ai/glm-5.3-flashx ($0.37/$1.25), qwen/qwen3.8-27b ($0.42/$3.00), minimax/minimax-m3
($0.30/$1.20), deepseek/deepseek-v4.1-flash (vision now listed). OpenAI and Anthropic models through OpenRouter exist but
are paid frontier APIs and stay out unless explicitly configured.

Result (suite models5, lone worker, home + settings, 24 rounds, 16k output): kimi-k2.7-code 2/2 (taste 0.6, $0.23), qwen3-coder-next 0/2 (0.8, 0.6; $0.10), gemini-3.8-flash 0/2 (rounds exhausted exploring), glm-5.3-flashx 0/2 (text, no files, $0.02). Routing changed: kimi first for design.frontend and design.frontend_vision; GLM dropped; Gemini kept for extraction, auditing and vision fixes.

## Model measurement (what the harness taught us before the models could)
Three attempts at comparing design models as lone workers failed on the harness, not the models: (1) a shell quoting slip
passed model and key as one string; (2) whole-page `write_file` calls were cut at the 8k output limit and never retried, and
assistant turns were replayed without `reasoning_details`, which Gemini 3, GLM and Kimi require with tool calls; (3) the
worker arm reused one task id across suites, so the $0.25 per-task cap counted earlier spend. Each is fixed (truncation
retry with a bigger budget, reasoning replay, unique ids, a $1 per-task floor for design) and every affected row is caveated.
Lesson for the department: a new model is only "worse" after the harness has been proven on it with a trivial task first.

## Next iteration candidates (ordered by expected value)
1. Make the lead pass a standard stage after the pipeline's audit passes, with a budget cap per page (measured: $3.6 and $7.5 nominal per pass).
2. Copy-fidelity check as mechanical evidence (every paragraph traceable to CONTENT.md) so copy drift stops consuming reviews.
3. Driven-browser frames for the judge (CDP), so scroll choreography is scored, not only measured.
4. Replace placeholder "photo" frames with generated SVG scenes (`make_svg`) or brief-approved imagery; the judge's last remaining fidelity gap.
5. Model routing from the models2 measurement (kimi-k2.7-code, glm-5.3-flashx vs qwen3-coder-next, gemini-3.8-flash).
