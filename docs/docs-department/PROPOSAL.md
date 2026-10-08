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
