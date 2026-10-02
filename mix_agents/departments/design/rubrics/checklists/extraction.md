## Extraction checklist (distilled from senlindesign `taste` steps 1-4 and taste-skill `image-to-code` analysis; MIT, vendored in rubrics/vendor)

Inputs: screenshots (primary: what a person sees) and, when present, a DOM/CSS dump (exact numbers). When they conflict, trust the screenshot; a colour under ~5% of the visible surface is incidental, not palette.

Step 1 Measure (facts only, max 5 lines per category, exact px/hex, `~` for estimates): palette with roles (canvas, surface, ink, muted, hairline, accent, semantic); font families and where used; size scale largest to smallest; weights; radii per component; shadows (offsets, blur, layers, tint); image and card aspect ratios; spacing base unit and observed values; grid columns, gutter, container max-width; section spacing; repeated components; text alignment per region; grey tinting (pure vs warm/cool); nested radius pairs; whether sizes follow a ratio; motion properties, easing, duration; `:focus-visible`, reduced motion, URL-reflected state.

Step 2 Pattern: name the system choices the measurements imply (spacing grid, type ratio, one accent, border vs shadow for separation, density, alignment strategy).

Step 3 Taste DNA: 3-4 trade-offs, each as Trigger -> Decision (chosen X over rejected Y) -> Reason (a human need, not convention) -> Evidence (numbers from step 1). At least one restraint trade-off (something common this design deliberately omits). Both sides must be defensible choices. Banned words: clean, modern, sleek, minimal, user-friendly, intuitive, elegant, beautiful.

Step 4 Observer check: every token traceable to a measurement; nothing invented; mark uncertainty.

Output: Markdown with YAML front matter `colors`, `typography`, `spacing`, `radii`, `shadows`, `grid` (DESIGN.md compatible), then `## Design Map` and `## Taste DNA`. For images of a single screen (image-to-code), add `## Layout` with the section grid, component inventory with states, and the viewport the image represents.
