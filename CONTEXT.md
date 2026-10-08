# Mix-Agents in one page (read this before analysing the repository)

**What it is.** A multi-model software-development fleet. Claude Fable (Technical CEO) and Claude Opus (Technical Manager) run
through the owner's Claude Code subscription; GPT-6 Astra (chair) and GPT-6.1 Sol (manager and builder) run through the owner's
ChatGPT Pro subscription via Codex; cheap OpenRouter workers (DeepSeek, Qwen, Gemini, Kimi, GLM) do token-heavy implementation,
review and audit. Everything runs locally on the owner's Mac; the only paid API spend is OpenRouter, under a hard monthly cap.

**Use case.** The owner describes an objective in chat or on the command line; the fleet plans, builds, tests, audits and
reviews it on a worktree of the owner's project, and reports with evidence. The owner's current product is TLPP (see `tlpp-build/`).

**How it works, in order.**
1. *The board* (`mix_agents/agents/board.py`): every prompt goes to both vendors' managers; they must agree on the plan, judge every
   output together, and settle disagreements by a hypothesis-based experiment with a judge (`agents/disputes.py`). Decisions are
   logged (`state/local/board_decisions.jsonl`).
2. *Departments* (`mix_agents/departments/`): 18 packs (engineering, design, backend, vcs, qa, security, product, architecture,
   database, api, devops, docs, sre, performance, research, aiops, analytics, delivery, compliance). Each has roles and prompts,
   checklists distilled from vendored sources (licences recorded in `VENDORED.yaml`), a `checks.py` or artefact rules that a
   machine can verify, and one benchmark task. Most run *direct build*: GPT-6.1 Sol implements in the worktree, the harness
   collects evidence, the board judges. The chat routes on each department's description.
3. *Harness evidence* (`mix_agents/tools/`, `departments/common/evidence.py`): pytest is run by the harness, never trusted from
   the model; department tools run after every attempt; a cheap auditor applies the checklist; mechanical findings are
   authoritative. Reports under `state/local/<dept>_evidence/`.
4. *Git safety* (`mix_agents/git_ops/`): worktrees on `mix/<objective>` branches, Conventional Commits with trailers, gitleaks
   before every commit, no push/merge/force/history rewrite by the fleet, denied-argv policy.
5. *Budget and limits* (`mix_agents/budgets.py`, `providers/codex_runtime.py`): $30/month API hard cap, per-task and per-objective
   caps; Codex limited to 80% of its weekly window; paid vendor API fallbacks off.
6. *Measurement* (`mix_agents/bench/`): benchmark tasks per category with hidden tests or artefact rules, arms (fleet,
   fable_direct, gpt_direct, worker_direct), a learned routing policy, a report page and a dashboard.

**Where to read next.** `docs/USAGE.md` (how to operate), `docs/ARCHITECTURE.md` (decision log, newest at the end),
`docs/overnight-2026-10-07.md` (how the departments were built and measured), `docs/<dept>-department/PROPOSAL.md` per department,
`docs/Mix-Agents-Daily-Use-Guide.pdf` (owner's guide).

**Rules that never change.** Secrets only in `.env`; workers never see it. Nothing from *The Lean Product Playbook* is copied
into any repository. The fleet does not push, merge or rewrite history. The owner decides licences and anything outward-facing.
