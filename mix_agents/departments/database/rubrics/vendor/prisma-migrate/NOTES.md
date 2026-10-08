# Prisma Migrate (notes only; not vendored)

Source: https://www.prisma.io/docs/orm/prisma-migrate (repository prisma/docs @ 0264cc52def64d3ddc44693a523751f4703ac4e1,
`apps/docs/content/docs/orm/v7/prisma-migrate/`), read 2026-10-07.
Licence: none found. prisma/docs ships no LICENSE file at the pinned commit and the README states no licence, so the text is all
rights reserved by default; these notes restate the workflow in our own words. Relevant only when a project uses TypeScript + Prisma.

What the docs establish (our wording):
1. Prisma Migrate is a model-first (schema-first) migration tool: `schema.prisma` is the source of truth; the migration history is
   SQL files under `prisma/migrations/`; applied migrations are recorded in the `_prisma_migrations` table; the fourth piece of state
   is the live database schema. Drift between them is detected with a shadow database.
2. `prisma migrate dev` is a development-only command: it replays the history in a shadow database, detects drift and conflicts
   (edited or deleted applied migrations), generates a new SQL migration from schema changes, applies pending migrations, and may
   prompt to RESET (drop and recreate) the development database. Never used in production.
3. `prisma migrate deploy` is the production/CI command: applies pending migrations in order, never generates or resets.
4. `prisma migrate reset` drops/recreates the dev database and re-applies everything; `prisma db seed` re-creates data. Dev only.
5. `--create-only` produces a draft migration without applying it, so the SQL can be edited first. The documented reasons: a
   rename (by default Prisma generates CREATE new column + DROP old column, which loses data), changing the direction of a 1-1
   relation, and features the schema language cannot express (views, triggers, stored procedures).
6. Down migrations are not generated automatically: `prisma migrate diff` can emit the reverse SQL for a migration (create the down
   file before the up file; custom SQL must be reversed by hand); the down file is applied with `prisma db execute` after a failed
   up migration, then the failed migration is marked rolled back with `prisma migrate resolve --rolled-back`.
7. The documented requirements: one database per environment, disposable development databases, identical database configuration
   across environments so a migration yields the same change everywhere.
8. Baselining initialises a migration history for an existing database; squashing compresses a dev history into one migration
   before it is applied anywhere else; patching/hotfixing documents applying urgent SQL and then recording it.

Mapping to our rules: the expand -> migrate -> contract rule, "no destructive production migration without approval and a backup",
"data migrations separate from schema" and "autogenerate must be reviewed" apply unchanged; the Prisma-specific checks are: a
rename must be a hand-edited migration, a down file must exist for anything applied to production, and `migrate dev`/`reset`
never appear in CI or production scripts.
