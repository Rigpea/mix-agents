## Schema checklist (distilled from PostgreSQL docs "Data Definition" (ddl.sgml: constraints), "Indexes" (indices.sgml) and Use The Index, Luke (notes); rule ids: [PG-DDL], [PG-IDX], [UTIL], [fleet] = ours)

Constraints are the invariants
- MUST declare every invariant the application relies on as a database constraint, not only as application code: `NOT NULL`, `UNIQUE`, `CHECK`, `FOREIGN KEY`, exclusion where ranges must not overlap [PG-DDL "Constraints"].
- MUST give every foreign key an explicit `ON DELETE` policy (`RESTRICT` by default; `CASCADE` only for true ownership such as order -> order_items; `SET NULL` only when the column is nullable and the row stays meaningful) [PG-DDL "Foreign Keys"]; MUST index foreign-key columns (PostgreSQL does not do it for you) [PG-IDX].
- MUST use a unique constraint (or unique partial index) wherever a check-then-insert would otherwise race; idempotent writes rely on it [PG-DDL "Unique Constraints"; fleet].
- MUST NOT model attributes as entity-attribute-value tables or JSON blobs when the attribute set is known; JSONB only for genuinely open-ended data, with CHECK or a validated schema in the application [fleet].

Types and naming
- MUST use `timestamptz` for instants, `date` for calendar dates, `numeric(p, s)` for money and other exact decimals (never float), `text` with a CHECK length where a bound matters, `boolean` not `integer` flags, `bigint` surrogate keys or UUIDs (state which and why) [PG-DDL; fleet].
- MUST name tables in snake_case singular-or-plural consistently with the repository, primary keys `id`, foreign keys `<entity>_id`, indexes `<table>_<cols>_idx`, constraints `<table>_<cols>_key|_fkey|_check` so migrations can reference them [fleet].
- SHOULD prefer a surrogate key plus a unique natural key over a natural primary key that may change; a composite natural key is acceptable for pure association tables [fleet].
- MUST record `created_at timestamptz NOT NULL DEFAULT now()` and, when rows change, `updated_at` maintained by the application or a trigger [fleet].

Indexes for access paths
- MUST create an index for every access path the application has (filters, joins, sort orders used by endpoints) and MUST NOT create indexes for columns no query uses; every index costs writes [UTIL 12; PG-IDX].
- MUST order multicolumn index columns so equality-filtered columns come first and the range or sort column last; the index serves only predicates on its leading columns [PG-IDX "Multicolumn Indexes"; UTIL 3].
- SHOULD use partial indexes for predicates that select a small, stable subset (`WHERE deleted_at IS NULL`), expression indexes for functions used in WHERE (`lower(email)`), and `INCLUDE` columns for index-only scans on hot queries [PG-IDX "Partial Indexes", "Indexes on Expressions", "Index-Only Scans and Covering Indexes"; UTIL 4, 9].
- MUST NOT use partial indexes as a substitute for partitioning [PG-IDX].
- MUST build indexes on live tables with `CREATE INDEX CONCURRENTLY` (outside a transaction block) so writes are not blocked [PG-IDX "Building Indexes Concurrently"].

Multi-tenant and soft-delete shapes
- SHOULD carry `tenant_id` on every tenant-owned table, include it as the leading column of the tenant's indexes, and reference it in composite foreign keys so rows cannot cross tenants [PG-DDL foreign-key example; fleet].
- SHOULD prefer `deleted_at timestamptz NULL` to hard deletes when history or undo matters, with a partial index on the live rows [fleet].
