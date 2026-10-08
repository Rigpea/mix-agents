## Recovery checklist (distilled from PostgreSQL "Backup and Restore" (backup.sgml: SQL dump, pg_dumpall, large databases, file-system backup, continuous archiving and PITR); [fleet] = ours)

Backups exist only if a restore has been tested
- MUST state the RPO (how much data may be lost) and RTO (how long recovery may take) per database and choose the backup method from them: `pg_dump` custom format (`-Fc`, parallel with `-j`) for logical, periodic backups; continuous archiving of WAL plus base backups for point-in-time recovery when the RPO is minutes [PG backup "SQL Dump", "Continuous Archiving and Point-in-Time Recovery"].
- MUST restore every backup kind into a scratch database on a schedule and after any change to the backup job, and record the command, duration and row counts compared; an untested backup counts as no backup [PG backup "Restoring the Dump"; fleet].
- MUST back up globals (roles, tablespaces) with `pg_dumpall --globals-only` alongside per-database dumps; restoring a `pg_dumpall` output needs superuser access [PG backup "Using pg_dumpall"].
- SHOULD compress and, for very large databases, split or use the custom/parallel dump formats; `pg_restore` can restore selected objects and in parallel [PG backup "Handling Large Databases"].

Before a risky change (GIT-016)
- MUST take (or verify the freshness of) a backup before any destructive migration or bulk data change in a shared environment; the migration task names the backup id [fleet; GIT-016].
- MUST write the rollback plan with the change: the down migration, the data that cannot be recovered by it (rows deleted, columns dropped), and the restore procedure that covers that gap [fleet; Prisma notes 6].
- MUST NOT treat a successful migration as a successful deploy; the deploy gate is separate (GIT-016).

Runbook fields (docs/db/recovery.md)
- Database, environment, backup method and schedule, retention, where backups live and who can read them, RPO/RTO, last successful restore test (date, duration, verification), step-by-step restore (logical: `pg_restore -d ... -j N`; PITR: base backup + `recovery_target_time`), post-restore checks (row counts, constraints, application smoke test), owner and escalation [PG backup; fleet].
