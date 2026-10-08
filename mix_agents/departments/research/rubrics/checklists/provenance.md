## Provenance checklist (distilled from SLSA v1.2 "Build: Track Basics", "Build: Requirements", "Verifying artifacts", "Source requirements", "Principles" and "Terminology" (Community Specification License 1.0; attribution: SLSA Specification v1.2, https://slsa.dev); GitHub Docs "About releases" and "Viewing your repository's releases and tags" (CC BY 4.0); OpenSSF Scorecard checks (Apache-2.0))

What provenance means here
- For a text source: which repository, which revision (tag or sha), which file paths, read on which date, under which licence, copied by which script into which directory. The fleet's `VENDORED.yaml` + `SOURCE.txt` + `LICENSE` triple is the provenance record; a copy without the triple has no provenance and is removed.
- For a tool or dependency: who built it, from which source revision, on which build platform, and whether that claim can be verified rather than inferred [SLSA terminology: provenance = what entity built the artifact, what process, what inputs].
- For a policy line in one of our checklists: the source and section it was distilled from, written in the checklist header or in brackets on the line. A rule with no source is an opinion and is labelled "fleet rule (decided YYYY-MM-DD)".

Pinning (the catalog's rule: pin what was actually evaluated)
- MUST pin a release tag or a full 40-character commit sha. Branch names, "latest", floating major tags (`v1`) and default-branch URLs are not pins.
- Prefer a release over a tag over a bare commit: releases carry notes and, where the project signs them, verifiable assets; tags are intended to be immutable but can be moved [SLSA source requirements: a tag is a Named Reference intended to be immutable]; a sha is immutable but says nothing about intent.
- When a project publishes versioned specs inside one repository (as SLSA does under `docs/spec/v1.x/`), record both the repository sha and the spec version the pages belong to.
- Record the pin date separately from the release date; the two differ and both matter for freshness.
- Re-pinning is a change: bump the sha in the manifest, re-run the vendor script, diff the vendored text, and re-read the diff with untrusted.md before any checklist that cites the source is touched.

SLSA Build track, as a vocabulary for judging what we depend on
- L0: no provenance. L1: provenance exists (may be unsigned or incomplete); protects against mistakes. L2: provenance generated and signed by a hosted build platform; protects against tampering after the build. L3: hardened, isolated build platform; protects against tampering during the build. Record the level a project claims and the level we can verify; default to L1 when provenance exists but we have not verified the signer, L0 otherwise.
- Verification steps when provenance is available: the builder identity is in our trusted list; the envelope signature verifies; `subject` digest matches the artifact; `predicateType` is `https://slsa.dev/provenance/v1`; `buildType` and `externalParameters` match expectations; unrecognised external parameters fail verification [SLSA "Verifying artifacts", Step 1-2].
- Source track as a vocabulary for repositories we read: Source L1 version controlled; L2 history preserved and source provenance generated; L3 continuous technical controls (branch protection, no history rewriting); L4 two-party review. A repository that force-pushes its default branch or has no review cannot be trusted at the revision level beyond "this sha had this content when we read it".
- Principles that shape our records: trust platforms, verify artifacts; trust code, not individuals; prefer attestations over inferences; minimise the number of trusted platforms. In practice: the GitHub API's content at a sha is our attestation for texts; everything else is a recorded inference.

Scorecard as the objective trust signal
- Run or read Scorecard for any repository whose code or tool the fleet will run: Maintained, Vulnerabilities, Signed-Releases, Pinned-Dependencies, Dangerous-Workflow, Token-Permissions, Code-Review, Branch-Protection, Security-Policy, License, Binary-Artifacts, SAST, Packaging, Dependency-Update-Tool, CI-Tests, Fuzzing, CII-Best-Practices, Contributors, Webhooks.
- Record the overall score, the date, and the three checks that matter most for how we use the project (for a CLI we run: Signed-Releases, Vulnerabilities, Maintained; for a text we read: Maintained, Code-Review, License).
- A low score blocks nothing by itself; it moves the source to "notes only" or "verify before use" and is written on the card. A missing licence check result blocks copying.

The provenance map (an artefact the department keeps)
- One table per department: checklist file -> rule or section -> source name -> pinned revision -> licence -> last-checked. Built from the checklist headers and `VENDORED.yaml`; regenerated when either changes; a rule that maps to no source is listed under "fleet rules" with its decision date and, where one exists, its decision record.
- The map answers two questions on demand: "where did this rule come from" and "what breaks if source X changes". Both must be answerable without reading the vendored text.
