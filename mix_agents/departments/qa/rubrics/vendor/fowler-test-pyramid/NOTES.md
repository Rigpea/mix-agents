# Martin Fowler / Ham Vocke, "The Practical Test Pyramid" (notes only)

URL: https://martinfowler.com/articles/practical-test-pyramid.html
Licence: copyright martinfowler.com (Ham Vocke), no licence displayed on the page (checked 2026-10-07). Not vendored; the
argument is restated below in our own words. Nothing is quoted.

Summary (12 points)
1. Tests come in layers of different granularity: many small fast unit tests, fewer coarser integration/service tests, very few
   end-to-end tests. The higher the layer, the fewer the tests.
2. A unit test checks one isolated unit of behaviour; external dependencies are replaced by test doubles so the test is fast
   and deterministic.
3. Do not unit-test trivial code (getters/setters) or private methods; a private method that "needs" a test is a design smell.
4. Integration tests prove that the application talks correctly to one external thing at a time (database, HTTP API,
   filesystem); run that thing locally (container) rather than hitting shared or production systems.
5. Contract tests (consumer-driven) keep provider and consumer agreements honest and catch breaking changes before deployment.
6. End-to-end tests cover only high-value user journeys through the whole system; they are slow, expensive and the most
   flaky, so keep them few.
7. Test observable behaviour ("given x and y, the result is z"), not implementation structure; tests coupled to internals break
   on every refactor without finding bugs.
8. Test code deserves the same care as production code: readable, no duplication, no sloppiness because "it is only a test".
9. Delete tests that add no confidence: a high-level test that merely duplicates a lower-level one is a maintenance cost.
10. Order the pipeline by speed and feedback: fast unit tests first, slow end-to-end tests last.
11. The two things to keep from Cohn's pyramid: write tests at different granularities, and the higher the level the fewer
    the tests.
12. Flakiness and slowness are costs to be managed by moving coverage down the pyramid, not by retrying until green.
