# Write the Docs guide: notes only (not vendored)

- URL: https://www.writethedocs.org/guide/ (source: github.com/writethedocs/www, `docs/guide/`, commit
  91044502de03b8bbb7f1ad76d8c54e26d477768c, read 2026-10-07)
- Licence: Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (repository `LICENSE.md`). NonCommercial
  and ShareAlike terms: the text is not copied into this repository; the ideas below are restated in our own words and
  attributed to the Write the Docs community.

## What the guide says (our summary)

1. Why document at all: your own code is foreign after six months; people cannot use a project whose purpose, installation
   and usage they cannot find; documentation is the easiest first contribution; writing the docs improves the design
   because it forces the design decisions to be stated.
2. Know the audience first: users want to use the code and do not care how it works; developers want to contribute. Write
   for one of them per page. Give the information needed, not more.
3. A minimal README answers: what the project does and why it exists, how to install it, how to use it (a working example),
   where to get help, how to contribute, the licence. FAQs are a stopgap, not documentation.
4. "Docs as code": documentation lives in version control next to the code, in plain-text markup, goes through issues and
   code review, has automated tests, and is written with the same tools and workflow as the code; a feature PR can be
   blocked until its documentation is included.
5. Documentation principles: documentation is *precursory* (requirements and specs are the first draft, written before
   the code) and *participatory* (developers and users both contribute; readers can give feedback). Content should be ARID
   (accept some repetition), skimmable, exemplary (show examples), consistent, current. Sources should be nearby (close to
   the code), unique (one place per fact), and the documentation as a whole should be cumulative and complete.
6. Testing documentation: run checks on every commit (CI); the first check is that the docs build with no errors (enable
   the tool's strict or "nitpicky" mode once the docs are clean); the next is link checking (Sphinx `linkcheck`, HTMLProofer or
   a website link checker); beyond that, style/prose linters and spell checkers.
7. Starting a new doc: start simple, start with the README, grow into a docs site when the README no longer fits.
8. Style guides exist so that many writers produce one voice; adopt an existing one (the guide lists several) rather than
   inventing one.
9. Markup choice (Markdown, reStructuredText, AsciiDoc) is a tooling decision; pick the one the chosen generator and the
   contributors handle best.

What the department takes from it: the clean-machine quick start as the README's core, docs in the repo with review and
CI checks, build + link check as the minimum automated gate, one fact in one place, examples over prose.
