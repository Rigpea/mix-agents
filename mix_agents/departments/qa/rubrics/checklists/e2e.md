## End-to-end test checklist (distilled from Playwright docs `best-practices`, `locators`, `test-assertions`, `test-retries`, `trace-viewer`, `test-snapshots`, `ci` (Apache-2.0))

Scope
- E2E tests cover only high-value user journeys through the whole system (sign up, pay, the core workflow); everything else belongs lower in the pyramid. [Fowler; Playwright "Test user-visible behavior"]
- Each test MUST be isolated: its own browser context (the default per test), its own data, no dependence on another test's state. [best-practices "Make tests as isolated as possible"]
- MUST NOT test third-party sites or dependencies you do not control; mock or stub them at the network boundary. [best-practices "Avoid testing third-party dependencies"]

Locators
- MUST prefer user-facing locators: `getByRole` (with `name`) first, then `getByLabel`, `getByPlaceholder`, `getByText`, `getByTestId` for elements with no semantic handle; CSS/XPath tied to DOM structure are last resort. [locators "Quick Guide", best-practices "Prefer user-facing attributes"]
- SHOULD chain and filter locators (`.filter({ hasText })`) rather than build brittle selectors.

Assertions and waiting
- MUST use web-first, auto-retrying assertions (`await expect(locator).toBeVisible()`, `toHaveText`, `toHaveURL`); manual `expect(await ...)` on page state does not retry and flakes. [test-assertions]
- MUST NOT use fixed waits (`page.waitForTimeout`); wait for a condition (an assertion, `locator.waitFor`, a navigation). [best-practices]
- `expect.soft` MAY collect several checks in one journey; the test still fails at the end. [test-assertions "soft"]

Retries, traces, CI
- Retries MAY be configured on CI only (`retries` in config); a test that passed on retry is reported as flaky and triaged, never counted as a clean pass. [test-retries; strategy.md]
- MUST record `trace: 'on-first-retry'` (or `retain-on-failure`) so a failure ships its trace; the trace viewer is the debugging evidence. [trace-viewer, ci]
- MUST run on CI headless, pinned browser versions (`npx playwright install --with-deps` in the pipeline), with sharding/parallelism only after the suite is isolation-clean. [ci, best-practices "Run tests on CI"]

Visual regression
- Screenshot assertions (`toHaveScreenshot`) MAY guard layout of critical screens; baselines MUST be generated on the CI platform and reviewed; `--update-snapshots` without review is not evidence. [test-snapshots]
- The fleet's design department already screenshots pages at 390/834/1440 and runs a layout probe; E2E visual tests complement that, they do not replace the audit.

Evidence
- An E2E run records: command, browser and version, trace/screenshot artefacts on failure, pass/fail per journey, and the retry count.
