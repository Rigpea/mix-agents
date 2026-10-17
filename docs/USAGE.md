# Using Mix-Agents

Mix-Agents is a software-development fleet: Claude Fable 5.1 and Opus 5.5 (your Claude Code subscription) only plan,
review and decide; cheap API models (OpenRouter: DeepSeek, Qwen, Gemini) do the token-heavy work; a local budget guard
caps every dollar. Everything below is measured, not assumed; see `docs/report/index.html` for the numbers.

## 1. One-time setup

```bash
cd ~/Desktop/mix-agents
uv sync                                   # Python deps (Google ADK, Claude Agent SDK, FastAPI)
claude --version                          # Claude Code must be installed and logged in (subscription, no API key)
codex login status                        # Codex (ChatGPT plan) must be logged in too: the GPT seats on the board use it
cp .env.example .env                      # then store keys WITHOUT pasting them into a terminal or chat:
scripts/store_secret.sh OPENROUTER_KEY_CODING   # copies the key from your clipboard into .env and clears the clipboard
```

Keys in `.env` (all OpenRouter, prepaid, each capped monthly at the gateway): `OPENROUTER_KEY_CODING`, `_DEBUG`,
`_VISUAL`, `_EVAL`, plus `OPENROUTER_MANAGEMENT_KEY` for key administration. Never put an Anthropic API key in `.env`;
Fable/Opus/Sonnet come from Claude Code. If one is present in your shell, run commands with
`env -u ANTHROPIC_API_KEY env -u CLAUDECODE uv run python scripts/fleet.py ...` so no paid fallback can happen.

Budget caps live in `.env` and are enforced locally before every call:

```
MIX_BUDGET_HARD_CAP_USD=15.00           # API spend per calendar month (ledger is the source of truth; was $5 all-time until 2026-10-07)
MIX_BUDGET_PER_OBJECTIVE_CAP_USD=1.00   # per build request
MIX_BUDGET_PER_TASK_CAP_USD=0.25        # per worker task
```

Gateway caps: `uv run python scripts/openrouter_admin.py list` / `setlimit mix-agents-coding 10`. Nothing can spend
past either cap; a capped objective stops with a resumable id and a receipt.

## 1b. The board: Claude and Codex decide together (since 2026-10-07)

Every prompt is decided by two model families. The managers (Opus via Claude Code, GPT-6.1 Sol via Codex) must agree on
the task plan before any worker starts, must both accept each worker output, and must both sign off the integrated result;
the chairs (Fable, GPT-6 Astra) arbitrate splits and Fable has the last word. Questions are checked by both managers after
the cheap draft. Workers never decide anything. `config/policies.yaml` `consensus:` holds the knobs (`scope: all | builds`,
`max_rounds`, `strict`, `codex_turns_per_objective`); `config/capabilities.yaml` `runtimes:` names the seats and the Codex
window cap (80% of the weekly window, owner's decision).

- If one vendor is usage-limited (or the Codex cap is reached) the decision is taken by the other and recorded as
  `single_vendor`; `strict: true` waits instead. With no Codex seat configured the pipeline behaves exactly as before.
- Receipts print a `board` line per prompt (`plan=unanimous, review=unanimous, sign_off=arbitrated ...`); objective replies
  list the board outcomes; `fleet.py status` shows the Codex weekly window, the local cap and banked resets (never consumed
  automatically).
- Benchmark: `fleet.py bench --arms fleet,gpt_direct,gpt_astra_direct ...` measures GPT alone next to the board pipeline.

### Working on a project with the board (checklist)

1. `codex login status` and `claude --version` once; `uv run python scripts/fleet.py status` shows the API budget for the month,
   the Codex weekly window (local cap 80%) and any usage-limited runtime.
2. `uv run python scripts/fleet.py chat --repo /path/to/project` and ask in plain words. Questions: a cheap draft, then both
   managers check it (2 to 4 minutes for long answers). Builds: the board agrees on a plan, workers implement in a worktree on a
   `mix/<id>` branch, both managers review every task and sign off the result. The reply lists the board outcomes.
3. Review the branch (`git -C /path/to/project log --oneline mix/<id>`, `git diff main...mix/<id>`) and merge when satisfied; the
   fleet never touches your checkout.
4. Read the evaluations: `uv run python scripts/fleet.py decisions --last 30` (or `--objective obj-xxxx`, `--stage evaluate`).
   Every decision records what was evaluated (objective, task title and prompt head, or question and draft), each seat's position
   (plan keys, verdict/score/feedback, approve/concerns, correction), the rounds, the outcome (unanimous / arbitrated /
   single_vendor with the reason, e.g. a timeout diagnosis), and what was decided. File: `state/local/board_decisions.jsonl`.
5. Where every other evaluation lives: benchmark runs with score, scorer and judge detail in `state/local/bench_results.jsonl`
   (caveats in `config/bench_notes.yaml`); worker verdicts and scores per execution in `state/local/telemetry.sqlite3`
   (dashboard "Measured outcomes" and "Board decisions"); design audits and screenshots in `state/local/design_evidence/`.
5b. Disagreements are settled by experiment, not argument. When the two managers still disagree about a worker's output after
   reconsidering, each states one falsifiable claim about the work and writes a small pytest proof with its prediction; the judge
   (Fable, else any chair) validates both designs; the harness runs them in the task's sandbox (under `_dispute/`, removed
   afterwards); the judge concludes from the raw results and gives the verdict. `uv run python scripts/fleet.py disputes` prints
   the lab record: question, hypotheses and predictions, judge's design review, run command, each experiment's outcome and
   whether its prediction held, conclusion, and the output that resolved the argument. File: `state/local/disputes.jsonl`.
   Inconclusive experiments (nothing runnable, judge rejects both) fall back to the chairs' arbitration as before. Knobs:
   `consensus.disputes` in policies.yaml. The decision log marks these `resolved_by_experiment` and, for splits settled by
   reconsideration, records both seats' first-round positions and who changed their mind.
6. Timeouts: a runtime call that exceeds 20 minutes (60 for implementation) is diagnosed (Codex limits read, Claude probe),
   repaired (fresh Codex client) and retried once with 1.5x the time; the terminal prints TIMEOUT / DIAGNOSIS / REPAIR lines. A
   second timeout fails that seat only; the other seat decides and the decision log says why.

## 2. Daily use: the chat entry point

```bash
uv run python scripts/fleet.py chat --repo /path/to/your/project
```

- Questions are answered by the cheap tier, verified for material errors, with maths computed in a scratch sandbox.
  Design questions route to Opus because the benchmark measured the cheap tier as not good enough there.
- Design build requests (pages, screens, components, styling) go to the design department when the repository has a DESIGN.md; without one the reply points you to `fleet.py design` first.
- Build requests ("add X with tests", "fix Y", "refactor Z") open an objective: Opus writes a plan, Fable (the CTO)
  reviews it before anyone starts (medium and large), cheap workers implement in a git worktree of your repo (never
  your checkout), the harness runs your tests after every task, a cheap screener filters obvious rejections and Opus
  evaluates every accepted task, Fable guides any task that is still failing from its second attempt on and diagnoses
  integration failures before a re-plan, the whole suite runs at the end, and you get a branch name plus a receipt.
- Every prompt prints a receipt: calls, tokens and API dollars per model, nominal subscription cost, which models ran.
- One-shot: `fleet.py chat --repo PATH -p "your prompt"`.

Objectives directly:

```bash
uv run python scripts/fleet.py objective "Add a Stack class in stack.py with tests" --repo PATH --profile small
uv run python scripts/fleet.py objective --resume obj-12345678 --repo PATH      # continue after a cap or a limit
```

Profiles bound the work: `small` (4 tasks, $0.50), `medium` (8 tasks, $2.00, 2 tasks in parallel), `large` (16 tasks,
$6.00, 3 in parallel). The objective cap is always the lower of the profile and your `.env`.

## 2b. Design: the interview that produces DESIGN.md

```bash
uv run python scripts/fleet.py design --repo /path/to/your/project        # opens http://127.0.0.1:8765/design/<id>
uv run python scripts/fleet.py design --resume dsn-xxxxxxxx                 # continue a session later
```

The browser page walks a decision tree and shows a rendered sample before every question: what you are designing
(marketing page, app, mobile, redesign), references (URLs captured with headless Chrome, screenshots you upload, or the
code already in the repo; a cheap vision model turns each into tokens and a "Taste DNA"), a style direction (catalogue
of 74 real design languages rendered live, your own reference first), three dials with low/high samples (variance,
density, motion) plus theme, constraints (stack, fonts, brand colours, accessibility, viewports, no-go list), and a
final page to approve. Approval writes `DESIGN.md` (Stitch format: token front matter plus the sections workers read),
`design/brief.json` and `design/preview.html` into the repo. Optionally the design lead (Opus) rewrites the prose
sections; its answer is validated (front matter and palette frozen) and rejected rewrites are kept beside the session
for inspection. The terminal prints the paths and a receipt (extraction calls cost cents; the lead pass is subscription).

A **video** works as a reference too (owner's direction 2026-10-08): upload an mp4/webm/mov or paste the URL of a page that
carries a `<video>`; the interview pulls the largest variant, takes frames at scene changes (they appear as uploaded images),
measures a motion profile (level, share of time moving, burst lengths) that pre-sets the motion dial, and the describer writes
the animation choreography into DESIGN.md's Motion section as the feel to re-create on our own pages, never artwork to copy.
First real run: the hairline isometric video measured level 4/10, 47% of the time moving, 750 ms bursts, for $0.012.

## 2c. Design: building from the brief

```bash
uv run python scripts/fleet.py objective "Build the home page from DESIGN.md: index.html + style.css ..." \
    --repo /path/to/your/project --profile small --department design
```

A design objective runs the same loop as engineering with the design pack: Opus decomposes (one task per page or
component group, every task reads DESIGN.md first), cheap frontend workers build in a worktree, and instead of pytest
the harness audits every task: three-viewport screenshots, mechanical DESIGN.md adherence (any hex colour, font family
or radius not in the brief is a material finding), and the cheap vision auditor applying the Web Interface Guidelines
checklist to the changed files and the screenshots (`file:line` findings, VERDICT, material/minor counts). Opus
evaluates every accepted task against the audit; a FAIL verdict or a stray colour sends the task back with the findings.
The final integration pass audits every page. Audits and screenshots are written to
`state/local/design_evidence/<objective>/<task>/<attempt>/` (never into your branch) and can be browsed at
`http://127.0.0.1:8765/design/evidence`. When an attempt fails its audit, the next attempt runs on a vision-capable worker
with the desktop and mobile screenshots attached, so layout problems get fixed by a model that can see them. Stray radii
are reported but do not fail an audit; stray colours and fonts do.

## 2d. Design: craft tools, judging and the lead pass

- Workers get `make_svg` (Haikei-style blobs, waves, blurry gradients, scatters, low-poly, in DESIGN.md colours only) next
  to `check_layout` and `check_tokens`; when the brief's motion dial is 4 or more the sandbox receives a framework-free
  motion pack (`design/motion/motion.css`, `motion.js`: scroll reveal, text effects, counters, parallax drift, glossy CSS
  shapes, pill pile, marquee, draw-on scribbles) and the audit measures motion (reveal system, transitions, animations,
  reduced-motion block). Section archetypes for plans are in the design pack's `blocks.md`.
- Motion dial 7+ also ships vendored GSAP 3.15 (all plugins, standard no-charge licence), Lenis and Vanta into the sandbox
  (`design/vendor/`) with `libraries.md` (when to use which, recipes, rules); the audit then expects a scroll-linked scene.
- `fleet.py bench --categories uidesign --arms worker_direct --worker-model MODEL [--worker-key ENV]` measures one model on the
  design tasks; rows are labelled `worker_direct:<model>` so `learn` and the report keep them apart.
- `scripts/design_judge.py --repo DIR --ref IMG... --pages ...`: the design lead scores fidelity to reference images and
  taste from final-state screenshots (secondary, subjective; about $0.2 nominal).
- `scripts/design_lead_pass.py --repo DIR --brief "..." [--ref IMG...]`: Opus works directly in the repo on the parts that
  need craft (hero, shapes, motion) with the checks as commands; review the diff and commit. Measured on PromoPlay: $3.6
  nominal, fidelity 3/6 -> 5/6, taste 2/4 -> 3/4.

## 2e. Backend: APIs, services, data layers

```bash
uv run python scripts/fleet.py objective "Add POST /payments with Stripe-style idempotency and tests" --repo PATH --profile small --department backend
```

The chat routes API, service, database, auth, job and observability requests to the backend department on its own. Backend runs in
direct-build mode: the whole objective goes to GPT-6.1 Sol (Codex, `codex_builder`) working in the worktree, test-first, with no
decomposition; the harness audits the result and both managers judge it (that review is the sign-off); a rejection returns to the builder
with both managers' feedback. Guidance the builder receives
names building blocks from the department's pattern vocabulary (cursor pagination, problem details, idempotency key store, API-key
or JWT auth, ownership checks, expand/contract migrations, outbox, health/readiness, OTel, settings, ADR); architecture-level
choices produce a `docs/adr/NNNN-<slug>.md` in MADR format in the same task. After every attempt the harness runs the tests, a
static security scan, an OpenAPI export with Spectral, a Schemathesis contract run and the ADR check, then the cheap auditor applies
the checklists; the report is under `state/local/backend_evidence/`. Workers have `check_backend` to run the same checks first.
Rules and their sources: `mix_agents/departments/backend/rubrics/checklists/`, `VENDORED.yaml`, `docs/backend-department/PROPOSAL.md`.

## 2f. Version control: what the Git Manager does to your repository

Every objective runs in a worktree on `mix/<objective-id>`; your checkout is never touched. Before each task the fleet commits
any uncommitted earlier work as `chore(mix): checkpoint before <task>` (scoped: never `git add -A`; caches, bytecode and
untracked lockfiles excluded). When the board accepts a task its files are committed as a Conventional Commit (`feat(scope):
...`, `fix:`, `test:` ... from the task class) with `Task-ID`, `Objective` and `Mix-Operation` trailers, after a gitleaks scan of
the staged change; a secret blocks the commit and sends the task back with the findings. When the objective succeeds a PR body
draft with the evidence is written to `state/local/git_evidence/<objective>/PR_BODY.md` and the reply lists the commits. Nothing
is pushed, merged, tagged or force-pushed by the fleet (phase 2 adds push and PR creation behind per-repository approval).

```bash
uv run python scripts/fleet.py git status     # fleet worktrees: clean? merged? removable? (GIT-015: only clean + merged trees are removed)
uv run python scripts/fleet.py git log        # the audited git operations (operation id, before/after SHA, files, status, next action)
uv run python scripts/fleet.py git prune      # remove the removable ones; keep and explain the rest
```

Rules and sources: `docs/git-department/GIT_CONSTITUTION.md`, `git-manager-api.md`, the two decision records, and the vcs
department's checklists (`mix_agents/departments/vcs/rubrics/checklists/`).

## 2g. The other fourteen departments (built overnight 2026-10-07 from `remaining_deparment.md`)

```bash
uv run python scripts/fleet.py objective "Add a CI workflow and a multi-stage Dockerfile" --repo PATH --profile small --department devops
uv run python scripts/fleet.py bench --suite tonight --categories qa,security,sre --arms fleet     # one measured task per department
```

The chat routes on the registry's one-line descriptions (`department_descriptions()`), so you rarely name a department; name one
when the request straddles two. Every one of these departments is a `department.yaml` pack under `mix_agents/departments/<name>/`
(roles and prompts, plan rules, checklists appended to the prompts, the evidence kind, tools) loaded by the shared loader; they all
run direct-build (GPT-6.1 Sol in the worktree, the board judges, a rejection returns with both managers' feedback) and share the
cheap `dept.auditor` capability that applies the department's audit checklist. Two evidence kinds:

| Kind | Departments | What the harness collects after every attempt |
|---|---|---|
| `checks` | qa, security, database, api, devops, docs, sre, performance, aiops, analytics | pytest, then the pack's tools (each optional and recorded when absent; a non-zero exit is MATERIAL unless the tool is advisory), then the auditor. A mechanical MATERIAL finding overrides a PASS from the auditor. |
| `artifact` | product, architecture, research, delivery, tlpp | required files and headings, a minimum length, placeholder text, the pack's tools where listed, then the auditor. |

Each department's own rules are a small Python module you can run yourself before handing work in, e.g.
`python -m mix_agents.departments.qa.checks .` (sleeps, skips, assertion-free tests), `...security...` (bandit, gitleaks,
pip-audit), `...database.checks` (migrations without downgrade, destructive ops without an approval marker, string SQL),
`...api.checks` (OpenAPI + Spectral + Schemathesis conformance, undocumented statuses), `...devops.checks` (Dockerfile and
workflow rules, hadolint, actionlint), `...docs.checks` (placeholders, broken links, documented scripts that do not exist, README
quick start), `...sre.checks` (sensitive logs, HTTP without timeout, alerts without runbook/severity/for, SLOs without SLI, missing
/health and /ready), `...performance.checks` (perf report with baseline, after, percentiles, environment; budget test; no remote
load target), `...aiops.checks` (dataset shape, run-record fields, secrets, budget declared), `...analytics.checks` (srm_check:
a sample-ratio mismatch at p < 0.001 blocks SHIP / DO NOT SHIP; charter sections; catalogued event names), `...delivery.checks`
(task table: owner, known department, evidence kind, state, done rows cite evidence, acyclic dependencies), `...compliance.checks`
(axe-core on static pages, licence inventory, applicability sheet), `...architecture.checks` (project breakdowns: layers, sizes,
acceptance, acyclic dependencies, contracts between layers, a fresh graph; `...architecture.checks render .` writes the
interactive top-down graph beside the plan; `...architecture.checks set . plan-<slug> <chunk> "<status>"` and
`...architecture.checks serve .` update chunk statuses from the terminal or from the graph itself). Evidence reports land in `state/local/<name>_evidence/`;
the bench score for artefact departments is the same required-files check plus the auditor.

Knowledge, licences and what each department still lacks: `docs/<name>-department/PROPOSAL.md`, the checklists under
`mix_agents/departments/<name>/rubrics/checklists/`, and `VENDORED.yaml` (pinned commits; notes-only where the licence forbids
copying). Tools you may want installed for the full checks: k6 or Locust and py-spy (performance), semgrep (security).

## 3. Watching and operating

```bash
uv run python scripts/fleet.py status        # budget, key credit, runtimes and their reset times, open tasks
uv run python scripts/fleet.py dashboard     # http://127.0.0.1:8765 live floors; /report is the full report
uv run python scripts/fleet.py schedule      # waits for a usage-limited runtime using the service's own reset time
uv run python scripts/fleet.py routing       # measured model order per capability and host health
uv run python scripts/fleet.py lessons       # what reviewers keep correcting; injected into worker prompts
```

Usage limits: when Claude Code reports a limit, the fleet records the exact reset timestamp the service supplies,
queues the work, and resumes at that time. It never estimates a reset; if the service gives none it says so and waits.

## 4. Measuring and improving

```bash
uv run python scripts/fleet.py bench --suite mysuite                 # 36 tasks x 4 arms (pipeline, Fable, Opus, worker)
uv run python scripts/fleet.py bench --suite s --categories long     # the three long tasks (about $0.5 nominal each)
uv run python scripts/fleet.py bench --suite s --categories uidesign # three page builds from a DESIGN.md, scored by the design audit
uv run python scripts/fleet.py learn                                 # results -> config/learned_policy.yaml
uv run python scripts/fleet.py improve --sample 1                    # one cycle: sample, bench, learn, reliability, report
uv run python scripts/fleet.py report-build                          # docs/report/index.html + data.json
uv run python scripts/fleet.py reliability                           # 10 offline fault scenarios
```

Design tasks (`scoring: design_audit`, `department: design`; six of them) ship a DESIGN.md in `setup_files` and list `required_files`; the score is 1.0 only when every file exists and the audit passes (layout probe, DESIGN.md adherence, auditor), minus 0.2 per material finding. A blind taste judge (Opus reading the screenshots, five rubric items) records a secondary `taste` score that
never affects pass/fail. `scripts/make_uidesign_tasks.py` regenerates the tasks from catalogue entries;
`scripts/design_interview_smoke.py` walks the interview headlessly with the real fleet.

Add a task: a YAML file in `config/bench_tasks/` with `prompt`, `hidden_tests` (or `answer`, or `rubric`), `category`,
`task_class`; validate the hidden tests against a reference solution first. Results are never edited: a questionable
run gets a caveat in `config/bench_notes.yaml` (`exclude_from_learning: true` if superseded) and is re-run; what a
suite taught us goes in `config/bench_findings.yaml` and the decision log in `docs/ARCHITECTURE.md`.

## 5. What to expect (measured, 2026-10-01)

| | pipeline | Opus alone |
|---|---|---|
| small coding tasks (12) | 12/12, $0.08-0.11 nominal, 6-9k frontier tokens, 1.5-2 min | 12/12, $0.17, 59k, 0.5 min |
| long tasks (3, 42 hidden tests) | 42/42, 30-87% of Opus's nominal cost, 7-14x fewer frontier tokens, 1.8-4x slower | 42/42 |
| short Q&A | explanations and maths on the cheap tier at near-zero cost; design routed to Opus | |
| UI pages from a DESIGN.md (3) | 3/3 audit pass, 73% of Opus's nominal cost, 18x fewer frontier tokens, 3.2x slower, $0.15 API per page | 3/3 |

Use Opus alone (plain Claude Code) when wall-clock time on a small task is all that matters. Use the fleet when you want
frontier usage stretched 7-14x, hard spending caps, verified evidence, resumability, and the work done in a worktree.

## 6. Where things are

- `state/local/`: ledger (`spend_ledger.jsonl`), telemetry (`telemetry.sqlite3`), task store, benchmark results, logs.
- `config/`: capabilities (models per role), policies (review, retries, parallelism, profiles), learned policy, prices.
- `docs/ARCHITECTURE.md`: every decision with the measurement behind it. `docs/PROVIDERS.md`: provider facts.
