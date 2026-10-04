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
| 3 | 10-04 | planned: GSAP ScrollTrigger + Lenis scroll scenes, vendored libs, lead pass round 2 | | | | | | see below |

## Rules the log produced (now in the department)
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
are paid frontier APIs and stay out unless explicitly configured. Results of the measurement are appended below.
