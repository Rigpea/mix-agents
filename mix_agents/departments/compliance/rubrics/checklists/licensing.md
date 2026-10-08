## Licensing checklist (distilled from the SPDX License List (CC0-1.0, vendored under rubrics/vendor/spdx-license-list) and the OSI licence categories and Open Source Definition (notes under rubrics/vendor/osi-licenses); fleet rules marked [fleet]). Not legal advice.

The project's own licence
- MUST ship a `LICENSE` file at the repository root with the full licence text (or the owner's proprietary notice) [fleet rule LIC-NO-LICENSE-FILE: a project with a `pyproject.toml` or `package.json` and no LICENSE is MATERIAL].
- MUST declare the licence in the package metadata with an SPDX identifier or expression: `license = "MIT"` (PEP 639 `license` string, or the classifier) in `pyproject.toml`, `"license": "Apache-2.0"` in `package.json`; `"UNLICENSED"` or `"SEE LICENSE IN <file>"` for proprietary npm packages [fleet rules LIC-UNDECLARED, LIC-UNKNOWN-SPDX: the id is validated against the vendored `licenses.json`].
- MUST match the three places: the LICENSE file, the metadata field and the README's licence line say the same thing.
- MUST NOT edit a licence text; MUST NOT invent a licence ("MIT with no commercial use" is not MIT, it is a proprietary licence: say so).
- SHOULD add `SPDX-License-Identifier:` headers to source files in libraries meant for reuse; MUST keep existing headers intact.

Third-party code copied into the tree
- MUST keep the original `LICENSE` (and `NOTICE` where it exists) beside any vendored code or content, in a `vendor/`, `third_party/` or `vendored/` directory, with a `SOURCE.txt` naming the origin, the version or commit, and the date [fleet rule LIC-VENDORED-NO-LICENSE].
- MUST NOT vendor code under a licence the project cannot satisfy (GPL into a permissive library you redistribute; BUSL/SSPL/"non-commercial" into anything shipped); MUST ask the owner before vendoring anything that is not permissive or weak copyleft.
- MUST keep MPL/LGPL files in their own files and ship changes to them under the same licence; MUST carry Apache-2.0 `NOTICE` text into the project's NOTICE and mark modified files.
- MUST NOT copy text or data whose licence forbids it (CC BY-NC-*, "all rights reserved" docs): summarise in our own words with a link, as this department's `NOTES.md` files do.

Dependencies
- MUST inventory dependency licences before a release and after adding a dependency: `pip-licenses` for Python (the harness runs it as an advisory tool when installed), `license-checker`/`npm ls` output for Node; the inventory lives in `docs/compliance/licenses.md` or the SBOM.
- MUST classify each dependency: permissive (MIT, BSD, Apache-2.0, ISC) is fine; weak copyleft (MPL-2.0, LGPL) is fine when used unmodified as a library; strong copyleft (GPL) needs an owner decision for anything distributed; network copyleft (AGPL) needs an owner decision for any service; non-OSI (BUSL, SSPL, Elastic, Commons Clause) needs an owner decision always; unknown/missing licence is treated as "all rights reserved" and blocked.
- MUST pin dependencies and keep the lock file so the inventory describes what actually ships.
- MUST include the licence texts of bundled dependencies in distributed artefacts (frontend bundles, binaries, container images: a `THIRD_PARTY_NOTICES` file).

Content, models and data
- MUST record the licence of fonts, icons, images, datasets and model weights the project ships (OFL, CC BY, CC0, model-specific licences) in the same inventory; attribution requirements are implemented (credits page, NOTICE).
- MUST NOT ship code produced by copying from a source whose licence the project cannot satisfy, including code pasted from GPL repositories; generated code the fleet writes is the project's own.

Process [fleet]
- MUST run `python -m mix_agents.departments.compliance.checks .` (LICENSE present, declared id valid, vendored directories licensed) before finishing.
- MUST open a question in `docs/compliance/applicability.md` for any dependency outside the permissive class rather than deciding alone.
