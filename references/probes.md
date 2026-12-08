# Checking clauses an engine supports

The function lists (`duckdb_functions()`, `pg_proc`, `SHOW FUNCTIONS`) don't include clauses and operators, so
each one gets a tiny query. `scripts/dictionary.py pull` runs every probe for the engine and saves which passed
in `account/<engine>.json`. The `needs` column in each reference file points at these ids. Keep `|` out of the
probe SQL, since it splits the table.

## DuckDB
If it parses, the clause is there. All of these passed on DuckDB v2.0.0 (2026-12-06), and a misspelled clause
and the old `x -> x + 1` lambda both failed, as they should.

| id | probe |
| --- | --- |
| qualify | `SELECT 1 AS x QUALIFY row_number() OVER (ORDER BY x) = 1;` |
| group_by_all | `SELECT 1 AS a, count(*) AS n GROUP BY ALL;` |
| order_by_all | `SELECT 1 AS a ORDER BY ALL;` |
| star_exclude | `SELECT * EXCLUDE (b) FROM (SELECT 1 AS a, 2 AS b);` |
| columns | `SELECT min(COLUMNS(*)) FROM (SELECT 1 AS a, 2 AS b);` |
| from_first | `FROM (SELECT 1 AS a) SELECT a;` |
| union_by_name | `SELECT 1 AS a UNION ALL BY NAME SELECT 2 AS a;` |
| asof_join | `SELECT * FROM (SELECT 1 AS id, 2 AS t) l ASOF JOIN (SELECT 1 AS id, 1 AS t) r ON l.id = r.id AND l.t >= r.t;` |
| lambda | `SELECT list_transform([1, 2], lambda x : x + 1);` |
| coalesce_if | `SELECT coalesce(NULL, 0), ifnull(NULL, 0), if(true, 1, 2);` |
| agg_filter | `SELECT count(*) FILTER (WHERE x > 1) FROM (VALUES (1), (2)) t(x);` |

## Postgres
Each probe runs inside `BEGIN … ROLLBACK`, so the temp tables some of them make never stay behind. Run on
Postgres 15.2 on 2026-12-07: the first 11 passed (`merge` is new in 15), and the last 8 failed, as they should on 15.

| id | probe |
| --- | --- |
| distinct_on | `SELECT DISTINCT ON (k) k, v FROM (VALUES (1, 'a'), (1, 'b')) t(k, v) ORDER BY k, v DESC;` |
| lateral | `SELECT * FROM (VALUES (1)) a(id) CROSS JOIN LATERAL (SELECT a.id + 1 AS n) b;` |
| agg_filter | `SELECT count(*) FILTER (WHERE x > 1) FROM (VALUES (1), (2)) t(x);` |
| pk_group_by | `CREATE TEMP TABLE bsql_c (id int PRIMARY KEY, name text); SELECT id, name FROM bsql_c GROUP BY id;` |
| grouping_sets | `SELECT a, count(*) FROM (VALUES (1), (2)) t(a) GROUP BY ROLLUP (a);` |
| with_ordinality | `SELECT * FROM unnest(ARRAY['x', 'y']) WITH ORDINALITY AS u(v, n);` |
| is_distinct_from | `SELECT NULL IS DISTINCT FROM 1;` |
| nullif | `SELECT 1.0 / nullif(0, 0);` |
| coalesce | `SELECT coalesce(NULL, 0);` |
| tablesample_repeatable | `CREATE TEMP TABLE bsql_s AS SELECT 1 AS g; SELECT g FROM bsql_s TABLESAMPLE BERNOULLI (10) REPEATABLE (42);` |
| merge | `CREATE TEMP TABLE bsql_m (id int); MERGE INTO bsql_m USING (VALUES (1)) v(id) ON bsql_m.id = v.id WHEN NOT MATCHED THEN INSERT VALUES (v.id);` |
| random_range | `SELECT random(1, 10);` |
| json_table | `SELECT * FROM JSON_TABLE('[1]'::jsonb, '$[*]' COLUMNS (v int PATH '$'));` |
| merge_returning | `CREATE TEMP TABLE bsql_r (id int); MERGE INTO bsql_r USING (VALUES (1)) v(id) ON bsql_r.id = v.id WHEN NOT MATCHED THEN INSERT VALUES (v.id) RETURNING *;` |
| returning_old_new | `CREATE TEMP TABLE bsql_u (x int); UPDATE bsql_u SET x = 1 RETURNING old.x, new.x;` |
| ignore_nulls | `SELECT last_value(x) IGNORE NULLS OVER () FROM (VALUES (1)) t(x);` |
| qualify | `SELECT 1 AS x QUALIFY row_number() OVER () = 1;` |
| group_by_all | `SELECT 1 AS a, count(*) AS n GROUP BY ALL;` |
| star_exclude | `SELECT * EXCLUDE (b) FROM (SELECT 1 AS a, 2 AS b) t;` |

## Snowflake
Not run by `pull` yet: Snowflake needs a connection, so `save` records these as unchecked. Compile without
running using `EXPLAIN` (it uses a little cloud-services credit). Not yet tested on a real account
(2026-12-06): confirm a supported clause compiles and an unsupported one errors before trusting a result.

| id | probe |
| --- | --- |
| qualify | `EXPLAIN SELECT 1 AS x QUALIFY ROW_NUMBER() OVER (ORDER BY x) = 1;` |
| group_by_all | `EXPLAIN SELECT 1 AS a, COUNT(*) AS n GROUP BY ALL;` |
| star_exclude | `EXPLAIN SELECT * EXCLUDE (b) FROM (SELECT 1 AS a, 2 AS b);` |
| union_by_name | `EXPLAIN SELECT 1 AS a UNION ALL BY NAME SELECT 2 AS a;` |
| asof_join | `EXPLAIN SELECT * FROM (SELECT 1 AS id, CURRENT_TIMESTAMP() AS t) l ASOF JOIN (SELECT 1 AS id, CURRENT_TIMESTAMP() AS t) r MATCH_CONDITION (l.t >= r.t) ON l.id = r.id;` |
| grouping_sets | `EXPLAIN SELECT a, COUNT(*) AS n FROM (SELECT 1 AS a) GROUP BY ROLLUP (a);` |
| pivot | `EXPLAIN SELECT * FROM (SELECT 'x' AS k, 1 AS v) PIVOT (SUM(v) FOR k IN ('x'));` |
| unpivot | `EXPLAIN SELECT * FROM (SELECT 1 AS a, 2 AS b) UNPIVOT (v FOR k IN (a, b));` |
| match_recognize | `EXPLAIN SELECT * FROM (SELECT 1 AS id, 1 AS t) MATCH_RECOGNIZE (PARTITION BY id ORDER BY t MEASURES MATCH_NUMBER() AS m ONE ROW PER MATCH PATTERN (a+) DEFINE a AS TRUE);` |
| flow | `SELECT 1 AS a ->> SELECT a FROM $1;` (the docs don't cover `->>` under `EXPLAIN`, so run it directly) |

Sources: [DuckDB 2.0 docs](https://duckdb.org/docs/2.0/) · [Postgres 19 docs](https://www.postgresql.org/docs/19/) ·
[Snowflake EXPLAIN](https://docs.snowflake.com/en/sql-reference/sql/explain) ·
[Snowflake SHOW FUNCTIONS](https://docs.snowflake.com/en/sql-reference/sql/show-functions)
