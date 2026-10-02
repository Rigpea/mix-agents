## Frontend checklist (distilled from taste-skill `gpt-taste`, `redesign-existing-projects`, `full-output-enforcement`; MIT, vendored in rubrics/vendor/taste-skill)

Structure
- Start with a considered navigation bar; then Attention (hero), Interest (features), Desire (proof, media), Action (CTA, footer). Major sections get generous vertical space (roughly 8-12rem on desktop); sections read as chapters, not a stack of boxes.
- The hero headline fits in 2-3 lines: wide container (max-width 60-72rem) and `clamp()` sizing. A 4+ line headline is a defect.
- No meta-labels ("SECTION 01", "ABOUT US", "QUESTION 05"); no stamp icons or tag spam above headings.
- Grids are gapless: every cell filled, aligned baselines across sibling cards, titles/prices/buttons aligned row to row.

Typography
- Use the font families in DESIGN.md only. Never fall back to Inter or the browser default when DESIGN.md names a family.
- Display text: tight letter-spacing (negative), line-height 1.0-1.15, weights with character. Body: ~65ch measure, line-height 1.5-1.7, Medium/SemiBold for hierarchy, not only 400/700.
- `text-wrap: balance` on headings; tabular numerals for data; typographic ellipsis and curly quotes.

Colour and surfaces
- Every colour comes from DESIGN.md. One accent. Never pure #000 backgrounds; tint greys toward one hue; shadows tinted toward the background hue, single consistent light direction.
- No purple-blue "AI gradient"; no random dark section in a light page; subtle grain or radial washes instead of flat uniform gradients when depth is wanted.

Interaction and states
- Hover, active (scale 0.98 or 1px translate), visible `:focus-visible` ring, 200-300ms transitions on `transform`/`opacity` only, `prefers-reduced-motion` honoured.
- Loading (skeletons shaped like the layout), empty and error states exist. Current nav item is marked. No dead `#` links unless visibly disabled.

Content
- Real draft copy, never Lorem Ipsum; organic numbers (47.2%, not 50%); no "Elevate / Seamless / Unleash / Next-Gen"; sentence case; active voice.

Output discipline
- Complete runnable files. Banned: `// ...`, `// rest of code`, `TODO`, "similarly for the remaining". Deliver every file the task names. Wrap the page in an `overflow-x: hidden` root so animations never create horizontal scroll.
- Semantic HTML (`nav`, `main`, `section`, `article`, `button`, `a`); explicit `width`/`height` on images; `alt` text; a skip link; `<title>` and description meta.
