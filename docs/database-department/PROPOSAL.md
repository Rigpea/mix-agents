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
