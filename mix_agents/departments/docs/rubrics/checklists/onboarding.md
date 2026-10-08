## Onboarding checklist (distilled from the Dev Containers specification (devcontainers/spec @ c95ffeed, CC BY 4.0), MkDocs getting-started (BSD-2), the Write the Docs notes and the catalog's D13 scenario "a clean-environment onboarding test can follow the docs to start and test the project"; fleet rules marked [fleet])

The onboarding test (the only proof that onboarding docs work)
- MUST be passable by a new contributor on a clean machine using only the written steps: clone, install prerequisites, install dependencies, run the project, run the test suite, make a trivial change and see it reflected. The harness or a reviewer executes exactly these steps; any step that needs tribal knowledge is a defect [fleet: the docs department's acceptance test is this run, recorded with command, exit code and timestamp].
- MUST state a time budget for onboarding (for example "under 15 minutes on a laptop with Docker") and the environments it was verified on (OS, runtime version, date); SHOULD stay under the budget or explain why not.
- MUST list prerequisites with versions and how to check them (`python --version`, `docker --version`, `uv --version`).

Scripted or containerised setup
- SHOULD provide one setup entry point: a script (`make setup`, `uv sync`, `npm ci`) or a dev container; MUST NOT require a sequence of manual edits to local config files.
- When a dev container is justified (several services, OS-specific toolchains, many contributors): MUST provide `.devcontainer/devcontainer.json` with `image` or `build` (a Dockerfile), `features` for tooling, `forwardPorts` for the app and its services, `remoteUser` set to a non-root user, and lifecycle scripts in the order the spec runs them: `onCreateCommand` -> `updateContentCommand` -> `postCreateCommand` once at creation, `postStartCommand` on every start, `postAttachCommand` on every attach; a failing lifecycle script stops the later ones, so put dependency installation in `postCreateCommand` and keep it idempotent.
- MUST keep the container definition in version control next to the code and MUST keep it working: the onboarding test runs inside it when it exists (the `devcontainer` CLI implements the spec; Codespaces, VS Code and IntelliJ consume the same file).
- MUST NOT bake secrets into the image or `devcontainer.json`; secrets come from the environment or the tool's secret mechanism; MUST provide `.env.example` with every required variable and no real values.

Content of the onboarding page
- MUST be a how-to guide (goal: "run and test the project locally"), not a tutorial and not reference: steps only, with the expected result after each step.
- MUST include how to run the tests, how to run one test, how to run the linters/formatters, how to start the app with sample data, and how to reset the local state.
- MUST include where to ask for help and the first-contribution path (link CONTRIBUTING).
- SHOULD include a "known issues on <OS>" section only for issues reproduced and dated; MUST remove them when fixed.
