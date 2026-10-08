## Database audit checklist (the auditor applies schema.md, migrations.md, queries.md, recovery.md and review.md to the changed files, the diff, the harness test run and the sqlfluff / migration tool output; sources as named in those files)

Report each finding as `path:line - <rule id or short rule> - one line`, grouped by file; `✓ pass` for clean files; no preamble. Then the migrations block and the tests block.

Code and SQL (changed files)
- Destructive change (DROP, TRUNCATE, type narrowing, NOT NULL on populated column, rename rendered as drop+add) without the expand/contract split, an approval reference, a backup reference and a rollback plan.
- Migration without a working `downgrade()` / down SQL, or with dynamic structure (loops, environment-dependent DDL) that cannot be reviewed.
- Schema change in models without a migration, or a migration that does not match the model change.
- Missing constraint on an invariant the code assumes (NOT NULL, UNIQUE for check-then-insert, FK, CHECK); FK without ON DELETE policy or without an index.
- String-built SQL (f-string, `%`, `.format`, `+`, interpolated `text()`), `executescript` on data, raw SQL without parameters.
- Missing index for an access path the task states (filter, join, sort), wrong multicolumn order, function on an indexed column in a hot query, OFFSET pagination on large tables, N+1 loops.
- Long-held transactions, missing retry on serialization failure where Serializable/Repeatable Read is used, check-then-write without a lock or constraint.
- Development-only commands (`migrate dev`, `migrate reset`, `db push`, `alembic stamp`) in CI or deploy scripts.
- Wrong types: float for money, timestamp without time zone for instants, text flags for booleans.

Migrations block (from the harness): `alembic` history/heads output or Prisma status when available, sqlfluff findings on changed `.sql`, whether the history ran from scratch and on the populated fixture, the lock/size note for large tables.

Tests block (from the harness run): executed / passed / failed; a changed query or migration without a test on a real database (Testcontainers) or the SQLite fallback with differences noted is material for the code this task wrote; `executed=0` on a task that changed persistence code is material unless the task was documentation only.

What counts as MATERIAL (the only findings that fail a verdict): a destructive or irreversible change without the split/approval/backup/rollback; a migration without downgrade or that cannot be reviewed; a schema change without a migration; a missing constraint on an invariant; string-built SQL; a missing or wrong index for a stated access path; dev-only commands in shared environments; wrong money/time types; a failed harness test on code this task wrote.

Everything else is MINOR: naming, comments, index naming, docstrings, "consider", style, suggestions for columns the task did not touch. Never report code the task did not change except where a new query depends on an existing missing index.

End with `VERDICT: PASS` or `VERDICT: FAIL`, then `material: N, minor: M`.
