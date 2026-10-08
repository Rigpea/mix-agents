# NIST SP 800-218 v1.1 (final), Secure Software Development Framework (SSDF) — notes, not a copy

- URL: https://csrc.nist.gov/pubs/sp/800/218/final (PDF; published February 2022; v1.1 is the current final version).
- Licence: a work of the United States Government (NIST); not subject to copyright in the United States. The PDF is not
  vendored (binary); this file summarises it in our own words. Catalog rule: newer drafts (for example SP 800-218A on
  generative-AI models, or a future revision) do not silently supersede the final v1.1; cite the exact publication used.

## What it is

A set of high-level practices for a secure software development life cycle, each with tasks, notional implementation
examples and references into other standards (BSA, OWASP SAMM, ISO 27034, etc.). It is organisation- and tool-neutral; it
says what to do, not how.

## The four practice groups (practice ids as in the standard)

1. **Prepare the Organization (PO)** — PO.1 define security requirements for software development (incl. requirements for
   third-party components); PO.2 implement roles and responsibilities; PO.3 implement supporting toolchains (automate,
   secure the tools themselves, record their configuration); PO.4 define and use criteria for software security checks
   (gates with evidence); PO.5 implement and maintain secure environments for development (separate, hardened, monitored).
2. **Protect the Software (PS)** — PS.1 protect all forms of code from unauthorized access and tampering (least-privilege
   repositories, commit signing, protected branches); PS.2 provide a mechanism for verifying software release integrity
   (hashes, signatures, provenance); PS.3 archive and protect each software release (retain the release, its provenance
   and an SBOM-style component list).
3. **Produce Well-Secured Software (PW)** — PW.1 design software to meet security requirements and mitigate risks (threat
   modelling, risk-based design); PW.2 review the design to verify it meets requirements; PW.4 reuse existing, well-secured
   software when feasible (vetted third-party components, keep them updated); PW.5 create source code adhering to secure
   coding practices; PW.6 configure the compilation, interpreter and build processes to improve security (hardening flags,
   reproducible builds); PW.7 review and/or analyze human-readable code (code review, SAST); PW.8 test executable code
   (DAST, fuzzing, penetration testing where warranted); PW.9 configure software to have secure settings by default.
4. **Respond to Vulnerabilities (RV)** — RV.1 identify and confirm vulnerabilities on an ongoing basis (monitor sources,
   accept reports, scan); RV.2 assess, prioritize and remediate vulnerabilities (severity, risk, timelines, verified fixes);
   RV.3 analyze vulnerabilities to identify their root causes (and fix the process that let them in).

## How the fleet maps to it (facts, 2026-10-07)

- PO.3/PO.5: workers run in path-confined worktrees with an allow-listed command set; secrets never reach prompts.
- PS.1: git_ops denies force pushes, history rewriting and unscoped staging; commits carry task trailers.
- PW.5/PW.7: the backend static scan (ten rules) and the department auditors; Semgrep/Bandit are the planned SAST gates.
- PW.8: harness-run pytest, Schemathesis conformance runs.
- RV.1/RV.2: not yet automated (pip-audit / Trivy / OSV are the planned dependency checks); severity rubric in checklists/severity.md.
