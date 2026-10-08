# TLPP build, hand-off notes (kept current by whichever session is driving)

**What we are building.** TLPP, the owner's lean product application: one app that walks a product idea up the product-market
fit pyramid (target customer, underserved needs, value proposition, feature set, UX) one layer at a time, every layer a hypothesis
with evidence and a status, loop-back to the layer that broke. Built layer by layer with this fleet. Method from the owner's own
reading notes of *The Lean Product Playbook* (Learning vault, `20 Sources/The Lean Product Playbook.md`); nothing from the book
is copied into either repository.

**Where.** Product repo `~/Desktop/TLPP` (GitHub: Rigpea/TLPP, private). Plans and hand-off notes live here in `mix-agents/TLPP/`.
The fleet runs objectives against the product repo on `mix/<objective-id>` branches in worktrees; the operator (this session, on
the owner's behalf) merges accepted branches into `main` and pushes.

**Owner's decisions (2026-10-08).** Repo name TLPP on the Desktop, private GitHub repo. Local SQLite now, schema written to
migrate to PostgreSQL unchanged when deployed (the devops/database departments own that step later). Design interview with the
owner after the backend lands. AI assistant from the beginning (categorisation help, drafting inputs) behind a provider interface,
OpenRouter default, key in the app's own `.env` (`TLPP_OPENROUTER_API_KEY`), never the fleet's keys.

## Plan
`01-target-customer-plan.md` (this folder): the whole-app architecture facts, what layer 1 does, the build order.

## Steps and state

| # | Step | Department | State | Notes |
|---|---|---|---|---|
| 0 | Scaffold repo, push | operator | done 2026-10-08 | pyproject (FastAPI, SQLAlchemy, Alembic, Jinja2, httpx), .env.example, README |
| 1 | PRD-lite + stories for core + layer 1 | product | running | owner reviews the artefacts before step 2 is merged |
| 2 | ADRs + C4 | architecture | pending | monolith by layer, hypothesis core, SQLite now / PostgreSQL later, server-rendered UI, assistant interface |
| 3 | Core + layer 1 backend | backend (direct build) | pending | models, migrations, API, persona export, screener, respondents, tests |
| 4 | Assistant | backend (direct build) | pending | provider interface, OpenRouter client, fake for tests, cost cap, categorisation + drafting endpoints |
| 5 | Design interview, then pages | design | pending | needs the owner in the browser (~20 min) |
| 6 | QA, security, docs, compliance passes | those departments | pending | |
| 7 | Delivery plan + release readiness "layer 1 usable" | delivery | pending | |

## How to resume in a new session
1. Read this file, then `01-target-customer-plan.md`.
2. `cd ~/Desktop/TLPP && git log --oneline | head` and `git branch -a` to see which `mix/` branches exist and what is merged.
3. `uv run python scripts/fleet.py status` in mix-agents for budget and the Codex window.
4. Continue at the first pending step with `uv run python scripts/fleet.py objective "..." --repo ~/Desktop/TLPP --department <dept>`.

## Running now
`scripts/tlpp_chain.sh` (log: `state/local/tlpp_chain.log`) runs steps 1-4 back to back and merges each accepted
`mix/` branch into `main` of the product repo, then pushes. Launched 2026-10-08 10:30.

## Log
- 2026-10-08 morning: plan written from the owner's chapter 1-5 notes; owner approved with decisions above; repo scaffolded.
