# Security Engineering department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five resource groups from the catalog's D05 entry, read on 2026-10-07. Every licence below was read from the repository's
LICENSE file (or the standard's publisher page); vendored copies are pinned to the commit read that day in
`mix_agents/departments/security/VENDORED.yaml` under `rubrics/vendor/<name>/` with LICENSE and SOURCE.txt. OWASP material is
CC BY-SA 4.0: our checklists restate and cite it (ids in brackets), never paste it. Semgrep's documentation is LGPL-2.1 like
its engine: copied as reading material only; the engine is run as a CLI tool, never imported. ASVS 5.0 and Gitleaks were
vendored earlier by the backend and vcs departments; pointer files avoid duplicates.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| OWASP ASVS 5.0 (`OWASP/ASVS`, 15 chapters of `5.0/en`, vendored under backend) | Verification requirements with level 1-3 tags and stable ids per control (V1 encoding ... V16 logging and error handling) | CC BY-SA 4.0 | The id vocabulary of `controls.md` and the backend `security.md`; the auditor cites `V8.2.1`-style ids; levels decide what is L1 (always) vs L2 (sensitive services) |
| OWASP API Security Top 10 2023 (`OWASP/API-Security`, `editions/2023/en`, 16 files) | Ten API-specific risk classes (object/property/function-level authorization, authentication, resource consumption, business flows, SSRF, misconfiguration, inventory, unsafe consumption) with "how to prevent" lists | CC BY-SA 4.0 | The API ids in `threat_model.md` (what to walk per API boundary) and the deny-by-default, object-level and outbound rules in `controls.md` |
| OWASP Cheat Sheet Series (14 sheets: Threat Modeling, Secure Product Design, Vulnerable Dependency Management, Docker Security, Key Management, Session Management, CSRF, CSP, LLM Prompt Injection, Cryptographic Storage, Injection Prevention, Deserialization, File Upload, TLS; the eight backend sheets are under backend) | Concrete how-to companions to ASVS | CC BY-SA 4.0 | The four threat-modelling questions and the STRIDE table (`threat_model.md`), the least-privilege / defence-in-depth / zero-trust principles, and the per-topic rules of `controls.md` |
| NIST SP 800-218 v1.1 SSDF (final; PDF not vendored, `nist-ssdf/NOTES.md`) | Four practice groups (PO prepare the organisation, PS protect the software, PW produce well-secured software, RV respond to vulnerabilities) with practice ids | US Government work, not subject to copyright | `supply_chain.md` structure (provenance PS.1-3, dependencies PW.4/RV.1-2, SAST PW.7, environments PO.5) and the rule that drafts never silently supersede the final |
| Semgrep (`semgrep/semgrep` README; `semgrep/semgrep-docs`: quickstart, CLI reference, running rules, writing rules, pro-vs-OSS, licensing, CE languages, ignoring) | A pattern-based SAST engine with a rules registry (`semgrep scan --config p/python`); CE engine LGPL-2.1, registry rules under their own licences | LGPL-2.1 (engine and docs repo) | Planned SAST gate command and ignore mechanics; not installed on this machine (Homebrew 1.179.0 available) |
| Trivy (`aquasecurity/trivy` README; docs: vulnerability, misconfiguration, secret and licence scanners; filesystem, repository and SBOM targets; Python coverage; filtering) | Vulnerability / misconfiguration / secret / licence scanner for filesystems, repositories, images and SBOMs | Apache-2.0 | The dependency gate command (`trivy fs --scanners vuln --severity CRITICAL,HIGH --exit-code 1`), SBOM generation, `.trivyignore` through the owner; not installed on this machine |
| Gitleaks (vendored under vcs; installed 8.30.1) | Secret scanner with staged-change mode and fingerprint ignores | MIT | Already the git_ops commit gate (GIT-006); `agent_safety.md` and `audit.md` rely on it |
| OpenSSF Scorecard (`ossf/scorecard` README + `docs/checks.md`) | Twenty automated checks of a repository's security posture (Branch-Protection, Pinned-Dependencies, SAST, Vulnerabilities, Dangerous-Workflow, Token-Permissions, SBOM, Signed-Releases ...) | Apache-2.0 | The signals we read before vendoring a third-party source and the hardening targets for repositories the fleet maintains (`supply_chain.md`) |
| OWASP Top 10 for LLM Applications 2025 (`2_0_vulns/LLM01..LLM10`) | Ten risk classes for LLM-based systems: prompt injection, sensitive information disclosure, supply chain, data/model poisoning, improper output handling, excessive agency, system prompt leakage, vector/embedding weaknesses, misinformation, unbounded consumption | CC BY-SA 4.0 | `agent_safety.md`: each class mapped to the fleet's existing boundaries and to rules the auditor can check (untrusted content is data; minimal tool scopes; schema-validated outputs; no secrets in prompts; pinned models; budgets) |

What our fleet has today for security (facts from the code, 2026-10-07): the backend department's static scan with ten
honest rules (`SEC-SQL-STR`, `SEC-SHELL`, `SEC-EVAL`, `SEC-SECRET`, `SEC-CORS`, `SEC-DEBUG`, `SEC-EXCEPT`, `ASYNC-SLEEP`,
`SEC-PICKLE`, `SEC-VERIFY`) on changed Python files, authoritative over the auditor's verdict; the gitleaks gate on every
staged change in `git_ops` (exit 1 blocks the commit and returns the task with the finding; a pattern fallback is recorded
as `scanner: fallback` when gitleaks is absent); workers never receive `.env` (only `settings.py` reads it, and API-key
variables are stripped from subscription-runtime subprocesses); path confinement with denied names and suffixes (`.env`,
`.git`, `.ssh`, key files, `.aws`, `.netrc`, `*.pem`, `*.key`, `*.p12`); an allow-listed, argv-only command set for
workers with git read-only; the Codex builder confined to its task worktree with `workspace_write`; git writes only through
`git_ops` with a denied list; board review of every accepted task and disputes settled by experiment. What is missing:
Semgrep/Bandit SAST and pip-audit/Trivy/OSV dependency gates (none of these tools is installed: semgrep, bandit, pip-audit,
trivy and osv-scanner are all absent; Homebrew offers semgrep 1.179.0 and trivy), a threat-model artefact that a task must
produce or update when it adds a boundary, a severity policy that decides what blocks and how exceptions are recorded, and
LLM-specific checks (prompt-injection probes in the evaluation set, a tool-permission matrix) as reviewable rules rather than
scattered code facts. The benchmark has no security category; the closest measured evidence is the backend suite's audit
verdicts, which exercised the ten static rules and the auditor's checklist but never a dependency or SAST scan.
