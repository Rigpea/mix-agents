## Reference documentation checklist (distilled from Diátaxis "Reference" (CC BY-SA, restated), MkDocs configuration/CLI docs (BSD-2) and the Write the Docs testing notes; fleet rules marked [fleet])

What reference is
- MUST describe the machinery as it is, neutrally and completely: APIs, CLI commands, configuration keys, file formats, error codes; MUST NOT teach, persuade or walk through tasks (those are tutorials and how-to guides).
- MUST mirror the structure of the code: one entry per public command, endpoint, function, class or setting, in the order and grouping the code uses, so a reader can navigate the docs and the code in parallel.

Generated or verified
- SHOULD generate reference from the code where the toolchain allows it (OpenAPI from the app, `--help` text from the CLI, docstrings) and build it in CI so it cannot drift [fleet: the backend department already exports OpenAPI; the docs department links to that export rather than retyping it].
- MUST verify hand-written reference against the code at the commit it documents: every flag, parameter, default, type, status code and error listed MUST exist with that exact name and default [fleet: the docs auditor diffs the reference against `--help`, the OpenAPI document and the settings module; a mismatch is MATERIAL].
- MUST record what version or commit the reference describes; a reference page without a version is unverifiable.

Entry pattern (every entry the same shape)
- MUST give: name; signature or syntax; purpose in one sentence; parameters/options with type, default, required/optional and allowed values; return value or response shape; errors or exit codes; one minimal example; related entries.
- MUST state defaults explicitly ("default: 20, maximum: 100") and units ("seconds", "bytes"); MUST mark deprecated items with the replacement and the version.
- SHOULD include an example that is executable and whose output is shown; examples are tests of the reference.

Completeness and consistency
- MUST document every public surface the project exposes; an undocumented public flag or endpoint is a documentation defect, not an omission.
- MUST use the same terms the code uses (do not rename concepts in prose); keep a glossary only for terms the code does not name.
- MUST keep reference austere: no opinions, no "simply", no marketing; link to explanation for the why.
