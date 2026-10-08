# Open Source Initiative: licences and the Open Source Definition (notes only; read 2026-10-07)

Sources: https://opensource.org/licenses (licence list and categories), https://opensource.org/osd (the Open Source
Definition). The OSI site publishes its own content under CC BY 4.0 (site footer); the licence texts belong to their
stewards and are not reproduced here. The canonical machine-readable identifiers are the SPDX ids vendored beside these
notes (`../spdx-license-list/licenses.json`, CC0-1.0), which carry an `isOsiApproved` flag per licence.

## What OSI approval means

A licence is "OSI approved" when the OSI board has found it conforms to the ten criteria of the Open Source Definition:
free redistribution; source code available; derived works allowed; integrity of the author's source code (patch-file
clauses allowed); no discrimination against persons or groups; no discrimination against fields of endeavour; the licence
travels with the distribution; it is not specific to a product; it does not restrict other software; it is technology
neutral. "Open source" on the OSI's reading therefore excludes source-available licences with field-of-use or commercial
restrictions (Business Source License, Server Side Public License, Commons Clause, the Elastic License, "non-commercial"
Creative Commons variants) even when the source is public.

## Categories the OSI list uses

- **Popular / strong community**: Apache-2.0, BSD-2-Clause, BSD-3-Clause, GPL-2.0, GPL-3.0, LGPL-2.1, LGPL-3.0, MIT,
  MPL-2.0, CDDL-1.0, EPL-2.0, AGPL-3.0 (the OSI's own "popular" set; wording varies across site revisions).
- **International**, **special purpose**, **redundant with more popular licences**, **non-reusable**, **superseded**,
  **retired/voluntarily retired**, **uncategorised**: listed for completeness; the department treats anything outside the
  popular set as "ask the owner" rather than "approved".

## Permissive vs copyleft vs network copyleft (the department's working classes)

| Class | SPDX ids (examples) | Practical obligation when used as a dependency |
|---|---|---|
| Permissive | MIT, BSD-2-Clause, BSD-3-Clause, Apache-2.0, ISC, 0BSD, Unlicense, CC0-1.0 | Keep the notice and licence text; Apache-2.0 additionally requires carrying NOTICE files and marking changed files; a patent grant comes with Apache-2.0 |
| Weak / file-level copyleft | MPL-2.0, LGPL-2.1, LGPL-3.0, EPL-2.0, CDDL-1.0 | Changes to the covered files (MPL) or the library (LGPL) must be released under the same licence; linking/using from separate files does not spread the licence; keep the licence beside the files |
| Strong copyleft | GPL-2.0, GPL-3.0 | Distributing a combined work requires the whole work's source under the GPL; a service that only runs GPL code internally does not distribute it |
| Network copyleft | AGPL-3.0 | Like GPL, plus users who interact with the software over a network must be offered the source; relevant for SaaS |
| Not open source | BUSL-1.1, SSPL-1.0, Elastic-2.0, "Commons Clause" additions, CC-BY-NC-* | Read the actual grant; usually fine to run internally, usually not fine to redistribute or offer as a competing service |

## How the department uses it

- `checklists/licensing.md`: every project declares its licence with an SPDX id and ships the LICENSE file; third-party
  code copied into the tree keeps its licence beside it; dependency licences are inventoried, copyleft and non-OSI licences
  are flagged for an owner decision before merge; licence texts are never edited.
- `checks.py` validates the declared id against `licenses.json` (LIC-UNKNOWN-SPDX), requires the LICENSE file, and
  requires a LICENSE inside any `vendor/`, `third_party/` or `vendored/` directory.
