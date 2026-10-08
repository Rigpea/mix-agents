# Database department: organisation proposal (2026-10-07)

## 0. What we learned from the resources

Five resources, from the owner's catalog (D07). Licences were read from the repository LICENSE/COPYRIGHT files or the site
footer on 2026-10-07; vendored copies are pinned to the commit read that day in `mix_agents/departments/database/VENDORED.yaml`
and sit under `rubrics/vendor/<name>/` with LICENSE and SOURCE.txt. Two sources could not be copied (no licence); each has a
`NOTES.md` with the URL, the licence statement and a summary in our own words. Our distillations live in `rubrics/checklists/`.

| Resource | What it actually is | Licence | What we take from it |
|---|---|---|---|
| PostgreSQL documentation (postgres/postgres `doc/src/sgml`: indices, perform, backup, mvcc, ddl; the web chapters "Indexes", "Performance Tips", "Backup and Restore", "Concurrency Control", "Data Definition") | The reference for schema constraints (NOT NULL / UNIQUE / CHECK / FK with ON DELETE policies / exclusion), index kinds (multicolumn leading-column rule, partial, expression, covering/INCLUDE, `CREATE INDEX CONCURRENTLY`), `EXPLAIN` / `EXPLAIN ANALYZE`, isolation levels and serialization failures, explicit locking, `pg_dump`/`pg_dumpall`/`pg_restore`, continuous archiving and PITR | The PostgreSQL Licence (permissive; copy/modify/distribute with the notice) | Vendored (5 SGML chapters, 740 KB). The normative facts behind `schema.md`, `queries.md`, `recovery.md` and the lock/size rules in `migrations.md` |
| Alembic (sqlalchemy/alembic `docs/build`: tutorial, autogenerate, batch, cookbook, ops) | The migration tool for SQLAlchemy stacks: revision files with `upgrade()`/`downgrade()`, `alembic upgrade head`, autogenerate and exactly what it does and does not detect (renames come out as drop + add), batch "move and copy" mode for SQLite, cookbook recipes for data migrations and building a database from scratch | MIT | Vendored (5 docs). The migration mechanics and the autogenerate-review rule in `migrations.md` and `review.md` |
| Prisma Migrate documentation (prisma/docs, `apps/docs/content/docs/orm/v7/prisma-migrate`) | The model-first migration workflow for TypeScript/Prisma stacks: `migrate dev` (development only, shadow database, resets), `migrate deploy` (CI/production), `--create-only` to edit SQL before applying (renames otherwise lose data), down migrations generated with `migrate diff`, baselining, squashing, hotfixing | none found in the repository (no LICENSE, no statement): all rights reserved by default | Notes only (`rubrics/vendor/prisma-migrate/NOTES.md`). The Prisma-specific checks in `migrations.md`; only applied when a project uses Prisma |
| Use The Index, Luke! (Markus Winand) | The online "SQL Performance Explained": B-tree anatomy, concatenated index column order, function-based predicates, bind variables, range and LIKE, joins, index-only scans, index-served sorting, keyset versus offset paging, index maintenance cost on writes | Copyright 2010-2026 Markus Winand, all rights reserved | Notes only (`rubrics/vendor/use-the-index-luke/NOTES.md`). The index-reasoning rules in `schema.md` and `queries.md` |
| PostgreSQL backup/restore chapter | Covered by the vendored `backup.sgml`: dump formats, parallel dump/restore, globals, large databases, continuous archiving and point-in-time recovery | The PostgreSQL Licence | The RPO/RTO, tested-restore and runbook rules in `recovery.md` |

Where the sources meet: PostgreSQL's chapters are the authority for what the database does; Alembic and Prisma describe how a
migration history is produced and applied; Use The Index, Luke gives the reasoning for which indexes to create. None of them
states the expand -> migrate -> contract rule or the "no destructive production migration without approval and a tested backup"
rule as such; those are the fleet's own (consistent with the Git department's GIT-016 "merging is not deploying; migrations
need a rollback plan").

What our fleet has today for data: the backend department has a `backend.data` role whose prompt names expand/contract
migrations, repositories, transactions and the outbox, and its plan rules say "data/expand-contract-migration" is a building
block; the backend static scan flags string-built SQL (`SEC-SQL-STR`) as material; `sqlfluff` is installed in the harness
environment (dev dependency added tonight) but nothing runs it; Alembic is not a fleet dependency. What is missing: a check
that a model change ships with a migration, a check that every migration has a reverse path, a lock/size review for large
tables, EXPLAIN evidence for hot queries, a real-database test rule (Testcontainers when Docker is present), and any restore
test or recovery runbook. The `review.md` skill and the `audit.md` checklist in this department are written so the harness can
run sqlfluff on changed `.sql` and a migration-shape check, and the auditor can judge the rest.

## 1. Same shape as the other departments

The database department is a YAML-defined pack (`mix_agents/departments/database/department.yaml`) with evidence kind `checks`.

| Role | Runtime | Does |
|---|---|---|
| technical_manager (lead) + codex_manager | Claude Code / Codex | decompose with the database plan rules, `migrations.md` and `review.md`; evaluate against the checks evidence |
| technical_ceo + codex_chair | Claude Code / Codex | arbitration, guidance, dispute judge |
| **codex_builder** (default implementer, direct build) | Codex, in the task worktree | schemas with explicit constraints, deliberate types, expand/migrate/contract migrations with working downgrades, indexes with EXPLAIN notes, parameterised queries, restore tests; task class `database` |
| backend.data | OpenRouter | small isolated pieces |
| debug_worker, senior_engineer | as in engineering | diagnosis; hard pieces |
| database.auditor | `dept.auditor` | applies `audit.md` to the diff of models, migrations and queries |

Plan rules in one paragraph: make persistence safe, evolvable, consistent and recoverable; every migration has a real downgrade; destructive DDL needs an `# approved-destructive: <owner, date, backup>` marker, otherwise expand then migrate then contract; no dynamic migration structure; no string-built SQL; sqlfluff on SQL files is advisory; important queries ship with an EXPLAIN note; constraints carry invariants; backups are only real with a restore test; no review or "run migrations" tasks. Minimum 16 rounds, $0.50 task cap.

The worker preface: expand before contract, reversible migrations, a constraint for every invariant, parameterised queries only, an index for each stated access path, tests against a real database when Docker is available (Testcontainers) and SQLite otherwise, the suite and the database checks run before finishing.

## 2. What proves a database task done (evidence the harness collects)

1. **pytest** in the worktree.
2. **Configured tools**:

| Tool | Command | Condition | Material? |
|---|---|---|---|
| db-checks | `python -m mix_agents.departments.database.checks .` | always | yes, non-zero exit |
| sqlfluff | `python -m sqlfluff lint --dialect postgres .` | a changed `*.sql` | advisory, 180 s |
| alembic-heads | `python -m alembic heads` | `alembic.ini` exists | advisory |

3. **Database mechanical rules** (`database/checks.py`, migration modules under `migrations/`, `file:line`, exit 1 = MATERIAL): DB-NO-DOWNGRADE (no `downgrade()`), DB-EMPTY-DOWNGRADE (a stub downgrade), DB-DESTRUCTIVE (drop column/table or similar without the approved-destructive marker), DB-DYNAMIC (migration structure built in a loop), DB-STRING-SQL (string-built SQL in a migration).
4. **The auditor** reads the changed files, the test run and the tool output with `audit.md`; material mechanical findings override a PASS. Report: `state/local/database_evidence/<objective>/<task>/attempt-N/audit.md`.

## 3. Rules the owner's resources gave us (where they live)

| Checklist | Sources | Licence handling |
|---|---|---|
| `schema.md` | PostgreSQL docs "Data Definition" (ddl.sgml), "Indexes" (indices.sgml), Use The Index, Luke | PostgreSQL Licence, vendored under `rubrics/vendor/postgresql-docs` with the notice; Use The Index, Luke copyright Markus Winand, notes only |
| `migrations.md` | Alembic tutorial, autogenerate, batch, cookbook; Prisma Migrate notes; PostgreSQL ddl/indices; GIT-016 and the backend data rules | Alembic MIT vendored; prisma/docs has no licence at the pinned commit, notes only |
| `queries.md` | PostgreSQL "Performance Tips" (EXPLAIN), "Concurrency Control" (mvcc.sgml), "Indexes", Use The Index, Luke notes; the backend static rule on string SQL | as above |
| `recovery.md` | PostgreSQL "Backup and Restore" (SQL dump, pg_dumpall, large databases, file-system backup, continuous archiving and PITR) | PostgreSQL Licence; [fleet] rules marked |
| `review.md` | Alembic docs, Prisma notes, PostgreSQL ddl/indices/mvcc, GIT-016 | the migration review skill |
| `audit.md` | the five files above plus the harness output | auditor instruction |

## 4. Measurement

One hidden-test benchmark task: `config/bench_tasks/db_expand_contract_rename.yaml` (category `database`, task class `database`, scoring `hidden_tests`, 16 rounds / 40 direct turns). Rename `users.email` to `users.email_address` as an expand/contract pair of Alembic-style modules: expand adds, backfills and indexes; contract makes NOT NULL and drops the old column under the approved-destructive marker with a downgrade that restores and backfills; models updated; structural tests in `tests/test_migrations.py`; the database checks clean. Run:

```
uv run python scripts/fleet.py bench --suite depts3 --categories database --arms fleet
```

Live run pending tonight; results recorded in `docs/overnight-2026-10-07.md`.

## 5. Status

Built 2026-10-07, committed in the wave 3 commit. sqlfluff is installed (dev dependency) and advisory; alembic heads only runs where an `alembic.ini` exists; no Docker-backed Testcontainers run is configured as a harness tool (the builder uses SQLite when Docker is absent). Prisma Migrate and Use The Index, Luke are notes only; no EXPLAIN plan is collected mechanically, the EXPLAIN note is the auditor's check.
