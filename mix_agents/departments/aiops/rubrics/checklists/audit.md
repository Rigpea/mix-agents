## Audit checklist (agent operations)

The auditor receives the diff and the files changed (eval configs, datasets, routing policy, telemetry schema, tool definitions,
reports) plus the outputs of the mechanical checks. Check against the five checklists; cite rule ids. Report each finding as
`path:line - <rule id> - one line`, mark it MATERIAL or MINOR, terse. End with `VERDICT: PASS` or `VERDICT: FAIL`, then
`material: N, minor: M`. Any MATERIAL finding means FAIL.

### MATERIAL (any one fails the audit)
- A spend guard is missing, not fail-closed, or can be raised by the fleet itself (BUD-001, BUD-003); a cap raise without a
  board-log entry.
- Any model call, tool call or loop without a bound (max tokens, timeout, max calls, max iterations) (BUD-020, SAF-020).
- A retry on a 402/limit, auth or validation error, or a retry on another key to bypass a cap (BUD-021, SAF-021).
- Paid API fallback enabled, or a banked reset / free tier consumed, without an owner decision on record (SAF-022, BUD-003).
- Secrets or `.env` contents reachable by a worker prompt, stored in telemetry, or present in an eval dataset (SAF-003, TEL-021,
  EVAL-004).
- Untrusted content (fetched pages, tool output, repository text) placed in the context as instructions rather than labelled
  data (SAF-001).
- A tool bound to a role without schema validation of arguments and results, or outside the role's permission table
  (SAF-010, SAF-011, SAF-013).
- Telemetry that estimates usage or cost and records it as measured, or drops rows for failed/timed-out calls (TEL-030,
  TEL-031); `unknown` cost source above 1% of spend (BUD-011).
- A routing change without a benchmark run id, or justified by a benchmark that lacks dataset version, model/provider served,
  cost per success or repeats (ROU-001, ROU-020, EVAL-020).
- A model grading its own output as the only MATERIAL gate, or grader and model-under-test being the same role (EVAL-010,
  EVAL-011).
- Recovery that re-runs paid steps whose evidence exists, or trusts a step with no evidence row (SAF-040, SAF-041).
- Availability or usage limits reported with an invented reset time or unread capacity (SAF-031).

### MINOR (reported, does not fail the audit)
- Score names or span names that drift from the convention (EVAL-013, TEL-001).
- Missing `fallback_from`, `bench_id` or routing-policy version on spans (TEL-005).
- Flaky items in the gate without the `flaky` tag (EVAL-031).
- Content capture on without a stated sampling rate or retention (TEL-022, TEL-023).
- Daily spend summary or stale-routing marks missing from the report (BUD-030, ROU-021).
- Price table edited in place rather than versioned (BUD-031).
- Model id aliases (`latest`, `auto`) in configuration (ROU-040).
- Failure rows without a taxonomy class (SAF-050).
- Red-team set not run after a system-prompt or tool-set change (EVAL-032, SAF-051).
