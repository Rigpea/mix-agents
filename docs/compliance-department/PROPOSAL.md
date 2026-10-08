# Compliance, Privacy & Accessibility department: organisation proposal (2026-10-07, overnight build)

## 0. What we learned from the resources

Eight resources from the owner's catalog (D18). Every licence below was read from the repository's LICENSE file or the publisher's
site on 2026-10-07; every vendored copy is pinned to the commit read that day in `mix_agents/departments/compliance/VENDORED.yaml`
and sits under `rubrics/vendor/<name>/` with its LICENSE and a SOURCE.txt. Four sources are notes only (`NOTES.md`: URL, licence
statement, summary in our own words) because they are not in a repository, because the page refused automated fetches (HHS), or
because the department only needs the shape of the material (NIST, OSI, EU). Our own distillations live in `rubrics/checklists/`
and cite their sources. Nothing in this department is legal advice: the checklists make facts, defaults and questions visible, and
the owner's decisions are recorded with dates in each project's `docs/compliance/applicability.md`.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| WCAG 2.2 sources (w3c/wcag `guidelines/index.html`, all 88 success-criterion files under `guidelines/sc/{20,21,22}/`, `input-purposes.html`, `relative-luminance.html`, seven Understanding pages for the 2.2 criteria; commit 23bad590) | The normative text of every Level A/AA/AAA success criterion, the autocomplete purpose list, the luminance formula, and the Understanding pages for the nine criteria new in 2.2 (focus not obscured, focus appearance, dragging movements, target size minimum, consistent help, redundant entry, accessible authentication) | W3C Document License (copy and distribute with the notice; no modification: vendored verbatim, never edited) | Vendored. `accessibility.md` cites each rule as `SC x.y.z`; the mechanical rules A11Y-* cover the subset a static scan can see |
| ARIA Authoring Practices Guide patterns: dialog (modal), menu button, menu and menubar, tabs, combobox (w3c/aria-practices, commit 0f765e4d) | The roles, states and keyboard interaction each widget must implement, with the focus-management rules (dialog traps and returns focus, roving tabindex for tabs, `aria-activedescendant` for combobox) | W3C Software and Document License | Vendored. `accessibility.md` Robust section; the auditor compares custom widgets against the pattern |
| axe-core README, rule descriptions, API, accessibility-supported (dequelabs/axe-core, commit cfd2ea60) | The rule catalogue (ids, impact, WCAG mapping, which rules are best practice vs. conformance) and the `axe.run` API | MPL-2.0 (docs vendored with the licence; `axe.min.js` is executed as a separate process inside headless Chrome, nothing is linked into the fleet) | Vendored. `checks.py` runs axe-core in headless Chrome (no driver: the `@axe-core/cli` needs a ChromeDriver matching the installed Chrome, which failed on 2026-10-07 with Chrome 154 vs driver 155); serious/critical violations are material, the rest listed |
| SPDX License List data (spdx/license-list-data README, accessingLicenses.md, `json/licenses.json`; commit 31ba1a50) | The canonical list of licence identifiers with `isOsiApproved`/`isFsfLibre`/deprecated flags | CC0-1.0 (the data repository has no LICENSE file; the SPDX License List is published under CC0 per the license-list-XML README and spdx.org; recorded via `license_text`) | Vendored. `checks.py` validates declared licence ids and expressions against it (LIC-UNKNOWN-SPDX); `licensing.md` uses SPDX ids as the only spelling |
| NIST Privacy Framework v1.0 (nist.gov/privacy-framework; Core PDF NIST.CSWP.01162020) | A voluntary, outcome-based privacy risk framework: Core (five Functions Identify-P, Govern-P, Control-P, Communicate-P, Protect-P with 18 Categories), Profiles, Implementation Tiers | US Government work, public domain; the PDF's text extraction failed, the Core table was read from the rendered pages | `NOTES.md` with the Function/Category table. `privacy.md` is ordered by Function (inventory, minimisation, transparency, protection); the data inventory is a small ID.IM-P profile |
| OSI licence list and the Open Source Definition (opensource.org/licenses, /osd) | What OSI approval means (the ten OSD criteria), the popular/strong-community licences, and the categories (international, special purpose, redundant, retired) | Site content CC BY 4.0; licence texts belong to their stewards | `NOTES.md` with the department's working classes (permissive, weak copyleft, strong copyleft, network copyleft, not open source) and the obligations each carries; `licensing.md` dependency classification |
| EU data protection overview (commission.europa.eu data-protection topic) | The GDPR in overview: personal data, controller/processor, principles, lawful bases, rights, by-design, DPIA, breach notification, transfers | Commission reuse policy (CC BY 4.0 for most documents); nothing copied | `NOTES.md` with the applicability questions; `applicability.md` and `privacy.md` encode the engineering consequences (minimisation, retention, requests, transfers to model/analytics vendors) |
| HIPAA (hhs.gov/hipaa for professionals; CDC public-health-law summary) | Covered entities and business associates, PHI/ePHI, the Privacy, Security and Breach Notification Rules, the administrative/physical/technical safeguards | US Government works, public domain; **hhs.gov returned HTTP 403 to automated fetches** on 2026-10-07, the CDC summary and the rules' structure (45 CFR 160/164) were used instead | `NOTES.md` with the boundary (consumer health apps are usually outside HIPAA), the safeguards and the owner questions; `privacy.md` logs/access/encryption rules |

Where sources disagree or stop short: WCAG 2.2 removed 4.1.1 Parsing and made 2.4.11 Focus Not Obscured (Minimum) AA while
Focus Appearance (2.4.13) is AAA; axe-core still ships "best practice" rules (landmarks, heading-one, region) that are not WCAG
conformance requirements. The department's line: WCAG 2.2 AA is the conformance target, axe serious/critical violations are
material, axe moderate/minor and best-practice rules are follow-ups. The OSI's "popular" list changes wording between site
revisions; the department uses SPDX ids and its own five classes instead of the OSI categories. The NIST framework and the GDPR
describe outcomes, not controls; the checklist turns them into the smallest set a scan or an auditor can verify (inventory file,
no personal data in logs or URLs, hashed passwords, retention stated, applicability document with dated decisions) and leaves the
legal judgement to the owner.

What our fleet has today for compliance: Google Chrome 154 is installed and the axe-core bundle sits in the npx cache, so
`checks.py` scans static HTML pages end to end (measured 2026-10-07: 11 violations found on the broken benchmark page, 7 of them
serious/critical); `pip-licenses` was added as a dev dependency for the advisory dependency inventory; the security department's
gitleaks and bandit gates and the design department's contrast tokens remain the first line for secrets and colour. The fleet's
own repository passes the licence rules (MIT declared) and carries its vendored sources with their licences.

## 1. Same shape as the other departments

The Compliance, Privacy & Accessibility department is a YAML-defined pack (`mix_agents/departments/compliance/department.yaml`):
roles with the distilled checklists appended, vendored sources pinned in `VENDORED.yaml`, evidence collected by the shared
`checks` collector. The board plans and evaluates exactly as for backend; disputes are settled by experiment.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the compliance plan rules; evaluate against the audit evidence |
| technical_ceo + codex_chair | Claude Code / Codex | plan arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, GPT-6.1 Sol, in the task worktree | WCAG 2.2 AA markup and components, personal data out of logs/URLs/third-party calls, hashed passwords, data inventory and applicability documents, LICENSE files and SPDX ids, vendored notices, dependency licence classification |
| compliance.auditor | `dept.auditor` (DeepSeek v4.1 flash, no reasoning; Qwen3 coder fallback), text only | applies `audit.md` to markup, code, the compliance documents and the scanner/axe output; VERDICT PASS/FAIL |
| coding_worker, senior_engineer | as in engineering | small pieces at the planner's discretion |

Plan rules in one paragraph: the objective is a compliance objective (task class `compliance`): pages conform to WCAG 2.2 AA,
personal data is minimal, inventoried and absent from logs and URLs, passwords are hashed, licences are declared with SPDX ids
and kept beside vendored code, and which regimes apply is recorded as dated owner decisions and open questions, never as legal
conclusions asserted as fact. One task per artefact or remediation surface, each naming the files it touches and the rule ids
it clears; no audit-everything tasks (the scanner is the audit). The worker preface tells the builder to read the
accessibility, privacy, licensing and applicability checklists first, fix markup rather than symptoms (no overlays), log ids
not people, write decisions and questions into `docs/compliance/applicability.md`, and run the checks before finishing. The
planner sees `applicability.md` and `review.md`.

## 2. What proves a compliance task done (evidence the harness collects)

1. **pytest**, run by the harness in the worktree.
2. **Tools** from `department.yaml`, each recorded when skipped:

| Tool | Runs when | Material? |
|---|---|---|
| `compliance-checks` (`python -m mix_agents.departments.compliance.checks .`) | always (300 s) | yes (exit 1) |
| `pip-licenses --summary` (dependency licence inventory) | `pyproject.toml` exists; installed as a dev dependency 2026-10-07 | no (advisory) |

   The checks module rules. Accessibility, on `.html/.htm/.jinja/.j2/.jsx/.tsx/.vue/.svelte` (and `.css/.scss` for focus):
   `A11Y-IMG-ALT`, `A11Y-HTML-LANG`, `A11Y-TITLE`, `A11Y-INPUT-LABEL` (no `label for`, wrapping label, `aria-label`,
   `aria-labelledby` or `title`), `A11Y-EMPTY-LINK`, `A11Y-EMPTY-BUTTON`, `A11Y-TABINDEX` (positive), `A11Y-CLICK-DIV` (click
   handler on a non-interactive element without role and tabindex), `A11Y-AUTOPLAY` (unmuted), `A11Y-NO-ZOOM`,
   `A11Y-OUTLINE-NONE` (outline removed with no `:focus`/`:focus-visible` style in the file). Privacy, on `.py/.js/.ts` outside
   tests: `PRIV-LOG-PII` (log/print referencing an email/phone/ssn/password/token-like attribute, key or placeholder),
   `PRIV-PII-IN-URL` (route path parameter named after personal data), `PRIV-PLAINTEXT-SECRET-FIELD` (`password` as a string
   column/field), `PRIV-PII-NO-INVENTORY` and `PRIV-INVENTORY-INCOMPLETE` (personal-data fields in code without
   `docs/compliance/data-inventory.md` mentioning purpose and retention). Licensing: `LIC-NO-LICENSE-FILE` (packaged project
   without LICENSE), `LIC-UNDECLARED`, `LIC-UNKNOWN-SPDX` (validated against the vendored SPDX list; expressions with AND/OR/WITH
   and `LicenseRef-` accepted), `LIC-VENDORED-NO-LICENSE` (`vendor/`, `third_party/`, `vendored/` directories). Applicability:
   `COMP-NO-APPLICABILITY` and `COMP-APPLICABILITY-INCOMPLETE` (eight required headings) when personal data or pages exist,
   `COMP-PLACEHOLDER` in either document. axe-core: `AXE-<rule>` for serious/critical violations on static HTML pages, run
   inside headless Chrome with the npx-cached `axe.min.js` (media and iframe sources are stripped from the scanned copy; up to
   six pages; skipped with a reason when Chrome or the bundle is missing, `--no-axe` to skip). Nested repositories (worktrees)
   and vendored directories are not scanned.
3. **The auditor** reads the changed files, the tool output and `audit.md`. Mechanical material findings are authoritative: an
   auditor PASS with mechanical material findings becomes FAIL. The report is written to
   `state/local/compliance_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources (licence, handling) |
|---|---|
| `accessibility.md` | WCAG 2.2 success criteria, input purposes, Understanding pages for the 2.2 criteria (W3C Document License, vendored verbatim); ARIA Authoring Practices patterns (W3C licence, vendored); axe-core rule descriptions (MPL-2.0, vendored) |
| `privacy.md` | NIST Privacy Framework Core (public domain, notes with the Function/Category table); GDPR principles, rights, by-design, transfers (Commission overview, notes); HIPAA safeguards and the three rules (HHS/CDC, notes; hhs.gov refused automated fetches) |
| `licensing.md` | SPDX License List data (CC0-1.0, vendored; `licenses.json` drives the id check); OSI licence categories and the Open Source Definition (CC BY 4.0 site, notes) |
| `applicability.md` | the GDPR and HIPAA notes (who is covered, the questions), WCAG conformance requirements, the OSI/SPDX material; the regimes listed beyond the owner's pack (CCPA, COPPA, PCI DSS, EAA, Section 508) are named for the owner's questions only, with no source vendored |
| `review.md` | the planner's and board's view: when the department applies, plan shape, what the reviewer verifies, material/minor split, hand-offs |
| `audit.md` | the auditor's instruction with the material/minor split and the verdict format |

## 4. Measurement

One hidden-test benchmark task, `config/bench_tasks/compliance_signup_page.yaml` (category `compliance`, task class `compliance`,
scoring `hidden_tests`, max 14 rounds, 40 direct turns): a FastAPI signup service with an inaccessible page (no lang/title/alt,
placeholder-only fields, clickable div, positive tabindex, paste blocked, zoom locked, outline removed), personal data in logs
and a `/users/{email}` route, a plaintext password column, no licence and no compliance documents. Hidden tests check the markup
rules, the privacy rules, that the stored password is not plaintext after a real request, the two documents with their headings,
the LICENSE and the declared id, and that the scanner (without axe) is clean. Run it with
`uv run python scripts/fleet.py bench --suite depts6 --categories compliance --arms fleet`. Scanner self-measurement on
2026-10-07: 18 static findings and 11 axe violations (7 serious/critical) on the broken page; 0 on the fixed fixture; the fleet's
own repository reports three true findings (no LICENSE, no declared licence, no applicability document) for the owner.

## 5. Status

2026-10-07 (wave 6): pack, checks module (static rules + axe-core through headless Chrome), six checklists, four vendored sources
(1.2 MB, 119 files) and four notes-only sources, benchmark task, tests (scanner rule coverage, fixed-fixture clean, axe in Chrome).
Deliberately not done: contrast computation (the design department's tokens own it; axe `color-contrast` reports it on static
pages), dependency licence classification is advisory (`pip-licenses` output goes to the auditor, no automatic block), no cookie
or consent-banner rules (owner decision per product), no legal conclusions anywhere. Open for the owner: the fleet repository
itself has no LICENSE and no declared licence; HHS pages could not be fetched (CDC summary used).
