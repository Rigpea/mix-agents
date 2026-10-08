## Queries checklist (distilled from PostgreSQL "Performance Tips" (perform.sgml: EXPLAIN), "Concurrency Control" (mvcc.sgml), "Indexes" and Use The Index, Luke notes; backend static scan rule SEC-SQL-STR applies)

Parameterised, explained, indexed
- MUST pass values as parameters (bound variables), never build SQL from strings (`f"..."`, `%`, `.format`, `+`); string-built SQL is MATERIAL (backend SEC-SQL-STR; UTIL 5).
- MUST show an `EXPLAIN (ANALYZE, BUFFERS)` plan for every query an endpoint's latency depends on, taken on a database of representative size, and MUST fix a sequential scan on a large table or a nested loop without an index before the task is done [PG perform "Using EXPLAIN", "EXPLAIN ANALYZE"].
- MUST write predicates the index can use: no function on the indexed column (or an expression index), leading-literal `LIKE` only, leading-column use of multicolumn indexes [UTIL 3, 4, 6].
- MUST paginate large results with keyset (seek) pagination, never `OFFSET` beyond small pages [UTIL 11; backend api rules].
- MUST NOT issue a query per row (N+1): load related rows with a join or an `IN (...)` batch; MUST select only the columns needed when the table is wide [UTIL 8].

Transactions and concurrency
- MUST bound every unit of work in one transaction with the smallest scope that keeps the invariants; MUST NOT hold a transaction open across network calls or user waits [PG mvcc].
- MUST know the isolation level: PostgreSQL defaults to Read Committed; use Repeatable Read or Serializable for multi-statement invariants and be prepared to retry serialization failures (SQLSTATE 40001) [PG mvcc "Transaction Isolation", "serialization failure"].
- MUST make writes idempotent where retries happen: a unique constraint + `INSERT ... ON CONFLICT`, or an idempotency key table in the same transaction (backend idempotency/key-store) [fleet].
- SHOULD use `SELECT ... FOR UPDATE` / `FOR UPDATE SKIP LOCKED` for queue-like tables and advisory locks for cross-row invariants instead of application-level locking [PG mvcc "Explicit Locking"].
- MUST NOT rely on the ORM's default lazy loading in request paths; name the loading strategy [fleet].

Evidence the harness looks for
- Changed queries come with a test that exercises them against a real database (Testcontainers Postgres when Docker is present, else SQLite with the known differences noted) and, for hot paths, the EXPLAIN output committed under `docs/db/explain/` or quoted in the task summary [fleet].
