## Supply-chain checklist (distilled from NIST SP 800-218 v1.1 SSDF (US Government work; practice ids in brackets), OpenSSF Scorecard checks (Apache-2.0), Trivy docs (Apache-2.0), the OWASP Vulnerable Dependency Management Cheat Sheet (CC BY-SA 4.0, restated), Semgrep docs (LGPL-2.1, read only), and the fleet's git_ops rules)

Provenance and integrity of our own code [SSDF PS.1, PS.2, PS.3]
- MUST keep every change traceable: one task -> one worktree -> Conventional Commit with `Task-ID`, `Objective`, `Mix-Operation` trailers; no force pushes, no history rewriting (git_ops denied list; GIT-005/008/012).
- MUST protect shared branches (rulesets or branch protection where the plan allows; local gates always) and SHOULD sign tags/releases when a release pipeline exists [Scorecard Branch-Protection, Signed-Releases].
- MUST record for each release what was built from which commit, with which dependencies (lockfile at that commit) [SSDF PS.3]; an SBOM (CycloneDX/SPDX, e.g. `trivy sbom` or `trivy fs --format cyclonedx`) SHOULD accompany a tagged release [Scorecard SBOM].

Dependencies [SSDF PW.4, RV.1, RV.2; Vulnerable Dependency Management CS]
- MUST declare direct dependencies with exact pins and commit a lockfile (`uv.lock`, `poetry.lock`, `package-lock.json`); builds MUST install from the lockfile [Scorecard Pinned-Dependencies].
- MUST review a new dependency before adding it: maintained (recent releases, open issues handled), licence compatible (see the compliance department), no known critical advisories, reasonable transitive footprint; the review note goes in the task's commit body or the ADR when the dependency is architectural.
- MUST scan the lockfile for known vulnerabilities in the gate: `pip-audit` (Python) or `trivy fs --scanners vuln <repo>` / `trivy repo <path>` with `--severity CRITICAL,HIGH --exit-code 1`; a finding with an available fix blocks until upgraded; one without a fix needs an accepted exception (owner, compensating control, expiry) [SSDF RV.2; severity.md]. Tool availability on this machine as of 2026-10-07: none of pip-audit, trivy, osv-scanner, semgrep or bandit is installed; the department records `scanner: absent` and the auditor flags the gap as material for releases, minor for feature tasks, until the tools are installed.
- MUST NOT install from unpinned URLs, git `HEAD`/branches, or `curl ... | sh` in Dockerfiles, CI or setup scripts; images MUST be pinned by digest where used [Scorecard Pinned-Dependencies; Docker Security CS].
- SHOULD keep dependencies current with a controlled update flow (grouped update PRs, tests run, changelog read) rather than ad-hoc bumps [Scorecard Dependency-Update-Tool; Renovate notes in the vcs department].

Static analysis and secrets [SSDF PW.7, PW.8]
- MUST run the fleet's static security scan on changed Python files (the ten rules in the backend audit) and gitleaks on every staged change; SHOULD add Semgrep CE (`semgrep scan --config p/python --config p/secrets --error --json`; the CE engine is LGPL-2.1, used as a CLI tool, rules in the registry carry their own licences) and Bandit when installed, with findings mapped to the severity rubric [Scorecard SAST].
- MUST treat a scanner's absence as a recorded gap, never as a pass.

Build, CI and tokens [SSDF PO.3, PO.5; Scorecard Token-Permissions, Dangerous-Workflow]
- MUST give CI the minimum token permissions (`permissions: contents: read` default; write only where the job needs it), pin actions to full SHAs, never run untrusted PR code with secrets (`pull_request_target` boundary), never interpolate `${{ github.event.* }}` into `run:` (vcs security checklist).
- MUST keep build tools and their configuration under version control and reproducible; builds run in clean environments (the fleet's sandbox `clean_env`).

Vulnerability response [SSDF RV.1, RV.2, RV.3]
- MUST have a place to receive reports (SECURITY.md with contact and disclosure expectations) in repositories the fleet maintains for others [Scorecard Security-Policy].
- MUST triage every finding (scanner or report) with the severity rubric within the task that surfaced it: fix, accept with an exception record, or open a follow-up task; MUST write down the root cause for critical and high findings so the checklist or the scan rules improve [SSDF RV.3].

Scorecard signals to read when adopting a third-party source (research/vendoring)
- Maintained, Code-Review, Branch-Protection, Pinned-Dependencies, SAST, Vulnerabilities, Dangerous-Workflow, Token-Permissions, License, Security-Policy, Signed-Releases, SBOM, Binary-Artifacts, Fuzzing, CII-Best-Practices, Dependency-Update-Tool, Packaging, Webhooks, CI-Tests, Contributors [Scorecard docs/checks.md]. A source with Dangerous-Workflow or Binary-Artifacts findings, or no Maintained signal, is read as notes, never vendored as code.
