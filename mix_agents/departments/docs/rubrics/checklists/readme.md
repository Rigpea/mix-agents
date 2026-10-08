## README checklist (distilled from the Write the Docs guide (notes, CC BY-NC-SA), MkDocs getting-started (BSD-2) and GitHub's community-profile docs (CC BY 4.0); fleet rules marked [fleet])

Required sections, in this order
- MUST open with one paragraph that says what the project is, who it is for and why it exists; the first screen answers "is this for me".
- MUST have a Quick start that works on a clean machine: prerequisites with versions (language runtime, package manager, services), the install command, the one command that runs the thing, and what the reader should see when it worked (exact output or a URL).
- MUST have Usage with at least one complete, copy-pasteable example and its expected result; SHOULD show the most common task, not the most impressive one.
- MUST have Configuration: every environment variable or config key the quick start depends on, with its default and whether it is required; secrets are named, never valued [fleet: `.env.example` is the source, `.env` is never committed].
- MUST have Development: how to set up for contributing, how to run the tests (the exact command the harness runs: `python -m pytest -q -p no:cacheprovider` or the project's equivalent), how to lint/format, where the docs live.
- MUST name the licence (and link `LICENSE`); SHOULD point to CONTRIBUTING, SECURITY and the code of conduct when they exist.

Truth rules
- MUST only show commands, flags, endpoints, file paths and config keys that exist in the code at this commit; a command in the README is a claim the harness can test [fleet: the docs auditor cross-checks every flag/command against the code; a fabricated one is MATERIAL].
- MUST pin or state the version each command was verified against (tool version, project version or commit) so stale instructions are detectable.
- MUST update the README in the same change as the behaviour it describes (docs-as-code: documentation is part of the feature PR).
- MUST NOT describe planned features as existing; MAY list them under a clearly marked "Roadmap" or "Not yet".

Shape
- SHOULD stay under a few screens: when the README needs a table of contents it is time for a docs site (MkDocs: `mkdocs new`, `mkdocs serve`, `mkdocs build --strict`) and the README keeps the quick start plus links.
- SHOULD use a stable structure (headings above) so readers of several projects find things in the same place; one fact in one place, link elsewhere.
- MUST NOT use FAQs as the documentation; a question that keeps coming up becomes a how-to guide or a reference entry.
