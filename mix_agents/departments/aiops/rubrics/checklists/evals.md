## Evaluation checklist (agent operations)

Sources: promptfoo docs (configuration/guide, reference, getting-started; MIT), Langfuse evaluation docs (overview, offline/online,
datasets, experiments data model, scores; MIT), fleet rules marked `[fleet]`. The unit of quality is a *verified successful task*:
a task counts as a success only when its evidence (tests, checks, audit) says so, never because the model said "done".

### Datasets (MUST)
- EVAL-001 Every capability the fleet routes (coding, debug, visual, eval, audit, plan) has a versioned eval dataset: items with
  `input`, `expected` (or a rubric), `metadata.tags`, and a stable `id`. Datasets live in the repository, not in a vendor UI only.
- EVAL-002 Items come from real failures first: every MATERIAL audit finding, every dispute lab record and every rejected plan
  becomes a dataset item (or a documented decision not to add it) within the next session. `[fleet]`
- EVAL-003 Datasets are split by purpose: smoke (fast, every change), regression (every failure ever fixed), and benchmark (held
  out, used for routing decisions). Benchmark items are never used as few-shot examples in prompts.
- EVAL-004 No eval item contains secrets, customer data or personal data; synthetic or redacted inputs only (see telemetry.md).

### Assertions and scoring (MUST)
- EVAL-010 Deterministic assertions first (tests pass, file exists, JSON schema valid, contains/regex, cost <= X, latency <= Y);
  model-graded assertions (`llm-rubric`, similarity, factuality) only where a deterministic check is impossible, and never as the
  sole MATERIAL gate.
- EVAL-011 A model grader is a different model (or at least a different key/role) from the model under test, has a written rubric
  with the pass threshold, and its verdict is logged with the rubric version. The board's "no self-marking" rule applies. `[fleet]`
- EVAL-012 Each assertion declares a `weight` and whether failing it is MATERIAL (blocks) or MINOR (reported). The composite score
  is reported alongside the pass rate; neither replaces the other.
- EVAL-013 Scores are typed (numeric 0..1, boolean, or categorical) and named consistently across runs; a score name never
  changes meaning without a new name.

### Runs and comparison (MUST)
- EVAL-020 Every run records: dataset id + version, prompt/config version (git sha), model id and served provider, parameters
  (temperature, max tokens), date, total cost, per-item latency, and the harness version. A run without these is not comparable
  and is discarded.
- EVAL-021 Model comparison uses the same dataset, same assertions, same grader, at least two repeats when temperature > 0, and
  reports pass rate, mean score, p50/p95 latency and **cost per verified successful task** (total cost / successes). The
  cheapest model that meets the quality bar wins; "best score" alone never decides routing.
- EVAL-022 A change to a prompt, model, routing rule or tool definition runs the smoke set before merge and the regression set
  before it affects routing (see routing.md). A regression of any MATERIAL item blocks.
- EVAL-023 Online evaluation (scores on production traces) is sampled and labelled as such; it informs, it never replaces, the
  offline gate. Online scores that disagree with offline results produce a dataset item and a lab hypothesis. `[fleet]`

### Hygiene (SHOULD)
- EVAL-030 Results are stored as files the fleet can diff (JSONL/CSV) under `state/` or `bench/`, with a one-line summary in the
  run log; dashboards are derived views.
- EVAL-031 Flaky items (pass rate between 20% and 80% across repeats) are tagged `flaky` and excluded from the gate until fixed or
  rewritten; the tag count is reported.
- EVAL-032 Red-team (adversarial) sets exist for every agent that reads untrusted content: prompt injection, tool-abuse, data
  exfiltration, over-long inputs. They run on every change to the system prompt or tool set (see safety.md).
