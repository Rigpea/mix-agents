# Documentation & Developer Experience department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five resources from the owner's catalog (`remaining_deparment.md`, D13). Licences were read from the repositories on
2026-10-07; five are vendored at pinned commits (`mix_agents/departments/docs/VENDORED.yaml`, under `rubrics/vendor/<name>/`
with LICENSE + SOURCE.txt, 47 files, 516 KB); one is notes only (`rubrics/vendor/write-the-docs/NOTES.md`). Our distillations
live in `rubrics/checklists/` and cite their sources; the CC BY-SA source (Diátaxis) is restated, not quoted at length.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| Diátaxis (diataxis.fr; evildmp/diataxis-documentation-framework @ 957c09ca: start-here, tutorials, how-to-guides, reference, explanation, compass, map, quality, how-to-use) | A framework that says documentation has four kinds answering four needs: tutorials (learning by doing), how-to guides (a competent user's goal), reference (neutral description of the machinery), explanation (understanding); the map arranges them on action/cognition and acquisition/application axes and the compass turns two questions into the kind a page must be | CC BY-SA 4.0 (`LICENSE.rst`) | The structure rule for every docs set: one kind per page, four sections, the compass as the classifier the auditor applies; the tutorial and how-to obligations (meaningful, successful, goal-titled, action only); reference mirrors the code's structure |
| MkDocs (mkdocs/mkdocs @ 28625367: getting-started, writing-your-docs, configuration, cli, deploying-your-docs) | A static-site generator for docs-as-code: `mkdocs new`, `mkdocs serve`, `mkdocs build` (with `--strict`), `mkdocs gh-deploy`; `mkdocs.yml` with `site_name`, `nav`, `repo_url`, `edit_uri`; Markdown pages under `docs/` | BSD 2-Clause | The docs-site shape and commands when a README outgrows itself; `--strict` as the build gate; `nav` as the place the four Diátaxis sections become visible |
| Material for MkDocs (squidfunk/mkdocs-material @ 6d3dc570: getting-started, creating-your-site, publishing-your-site, setup index, navigation, search, versioning) | The theme and feature set most docs-as-code projects use on MkDocs: navigation tabs and sections, built-in search, versioning with `mike`, publishing via GitHub Pages | MIT | Navigation and search conventions for a project docs site; versioned docs when a project has releases (ties to the vcs department's release flow) |
| GitHub: setting up your project for healthy contributions (github/docs @ 7b807926, 9 pages) | Official docs on community health files: CONTRIBUTING, CODE_OF_CONDUCT, LICENSE, SECURITY, SUPPORT, ACCESSIBILITY, issue/PR templates, labels; where GitHub reads them from (root, `docs/`, `.github/`, or an org-level `.github` repository as defaults); the community profile checklist | CC BY 4.0 (content) | The contribution-standards checklist: which files, where, what each must say, and that GitHub surfaces CONTRIBUTING when someone opens an issue or PR |
| Development Containers specification (devcontainers/spec @ c95ffeed: README, devcontainer-reference, devcontainerjson-reference, features, supporting-tools) | The `devcontainer.json` metadata reference: `image`/`build`, `features`, `forwardPorts`, `remoteUser`/`containerUser`, `mounts`, `customizations`, the lifecycle scripts (`onCreateCommand` -> `updateContentCommand` -> `postCreateCommand` at creation; `postStartCommand`, `postAttachCommand`; a failing script stops the rest), variables, host requirements; supporting tools (VS Code, Codespaces, IntelliJ, the devcontainer CLI) | CC BY 4.0 (docs; code MIT) | The reproducible-onboarding option when justified: the properties and lifecycle order the onboarding checklist requires, non-root user, no secrets in the definition |
| Write the Docs guide (writethedocs.org/guide; writethedocs/www @ 91044502: index, beginners guide, docs-as-code, docs principles, testing) | Community guidance: why document, audiences (users vs developers), the minimal README, docs-as-code (same tools and workflow as code, docs in the feature PR, CI checks), documentation principles (precursory, participatory; ARID, skimmable, exemplary, consistent, current; nearby, unique, cumulative), testing docs (build in CI, strict mode, link checking) | CC BY-NC-SA 4.0 (`LICENSE.md`): NonCommercial + ShareAlike, **not vendored** | Notes in our own words: the clean-machine quick start, docs in the PR, build + link check as the minimum gate, one fact in one place |

Facts that shape the department: Diátaxis's compass is a deterministic classifier (action/cognition x acquisition/application)
that an auditor can apply paragraph by paragraph; GitHub reads community health files from exactly three locations, so their
presence is checkable; the Dev Containers lifecycle order is fixed by the spec, so a wrong order is a defect, not a style
choice; MkDocs `build --strict` and link checking are the two cheapest mechanical gates and both exit non-zero on failure;
Write the Docs' "every command must run" is the rule that turns documentation into something a harness can test.

What our fleet has today for docs: the repository has a README with layout and quick start, `docs/USAGE.md` (operating guide),
`docs/ARCHITECTURE.md` (the decision log), per-department proposal documents, and an HTML daily-use guide with a regenerated
PDF; the generic artefact evidence collector already checks required files, required headings, placeholders (`TODO`, `TBD`,
`lorem ipsum`, `...`), minimum words and that local Markdown links resolve. What is missing: verification of commands, flags,
endpoints and config keys against the code at the commit (the README's rule, the auditor's MATERIAL class), the Diátaxis
structure (the fleet's own docs mix how-to, reference and explanation in `USAGE.md`), an onboarding test executed on a clean
environment with a recorded command/exit code/timestamp, CONTRIBUTING and the other community health files for the projects
the fleet builds, and a docs build gate (MkDocs `--strict` or equivalent) when a project has a docs site.

## 1. Same shape as the other departments

The Docs & DX department is a YAML-defined pack (`mix_agents/departments/docs/department.yaml`): roles with the distilled
checklists appended, vendored sources pinned in `VENDORED.yaml`, evidence collected by the shared `checks` collector. The board
plans and evaluates exactly as for backend; disputes are settled by experiment.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the documentation plan rules; evaluate against the audit evidence |
| technical_ceo + codex_chair | Claude Code / Codex | plan arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, GPT-6.1 Sol, in the task worktree | READMEs with a working quick start, how-to guides, reference verified against the code, explanations kept separate, runbooks, CONTRIBUTING with templates, MkDocs configuration when asked |
| docs.auditor | `dept.auditor` (DeepSeek v4.1 flash, no reasoning; Qwen3 coder fallback), text only | applies `audit.md` to the Markdown changes and the code they describe; VERDICT PASS/FAIL |
| coding_worker, senior_engineer | as in engineering | pieces at the planner's discretion |

Plan rules in one paragraph: the objective is a documentation objective (task class `documentation`, minimum 12 rounds, task cap
$0.30): the builder writes from the code as it actually is; every documented command and flag must exist; tutorials, how-to,
reference and explanation stay separate (Diátaxis); the README has a quick start that works on a clean machine; no review tasks.
The worker preface tells the builder to read the Diátaxis, README, reference, onboarding and contributing checklists first, read
the code before describing it, never invent a flag, endpoint or file, and run `python -m mix_agents.departments.docs.checks .`
before finishing. The planner sees `diataxis.md`. Audited extensions are `.md .rst .txt .yml .yaml .json .toml`.

## 2. What proves a docs task done (evidence the harness collects)

1. **pytest**, run by the harness in the worktree (documentation tasks usually leave it unchanged).
2. **Tool `docs-checks`** (`python -m mix_agents.departments.docs.checks .`, always runs, not advisory: exit 1 is MATERIAL). Rules:
   `DOCS-PLACEHOLDER` (TODO, TBD, FIXME, lorem ipsum in any Markdown file), `DOCS-BROKEN-LINK` (a relative link whose target
   does not exist), `DOCS-MISSING-SCRIPT` (a fenced shell command naming a `scripts/`, `src/`, `tools/` or `./` script that does
   not exist), `DOCS-NO-QUICKSTART` (README without a Quick start, Getting started, Usage or Install heading). Vendored and
   `rubrics` trees are skipped.
3. **The auditor** reads the changed documentation, the code shown to it, the mechanical results and `audit.md`. Mechanical
   material findings are authoritative: an auditor PASS with mechanical material findings becomes FAIL. The report is written
   to `state/local/docs_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources (licence, handling) |
|---|---|
| `diataxis.md` | Diátaxis framework (CC BY-SA 4.0, vendored; the checklist restates it in our wording with attribution) |
| `readme.md` | Write the Docs guide (CC BY-NC-SA 4.0, notes only), MkDocs getting-started (BSD-2, vendored), GitHub community-profile docs (CC BY 4.0, vendored) |
| `reference.md` | Diátaxis "Reference" (restated), MkDocs configuration and CLI docs (BSD-2), Write the Docs testing notes |
| `onboarding.md` | Dev Containers specification (CC BY 4.0, vendored; code MIT), MkDocs getting-started, Write the Docs notes, the catalog's clean-environment onboarding scenario |
| `contributing.md` | GitHub Docs "Setting up your project for healthy contributions" (CC BY 4.0, vendored), Write the Docs docs-as-code notes |
| `audit.md` | the auditor's instruction with the material/minor split and the verdict format |

Material for MkDocs (MIT) is vendored for docs-site tasks. Write the Docs is summarised in `rubrics/vendor/write-the-docs/NOTES.md`
and never copied.

## 4. Measurement

One hidden-test benchmark task, `config/bench_tasks/docs_readme_runbook.yaml` (category `docs`, task class `documentation`,
scoring `hidden_tests`, max 12 rounds, 40 direct turns): document a small FastAPI service following Diátaxis with a README quick
start and usage, a how-to guide, an API reference verified against the code, a restart runbook and CONTRIBUTING; hidden tests
also require the docs checks to be clean. Run it with `uv run python scripts/fleet.py bench --suite depts4 --categories docs --arms fleet`.
Live run pending tonight; results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

2026-10-07 (wave 4, committed): pack, checks module, checklists, vendored sources, benchmark task, tests. Deliberately not done:
an executed clean-environment onboarding test and a MkDocs `--strict` build gate are checklist rules, not harness tools; the
Dev Containers pages are vendored flat under one directory (no `keep_paths`); Write the Docs is notes only.
