## Compliance audit checklist (the auditor applies accessibility.md, privacy.md, licensing.md and applicability.md to the changed files, the scanner output and the test run; sources as named in those files)

Report each finding as `path:line - <rule id or short rule> - one line`, grouped by file; `✓ pass` for clean files; no preamble. Then the tool block and the tests block.

Markup and styles (changed .html/.htm/.jinja/.j2/.jsx/.tsx/.vue/.svelte/.css)
- `img` without `alt` [A11Y-IMG-ALT]; `html` without `lang` [A11Y-HTML-LANG]; document without `title` [A11Y-TITLE]; form control without a label, `aria-label` or `aria-labelledby` [A11Y-INPUT-LABEL]; empty link or button [A11Y-EMPTY-LINK / A11Y-EMPTY-BUTTON]; `tabindex` greater than 0 [A11Y-TABINDEX]; click handler on `div`/`span` without role and key handling [A11Y-CLICK-DIV]; `outline: none`/`0` with no `:focus-visible` replacement [A11Y-OUTLINE-NONE]; `autoplay` with sound [A11Y-AUTOPLAY]; `user-scalable=no` or `maximum-scale=1` [A11Y-NO-ZOOM]; heading levels skipped; colour as the only signal; placeholder used as the label; custom widget without the APG roles/keys; `onpaste` blocked on password fields; targets under 24px with no spacing.

Code (changed .py/.js/.ts)
- Personal data in a log/print/metric/trace call [PRIV-LOG-PII]; personal data in a route path [PRIV-PII-IN-URL]; `password` column/field with a string type [PRIV-PLAINTEXT-SECRET-FIELD]; personal data sent to a third-party API (model, analytics, error tracker) not listed in the inventory; new personal-data fields without an inventory update; retention with no enforcement; deletion that misses a store; production data in fixtures.

Documents (docs/compliance/*.md)
- Missing `data-inventory.md` when personal-data fields exist [PRIV-PII-NO-INVENTORY]; missing `applicability.md` when personal data or pages exist [COMP-NO-APPLICABILITY]; required headings absent; placeholders (TODO/TBD/lorem); a third party in code absent from the inventory; a regime marked not applicable without a reason; a decision without a date.

Licensing (LICENSE, pyproject.toml, package.json, vendor/**, third_party/**)
- No LICENSE at the root of a packaged project [LIC-NO-LICENSE-FILE]; no declared licence [LIC-UNDECLARED]; declared id not on the SPDX list [LIC-UNKNOWN-SPDX]; vendored directory without a LICENSE [LIC-VENDORED-NO-LICENSE]; licence text edited; metadata and LICENSE disagree; copyleft or non-OSI dependency added without a decision line in `applicability.md`.

Tool block (from the harness): the scanner's findings by rule; the axe block (pages scanned, violations by impact and rule id, or "axe skipped: <reason>"); pip-licenses output when present; each tool that was skipped and why.

Tests block (from the harness run): executed / passed / failed; a failed test on code this task wrote is material.

What counts as MATERIAL (the only findings that fail a verdict): any A11Y-*, PRIV-*, LIC-* or COMP-* finding on files this task wrote; a serious or critical axe violation on a page this task wrote; personal data in logs, URLs, analytics or a third-party call; a plaintext password column; a missing or placeholder inventory or applicability document when its trigger is present; a missing LICENSE or invalid licence id; vendored code without its licence; a copyleft/non-OSI dependency added without an owner decision; a legal conclusion asserted without its reason; a failed test on this task's code.

Everything else is MINOR: moderate/minor axe items, heading nits, missing `autocomplete` on non-personal fields, inventory rows with incomplete retention on non-sensitive data, style of the documents, licence inventory gaps for fonts/icons. Never report code the task did not touch except where a changed file depends on it.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
