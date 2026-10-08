## Migration review skill (what to check in a migration diff before it is accepted; sources: Alembic docs, Prisma notes, PostgreSQL ddl/indices/mvcc; GIT-016)

For every migration file in the diff
1. Direction: `upgrade()` and `downgrade()` both present and inverse of each other (Prisma: a down SQL file exists). Missing or `pass` downgrade on a reversible change = MATERIAL.
2. Scope: one logical change; schema and data changes in separate files; the slug describes the change.
3. Destructiveness: any DROP, TRUNCATE, type narrowing, `NOT NULL` on a populated column, rename rendered as drop+add -> requires the expand -> migrate -> contract split, the owner's approval, a backup reference and a rollback plan (GIT-016). Missing any of these = MATERIAL.
4. Locks and size: for tables that may be large, statements use `CONCURRENTLY` for indexes (outside a transaction), `NOT VALID` + `VALIDATE` for constraints, batched backfills; a whole-table rewrite in one transaction = MATERIAL on a large table, MINOR otherwise with a note.
5. Autogenerate artefacts: unintended drops, type churn from `compare_type`, server-default churn, missing indexes on new foreign keys; each reviewed and either kept with a reason or removed.
6. Constraints: new columns carry NOT NULL/CHECK/UNIQUE/FK where the model implies an invariant; a foreign key without ON DELETE policy or without an index = MATERIAL.
7. Reproducibility: the history runs from scratch on an empty database and the pending migrations run on a populated test database (the task's evidence shows both runs); SQLite targets use batch mode.
8. Environment hygiene: no `migrate dev`, `migrate reset`, `db push`, `alembic stamp` or ad-hoc SQL against shared environments in scripts or CI.
9. Documentation: the migration comment or the task summary states what the change is for, the rollout order (expand/contract step number), and which deploy it belongs to.

Verdict rule: any MATERIAL item fails the task; MINOR items are reported with the file:line and left to the owner.
