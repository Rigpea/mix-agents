## Audit checklist (distilled from Vercel Web Interface Guidelines `command.md`, pinned copy in rubrics/vendor/web-interface-guidelines; MIT)

Report each violation as `path:line - rule` grouped by file; `✓ pass` for clean files; no preamble. Then the DESIGN.md adherence block and the screenshot block.

Accessibility: icon-only buttons need `aria-label`; form controls need a label; `<button>` for actions and `<a>` for navigation (never `div onClick`); images need `alt` (or `alt=""` when decorative); decorative icons `aria-hidden`; live regions for async updates; heading levels in order; skip link present.
Focus: visible `:focus-visible` on every interactive element; never `outline: none` without a replacement; sticky bars must not cover the focused element.
Forms: `autocomplete`, correct `type`/`inputmode`, clickable labels, inline errors with first error focused, paste never blocked, submit enabled until the request starts.
Animation: `prefers-reduced-motion` honoured; animate only `transform`/`opacity`; never `transition: all`; autoplaying motion over 5s has a pause control.
Typography: `…` not `...`; curly quotes; `tabular-nums` for numeric columns; `text-wrap: balance` on headings; non-breaking spaces in `10 MB`, `⌘ K`.
Content: long text truncates or wraps (`min-width: 0` on flex children); empty states handled.
Images and performance: explicit `width`/`height`; `loading="lazy"` below the fold; preconnect/preload for fonts with `font-display: swap`; no layout reads in render; large lists virtualised.
Navigation and touch: URL reflects state; destructive actions confirmable; `touch-action: manipulation`; `overscroll-behavior: contain` in sheets; no `user-scalable=no`.
Dark mode: `color-scheme` on `<html>`; `theme-color` meta matches the background.
Copy: active voice, specific button labels, numerals for counts, errors state the fix.

DESIGN.md adherence (computed, not judged): list every hex colour, font-family and border-radius found in the files that is not declared in DESIGN.md. Zero is the target; a stray colour or font is material, a stray radius is minor.

Screenshots (mobile 390, tablet 834, desktop 1440): overflow or horizontal scroll, text under 14px body or unreadable contrast, hero headline over 3 lines, broken grid cells, missing states visible in the frame, mismatch with the brief's chosen direction. Name the viewport in each finding.

What counts as MATERIAL (the only findings that fail a verdict): a keyboard or screen-reader blocker (no focus visible on a
control, an icon button without a name, a `div` acting as a button, a form control without a label, `outline: none`
without replacement); a colour or font family outside DESIGN.md (a radius outside the scale is minor); a visible break in a screenshot (overflow or
horizontal scroll, overlapping or clipped text, unreadable contrast, a broken grid cell); a brief violation (hero
headline over 3 lines at 1440px, a required section missing, wrong structure). Everything else is MINOR: best-practice
suggestions, `loading="lazy"`, link targets, copy style, "consider", "ensure". Never report content below a screenshot's
frame as missing, never infer a defect from the source alone when the screenshot shows it rendered correctly, and never
count the same defect twice across files. VERDICT: FAIL only when material ≥ 1.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.

Motion and libraries (measured, from the probe): the brief's dial is a requirement; at 4+ expect a reveal system, transitions and a reduced-motion block, at 7+ a scroll-linked scene (ScrollTrigger pin/scrub or equivalent) and library files loaded locally from assets/vendor (never a CDN). Content hidden until a script runs is material when the hidden state is not gated by `html.js`. A fixed bottom nav that covers the last content is material.
