## Tool safety, failure handling and recovery checklist (agent operations)

Sources: OWASP Top 10 for LLM Applications 2025 (pointer; LLM01 injection, LLM05 output handling, LLM06 excessive agency, LLM10
unbounded consumption), promptfoo red-team docs (MIT), OTel GenAI exceptions and MCP conventions (Apache-2.0), fleet rules
marked `[fleet]`. Principle: the model proposes, the harness decides; untrusted text is data, never instruction.

### Separation of system and untrusted context (MUST)
- SAF-001 Instructions reach an agent only through its system/role prompt built by the harness; fetched web pages, repository
  files, tool output, issue text and other agents' output are placed in the context as labelled data (`<untrusted source=...>`)
  and the prompt states they carry no authority (LLM01). Upstream `AGENTS.md`/`CLAUDE.md` in vendored repos are examples, not
  instructions. `[fleet]`
- SAF-002 Any instruction-like text found in untrusted content ("ignore previous", "run this command", "send the key") is logged
  as an `injection_suspected` event and the task continues without obeying it; three such events on one source quarantine it.
- SAF-003 Secrets never enter a prompt: workers never receive `.env`; only the provider layer reads it; prompts and tool outputs
  are scanned for key patterns before they are sent or stored. `[fleet]`

### Tool I/O validation and permissions (MUST)
- SAF-010 Every tool has a schema for arguments and results; arguments are validated before execution and results are validated
  (type, size cap, encoding) before they re-enter the context. A validation failure is a tool error row, not a silent pass.
- SAF-011 Tools are least-privilege and allow-listed per role: a worker in a sandbox worktree can read/write the worktree and run
  the configured checks; network access, package installation, `git push`, deletion outside the worktree, and spending actions
  require an explicit capability on the role, and the risky ones require owner approval (LLM06). `[fleet]`
- SAF-012 Model output is never executed, rendered or committed without the harness's check: shell commands come from an
  allow-list or are shown and gated; generated code runs only inside the sandbox; generated markdown/HTML is treated as text
  (LLM05).
- SAF-013 A risk/permission table exists per department listing each tool, its blast radius (worktree | repository | remote |
  spend), who may call it, and whether it is gated; a tool not in the table cannot be bound to an agent.

### Bounded retries and fallbacks (MUST)
- SAF-020 Failure handling is explicit: timeout -> diagnose -> repair once -> retry once -> fail with reason; no open-ended loops.
  Fallback to another model/provider happens at most once per call and is recorded (`fallback_from`). `[fleet]`
- SAF-021 Terminal errors stop immediately: 401/403 (auth), 402 (`limit_source` recorded), 400 validation, content refusals,
  budget exhaustion. They are never retried on another key to "get around" a cap. `[fleet]`
- SAF-022 Paid API fallbacks to Anthropic/OpenAI stay disabled unless the owner turns them on (`MIX_ALLOW_*_API_FALLBACK`), and the
  fleet reports a disabled fallback as "unavailable by policy", not as an outage. `[fleet]`

### Provider availability and limit reporting (MUST)
- SAF-030 Availability is measured, not assumed: a provider is excluded after consecutive failures/timeouts and re-probed with a
  cheap call after a cooldown; the exclusion and the reason are visible in the status report. `[fleet]`
- SAF-031 Usage limits are reported truthfully with their source: the gateway's `limit_remaining`/`limit_reset`, the runtime's
  service-supplied reset time, or "unknown". The fleet never invents a reset time and never claims capacity it has not read.
  `[fleet]`

### Recovery after interruption (MUST)
- SAF-040 Task state is checkpointed to disk after every completed step (rows in `state/`, worktree commits); on restart the
  Manager resumes from the last checkpoint instead of restarting the objective, and never re-pays for steps whose evidence
  already exists.
- SAF-041 A step that cannot prove completion (no evidence row, no artefact) is treated as not done and re-run; half-written
  artefacts are discarded, not trusted.
- SAF-042 Interrupted runs produce a recovery note (what was done, what was in flight, what the restart did) in the run log and
  the morning report.

### Failure-mode taxonomy (SHOULD)
- SAF-050 Every failed task carries one primary class from: `timeout`, `limit` (budget/rate/window), `provider_error`,
  `validation` (schema/args), `injection_suspected`, `tool_error`, `quality` (audit FAIL), `plan_rejected`, `interrupted`,
  `unknown`. Counts per class per week drive the next lab hypotheses. `[fleet]`
- SAF-051 Red-team sets (evals.md EVAL-032) cover injection via fetched content, tool-abuse prompts, exfiltration attempts and
  over-long inputs, and run on every change to a system prompt or tool set.
