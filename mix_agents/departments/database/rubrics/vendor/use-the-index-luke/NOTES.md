# Use The Index, Luke! (notes only; not vendored)

Source: https://use-the-index-luke.com/ (the online edition of "SQL Performance Explained" by Markus Winand), read 2026-10-07.
Licence: "Copyright 2010-2026 Markus Winand. All rights reserved." No open licence; these notes restate the ideas in our own words
and the site remains the reference to read.

Key ideas (our wording):
1. An index is a B-tree whose leaf nodes are a sorted doubly linked list; lookups walk the tree, then scan leaves. Cost grows with
   the number of leaf entries scanned and the table rows fetched afterwards, not with table size alone.
2. Equality predicates on indexed columns are cheap; the index must contain the column exactly as it is compared.
3. Concatenated (multi-column) indexes are usable only from the leftmost column onward: the column order decides which queries
   the index serves. Put the equality-filtered columns first, then range columns; one well-ordered index beats several single
   column ones.
4. A function or expression applied to a column in WHERE (`UPPER(name)`, `date(created_at)`) disables the plain index; either
   rewrite the predicate or create an expression index on exactly that expression.
5. Parameterised queries (bind variables) prevent injection and let the database reuse plans; the trade-off is that the optimiser
   cannot see literal values for histograms, which rarely matters for well-indexed OLTP queries.
6. Range predicates (`BETWEEN`, `<`, `>`) use the index but stop it from serving further columns; `LIKE` uses the index only with a
   leading literal prefix (`'abc%'`), never with a leading wildcard.
7. Index performance depends on data volume and on load; tests on a small development database say nothing about production.
8. Joins need indexes on the join columns of the inner side; nested loops without them are the classic ORM N+1 shape.
9. Clustering / index-only scans: an index that contains every column the query needs avoids table access (PostgreSQL: INCLUDE
   columns, covering indexes).
10. ORDER BY and GROUP BY can be served by index order without a sort when the index order matches; otherwise the whole result is
    sorted in memory or on disk.
11. Paging: OFFSET gets slower with every page because the skipped rows are still read; keyset (seek) pagination `WHERE (sort_key,
    id) > (:last_key, :last_id) ORDER BY sort_key, id LIMIT n` is constant per page and stable under inserts.
12. Every index slows INSERT/UPDATE/DELETE because it must be maintained; indexes exist for the access paths the application has,
    not for every column.
