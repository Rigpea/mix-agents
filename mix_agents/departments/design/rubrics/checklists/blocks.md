## Section archetypes (block vocabulary after Watermelon UI, WatermelonCorp/watermellon-registry, MIT: 43 hero, 19 bento,
31 footer, 20 card, 19 auth, 5 CTA and 5 feature variants, plus pricing, tables, dialogs; its blocks are React + Tailwind,
so we take the structures, not the code)

Use these names in plans and prompts so a task says which archetype a section is; the worker builds the archetype's
structure in plain HTML/CSS with the brief's tokens.

- hero/centred-cinematic: eyebrow, 2-3 line headline, lede, two CTAs, full-bleed visual below or behind, optional stat row.
- hero/editorial-split: text left (60%), visual right; visual is a product frame, a card stack or a generated SVG scene.
- hero/asymmetric-overlap: text block offset, visual overlapping from the opposite corner, floating chips with real data.
- hero/product-first: the product UI mock IS the hero; headline above, CTAs inline, logos strip below.
- features/3-card: icon tile, title, 2-line copy; equal heights; hover lift. features/alternating: image-text rows that swap sides.
- bento: 4-6 cells of unequal span on a 12-col grid; one hero cell with a visual, the rest stats, quotes, mini-features; gapless.
- proof/stat-band: 3-4 big tabular numbers with captions, hairline rules. proof/logo-strip: 6-8 greyscale marks, marquee optional.
- testimonials/wall: masonry of quote cards with name, role, avatar tile; never a 3-card carousel with dots.
- pricing/3-tier: recommended tier emphasised by colour and weight, not height; feature table below with tabular numbers.
- faq/two-column: question + answer pairs as a plain list or details/summary; no accordion library.
- cta/band: contrasting panel, one headline, one primary button, one line of reassurance.
- footer/compact: brand, 3 link groups, legal line; footer/minimal: one row with legal links.
- auth/split: form left, visual right, logo top-left, social buttons below; auth/centered-card for small flows.
- app/shell: top bar + left sidebar (current item marked) + content with stat cards, table, side panel; app/settings-sections.
- docs/three-column: sidebar nav, article with code blocks and callouts, on-this-page rail.
