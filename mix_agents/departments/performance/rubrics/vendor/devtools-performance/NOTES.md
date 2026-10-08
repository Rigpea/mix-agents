# Chrome DevTools Performance panel: the live reference vs the archived copy

- Archived copies here: `site/en/docs/devtools/performance/index.md` and `.../reference/index.md` from
  GoogleChrome/developer.chrome.com @ 51dd7dd5 (repository archived; its LICENSE: content CC BY-SA 4.0, code samples Apache 2.0.
  ShareAlike: the checklists restate, they do not quote at length).
- Live page: https://developer.chrome.com/docs/devtools/performance/reference (read 2026-10-07; footer: Creative Commons
  Attribution 4.0 License, code samples Apache 2.0; no public source repository since the archive).

Facts from the live page (our wording):
- Two ways to record: "Record" for runtime performance of a running page, "Record and reload" for load performance.
- Capture settings include network throttling and CPU throttling applied while recording, and "Capture screenshots while
  recording" for a filmstrip.
- The Insights sidebar diagnoses LCP sub-parts, render-blocking requests, INP, layout-shift culprits and third-party code.
- The main-thread flame chart plus three tabular views: Call tree (top-down), Bottom-up (where time is actually spent),
  Event log (chronological). Tasks longer than 50 ms are flagged as long tasks.
- Profiles can be saved and loaded again for comparison.
