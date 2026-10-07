# FastAPI Best Practices (zhanymkanov/fastapi-best-practices) — read, not vendored

- URL: https://github.com/zhanymkanov/fastapi-best-practices (README.md 33 KB, AGENTS.md 17 KB), commit 5e00aa6095521f0d00e4eec2ef0afa44cd566af4, read 2026-10-07.
- Licence: none declared. The repository has no LICENSE file and neither README.md nor AGENTS.md states a licence (checked
  2026-10-07). Without a licence the text is all-rights-reserved by default, so it is not copied here. Its conventions are
  restated in our own words in `rubrics/checklists/fastapi.md`; the checklist cites this repository as its source.
- What it is: a practitioner's conventions for production FastAPI, written from startup experience, plus an AGENTS.md
  addressed to coding agents that repeats the same rules in an agent-friendly form.
- Topics it covers (headings, for navigation): project structure (domain packages rather than file-type folders, each with
  router / schemas / models / service / dependencies / constants / exceptions); async routes vs sync routes and the cost of
  blocking the event loop; Pydantic usage (custom base model, settings via BaseSettings, validation at the edge); dependency
  injection for validation and auth and for chaining/caching dependencies; REST conventions (consistent paths, response
  models, status codes); background tasks; database naming conventions and migrations with Alembic (reversible, named
  revisions); testing with an async client from day one; linting and formatting; production settings; and a section of
  smaller rules (do not do heavy work at import time, set response models explicitly, raise typed exceptions, hide docs in
  production, etc.).
- How the department uses it: the planner and the FastAPI worker prompt carry `checklists/fastapi.md`; the auditor checks
  the diff against the same list. Nothing from this repository is quoted.
