# Web Vitals: the live article vs the archived copy

- Archived copy here: `src/site/content/en/vitals/index.md` from GoogleChrome/web.dev @ a64d870f (repository archived; its LICENSE:
  content CC BY 3.0, code samples Apache 2.0). It predates the INP change (it still announces INP replacing FID "in March 2024").
- Live article: https://web.dev/articles/vitals (read 2026-10-07; page footer: Creative Commons Attribution 4.0 License for
  content, Apache 2.0 for code samples; no public source repository since the archive).

Facts from the live article (our wording, numbers exact):
- The three stable Core Web Vitals and their "good" thresholds: Largest Contentful Paint (LCP) 2.5 seconds or less;
  Interaction to Next Paint (INP) 200 milliseconds or less; Cumulative Layout Shift (CLS) 0.1 or less.
- The target is met when the 75th percentile of page loads, segmented across mobile and desktop, is within the threshold.
- INP replaced First Input Delay (FID): promoted from experimental to pending in 2023, a stable Core Web Vital in 2024.
- Field data (real users) comes from the Chrome User Experience Report (CrUX), PageSpeed Insights, Search Console and the
  `web-vitals` JavaScript library; lab data from Lighthouse and Chrome DevTools. INP cannot be measured in the lab (no real
  interactions): Total Blocking Time (TBT) is the lab proxy.
- Non-core Web Vitals (TTFB, FCP, TBT) are diagnostics for the core three, not targets in themselves.
