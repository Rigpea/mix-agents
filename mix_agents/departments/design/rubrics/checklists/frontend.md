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

Tools and packs (learned 2026-10-02 to 10-04)
- `check_layout` on every page and `check_tokens` on every file before finishing: the harness re-runs both plus an auditor; you may not finish while either fails.
- `make_svg` for decorative assets (blob, waves, blurry-gradient, scatters, low-poly) in DESIGN.md colours; never raster placeholders, never avatar silhouettes or clip-art "photo" cards. Build glossy shapes with layered radial gradients, highlights, rim light and a blurred halo (see design/motion/motion.css `.sphere`, `.torus`).
- Motion is measured against the brief's dial. Dial 4-6: the motion pack (design/motion/motion.css + motion.js: reveal, text effects, counters, drift, pile). Dial 7+: GSAP + ScrollTrigger (+ SplitText, DrawSVG) and Lenis from design/vendor, copied into assets/vendor and loaded with `<script defer>`, with at least one scroll-linked scene (pinned hero or scrubbed timeline); see design/motion/libraries.md for the recipes and rules.
- Hidden start states only under `html.js` (the script adds the class first); content must be visible without JavaScript and in every screenshot. One `prefers-reduced-motion` block disables everything and shows final states.
- Copy comes from CONTENT.md when it exists: never invent ledes, labels or numbers; reviewers reject invented copy.
- Long files: write in two parts (write_file, then one edit_file replacing a trailing marker) so no tool call exceeds the output limit.
- Fixed bottom navigation needs bottom clearance on the page so it never covers the last content.
