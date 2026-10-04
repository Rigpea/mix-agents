## Motion libraries: when to use which (vendored copies in design/vendor/, never a CDN)

The brief's motion dial decides the toolset. Everything below ships with the sandbox under `design/vendor/`; copy what
you use into the project's `assets/vendor/` and load it with `<script defer>` before the project's own script. Content
must be visible without JavaScript (hidden start states only under `html.js`), and one `prefers-reduced-motion` block
disables it all.

| Dial | Toolset | Why |
|---|---|---|
| 1-3 | none beyond state transitions | the brief asked for calm |
| 4-6 | motion pack (CSS + IntersectionObserver) | reveals, counters, hover; no dependency |
| 7-8 | + GSAP core + ScrollTrigger (+ SplitText, DrawSVG) + Lenis | scroll-linked scenes, pinned sections, scrubbed timelines, text reveals, smooth scroll |
| 9-10 | + Vanta (WebGL) or a canvas scene behind the hero, + MotionPath/MorphSVG/Flip | ambient 3D backgrounds, orbiting shapes, morphing blobs, layout transitions |

### GSAP 3.15 (standard no-charge licence: all plugins free for commercial use; AI-generated code allowed)
- Register once: `gsap.registerPlugin(ScrollTrigger, SplitText, DrawSVGPlugin)`.
- Scroll reveal batch: `ScrollTrigger.batch('.reveal', { onEnter: b => gsap.to(b, { opacity: 1, y: 0, stagger: .08, duration: .7, ease: 'power3.out' }) })` with `gsap.set('.reveal', { opacity: 0, y: 24 })` only under `html.js`.
- Pinned hero scene: `gsap.timeline({ scrollTrigger: { trigger: '.hero', start: 'top top', end: '+=120%', pin: true, scrub: 1 } })` then `.to('.sphere', { y: -140, rotation: 20 }, 0).to('.ring', { x: 120, rotation: -40 }, 0).to('.hero h1', { scale: .92, opacity: .6 }, .3)`.
- Parallax layers: `gsap.to('[data-depth]', { y: (i, el) => -el.dataset.depth * 100, ease: 'none', scrollTrigger: { trigger: '.hero', scrub: true } })`.
- Horizontal rail: pin a section and `gsap.to('.rail', { x: () => -(rail.scrollWidth - innerWidth), ease: 'none', scrollTrigger: { pin: true, scrub: 1, end: () => '+=' + rail.scrollWidth } })`.
- SplitText headline: `const s = new SplitText('.hero h1', { type: 'words,chars' }); gsap.from(s.chars, { yPercent: 110, opacity: 0, stagger: .02, duration: .8, ease: 'power4.out' })` (wrap lines with `overflow: hidden`).
- DrawSVG scribbles: `gsap.from('.scribble path', { drawSVG: '0%', duration: 1.1, ease: 'power2.inOut', scrollTrigger: '.hero' })`.
- Pile physics feel: `gsap.from('.pile .pill', { y: -220, rotation: () => gsap.utils.random(-40, 40), opacity: 0, stagger: { each: .06, from: 'random' }, ease: 'bounce.out', duration: 1.1, scrollTrigger: { trigger: '.pile', start: 'top 75%' } })`.
- Counters: `gsap.to(obj, { val: end, duration: 1.2, ease: 'power1.out', onUpdate: () => el.textContent = fmt(obj.val), scrollTrigger: el })`.
- MotionPath for orbiting chips: `gsap.to('.chip', { motionPath: { path: '#orbit', align: '#orbit', alignOrigin: [.5, .5] }, duration: 18, repeat: -1, ease: 'none' })`.
- Flip for filters/layout changes: `const st = Flip.getState(items); reorder(); Flip.from(st, { duration: .6, ease: 'power2.inOut', stagger: .02 })`.
- Always `ScrollTrigger.refresh()` after fonts/images settle; `matchMedia` for mobile: `gsap.matchMedia().add('(min-width: 900px)', () => { ...pinned scenes... })`, simpler reveals below 900px.
- Never animate width/height/top/left; use x/y/scale/rotation/opacity (GSAP transforms). Pin only sections that earn it.

### Lenis 1.3 (MIT): smooth scroll that stays accessible
- `const lenis = new Lenis({ lerp: .1, smoothWheel: true }); lenis.on('scroll', ScrollTrigger.update); gsap.ticker.add(t => lenis.raf(t * 1000)); gsap.ticker.lagSmoothing(0);` and include `lenis.css`.
- Skip it when the user prefers reduced motion (`if (!reduce)`), keep native anchors working (`lenis.scrollTo(hash)`), never trap focus or keyboard scrolling.

### Vanta (MIT, needs three r134): ambient WebGL backgrounds for dial 9-10 heroes only
- `VANTA.NET({ el: '#hero-bg', color: 0xd946ef, backgroundColor: 0x08090e, points: 9, maxDistance: 22, mouseControls: true, touchControls: false })`; effects: NET, FOG, WAVES, HALO, GLOBE, TOPOLOGY, DOTS, RINGS, BIRDS, CELLS, CLOUDS.
- Rules: colours from DESIGN.md as hex numbers; one effect per page; destroy on `pagehide`; do not load on `prefers-reduced-motion`, on `(max-width: 900px)` or when `navigator.hardwareConcurrency < 4` (show the static gradient instead); keep it behind the content with `pointer-events: none` and a readable overlay.

### react-bits (MIT + Commons Clause: ideas only, components are not redistributed)
Concept vocabulary to reproduce in CSS/GSAP when the brief wants it: Aurora / Beams / LightRays / GradientBlinds backgrounds
(layered gradients + blur + slow keyframes), DotGrid / GridMotion (SVG pattern + pointer displacement), Particles / Ballpit
(canvas), StarBorder / ElectricBorder (conic-gradient border animation), GlareHover / Magnet / ClickSpark (pointer-driven
transforms), LogoLoop (marquee), Ribbons / Strands (SVG paths with DrawSVG), ScrollExpand / GradualBlur (ScrollTrigger scrub),
PixelTransition / HalftoneReveal (masks). Name the concept in the task; build it with the tools above.
