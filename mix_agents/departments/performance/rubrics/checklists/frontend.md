## Frontend performance checklist (distilled from web.dev Web Vitals (CC BY 4.0), Lighthouse `docs/scoring.md` and `docs/variability.md` (Apache-2.0), the DevTools performance reference (notes); fleet-only rules marked [fleet])

Metrics and thresholds
- Core Web Vitals at the 75th percentile, mobile and desktop separately: LCP <= 2.5 s, INP <= 200 ms, CLS <= 0.1 ("good"); INP replaced FID in 2024; TTFB, FCP and TBT are diagnostics [web.dev vitals].
- Field data from CrUX / PageSpeed Insights / Search Console / the `web-vitals` library is the truth for user experience; lab data (Lighthouse, DevTools) is for diagnosis and regression gates [web.dev vitals].

Lighthouse
- Run with `npx lighthouse <url> --output json --output html --output-path ...` (Lighthouse 12.8.2 runs via npx here; Chrome is present); the Performance score is a weighted blend of the metrics (weights on developer.chrome.com); Best Practices audits are equally weighted (~6 points each); Accessibility is a weighted average (v7 weights in `docs/scoring.md`) [Lighthouse scoring].
- Scores vary: page nondeterminism, local and tier-1 network, web-server load, client hardware, resource contention and browser nondeterminism; simulated throttling mitigates most of it, DevTools throttling less [Lighthouse variability].
- MUST gate on the median of >= 5 runs (lighthouse-ci marks a representative run) on adequate, quiet hardware; MUST NOT run several Lighthouse instances at once; MUST keep the throttling preset and the page version fixed between compared runs [Lighthouse variability].

Rules for pages and assets
- MUST give images and embeds explicit `width`/`height` or `aspect-ratio` (CLS); MUST NOT inject content above existing content after load without reserving space [web.dev CLS; design frontend checklist].
- SHOULD preload the LCP image/font, avoid render-blocking scripts and stylesheets in `<head>` (defer/async, critical CSS), keep third-party scripts out of the critical path (DevTools Insights: render-blocking requests, third parties) [DevTools notes; web.dev LCP].
- SHOULD keep long tasks under 50 ms by splitting work, yielding to the main thread and moving heavy work off it (INP/TBT) [DevTools notes].
- MUST set a route-level budget (compressed JS/CSS bytes, image bytes, font count) and fail the gate when it regresses; MUST honour `prefers-reduced-motion` (the design department's audit already checks it) [fleet; budgets.md].

Evidence
- A Lighthouse JSON per compared run, the median scores, the Web Vitals values, the throttling preset and the commit; a DevTools profile for any INP/long-task fix [fleet].
