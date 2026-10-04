## Motion checklist (motion dial 4-10; patterns after Motion Primitives, ibelick/motion-primitives, MIT)

The brief's motion dial is a requirement, not a mood. The audit measures it: a page with motion ≥ 4 in the brief and no
reveal system, no animated elements, or no reduced-motion block fails as a brief violation.

Dial 4-6 (measured): scroll reveal on sections and cards (IntersectionObserver adds `.is-visible`; fade + 12-16px rise,
500-700 ms, 60-90 ms stagger, once); hover lift 2-4 px with a 220 ms transition; underline scribbles that draw themselves;
counters on proof numbers.

Dial 7-10 (expressive): everything above plus slow drift on decorative shapes with pointer parallax; text effects per word
on the hero headline; a pill pile or marquee that enters with staggered rotation; a bottom nav that highlights the current
section; a scroll-progress bar; optional pinned or scroll-linked sections.

Rules: hidden start states (opacity 0 before reveal) apply only under an `html.js` class that the script adds first thing, so content is visible without JavaScript and in every screenshot; `transform`, `opacity`, `filter: blur` and `stroke-dashoffset` only; never animate width, height, top or left; never
`transition: all`; durations 150-700 ms for state changes, 10-20 s for ambient drift; `will-change` only on drifting
shapes; one `@media (prefers-reduced-motion: reduce)` block that disables every animation and shows final states; nothing
autoplays for more than 5 s without a pause control unless it is ambient decoration.

The ready-made recipes are in `motion.css` and `motion.js` next to this file: copy what you use into the project's own
files (never link to this directory), keep the class names or rename consistently.
