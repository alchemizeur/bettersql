---
last_pulled: 2026-12-07
docs_version: 19
docs: https://www.postgresql.org/docs/19/
release_notes: https://www.postgresql.org/docs/release/
---
# Postgres features to prefer (tier 1)

Checked against the Postgres 19 docs and release notes on 2026-12-07. Links are pinned to /docs/19/, since
/docs/current/ moves with each release. **since** is the first version that has it: rows marked ≤15 ran on
Postgres 15.2 on 2026-12-07 (versions before 15 aren't checked, and 14 is out of support as of Nov 2026). Newer
rows come from that version's release notes or docs. Check the person's version before using a 16+ row.

| construct | replaces | since | needs | doc | checked |
| --- | --- | --- | --- | --- | --- |
| `SELECT DISTINCT ON (k) … ORDER BY k, ts DESC` | subquery with `row_number()` + `WHERE rn = 1` for "latest row per key" | ≤15 | probe:distinct_on | [select](https://www.postgresql.org/docs/19/sql-select.html#SQL-DISTINCT) | 2026-12-07 |
| `CROSS JOIN LATERAL (… ORDER BY … LIMIT n)` | ranked subquery for "top n per group" | ≤15 | probe:lateral | [select](https://www.postgresql.org/docs/19/sql-select.html#SQL-FROM) | 2026-12-07 |
| `count(*) FILTER (WHERE …)`, `sum(x) FILTER (WHERE …)` | `sum(CASE WHEN … THEN 1 ELSE 0 END)` | ≤15 | probe:agg_filter | [aggregate expressions](https://www.postgresql.org/docs/19/sql-expressions.html#SYNTAX-AGGREGATES) | 2026-12-07 |
| `bool_or(…)` / `bool_and(…)` | `max(CASE WHEN … THEN 1 ELSE 0 END) = 1` | ≤15 | fn:bool_or, fn:bool_and | [aggregates](https://www.postgresql.org/docs/19/functions-aggregate.html) | 2026-12-07 |
| `GROUP BY t.id` (the primary key), then select `t.name` too | listing every column of `t` in `GROUP BY` (works only when the table's primary key is grouped) | ≤15 | probe:pk_group_by | [group by](https://www.postgresql.org/docs/19/sql-select.html#SQL-GROUPBY) | 2026-12-07 |
| `GROUP BY ROLLUP (…)` / `CUBE` / `GROUPING SETS` | `UNION ALL` of the same query at several levels | ≤15 | probe:grouping_sets | [group by](https://www.postgresql.org/docs/19/sql-select.html#SQL-GROUPBY) | 2026-12-07 |
| `string_agg(v, ',' ORDER BY v)` | sorting in a subquery before aggregating | ≤15 | fn:string_agg | [aggregates](https://www.postgresql.org/docs/19/functions-aggregate.html) | 2026-12-07 |
| `unnest(…) WITH ORDINALITY` | `row_number()` to number items after unnesting | ≤15 | probe:with_ordinality | [table functions](https://www.postgresql.org/docs/19/queries-table-expressions.html#QUERIES-TABLEFUNCTIONS) | 2026-12-07 |
| `generate_series(start, stop, interval '1 day')` | a calendar table or recursive CTE for a date spine | ≤15 | fn:generate_series | [set-returning functions](https://www.postgresql.org/docs/19/functions-srf.html) | 2026-12-07 |
| `a IS DISTINCT FROM b` | `(a <> b OR (a IS NULL) <> (b IS NULL))` for null-safe comparison | ≤15 | probe:is_distinct_from | [comparison](https://www.postgresql.org/docs/19/functions-comparison.html) | 2026-12-07 |
| `x / nullif(y, 0)` | `CASE WHEN y = 0 THEN NULL ELSE x / y END` | ≤15 | probe:nullif | [conditional](https://www.postgresql.org/docs/19/functions-conditional.html) | 2026-12-07 |
| `coalesce(x, 0)` | `CASE` for null-to-zero | ≤15 | probe:coalesce | [conditional](https://www.postgresql.org/docs/19/functions-conditional.html) | 2026-12-07 |
| `setseed(0.42)` then `random()`; `TABLESAMPLE BERNOULLI (10) REPEATABLE (42)` | unseeded random draws that change every run | ≤15 | fn:setseed, probe:tablesample_repeatable | [math](https://www.postgresql.org/docs/19/functions-math.html#FUNCTIONS-MATH-RANDOM-TABLE), [select](https://www.postgresql.org/docs/19/sql-select.html#SQL-FROM) | 2026-12-07 |
| `MERGE INTO … USING … WHEN MATCHED / WHEN NOT MATCHED` | separate `UPDATE` + `INSERT` to sync one table to another | 15 | probe:merge | [merge](https://www.postgresql.org/docs/19/sql-merge.html) | 2026-12-07 |
| `any_value(x)` | `min(x)` or adding `x` to `GROUP BY` when any value will do | 16 | fn:any_value | [aggregates](https://www.postgresql.org/docs/19/functions-aggregate.html) | 2026-12-07 |
| `random(min, max)` | `floor(random() * (max - min + 1) + min)` | 17 | probe:random_range | [math](https://www.postgresql.org/docs/19/functions-math.html#FUNCTIONS-MATH-RANDOM-TABLE) | 2026-12-07 |
| `JSON_TABLE(…)` | a stack of `->>` and `jsonb_array_elements` to turn JSON into rows | 17 | probe:json_table | [JSON functions](https://www.postgresql.org/docs/19/functions-json.html) | 2026-12-07 |
| `MERGE … RETURNING`, `WHEN NOT MATCHED BY SOURCE` | a follow-up `SELECT` / separate `DELETE` after a `MERGE` | 17 | probe:merge_returning | [merge](https://www.postgresql.org/docs/19/sql-merge.html) | 2026-12-07 |
| `RETURNING old.x, new.x` | a `SELECT` before the `UPDATE` to keep the old values | 18 | probe:returning_old_new | [update](https://www.postgresql.org/docs/19/sql-update.html) | 2026-12-07 |
| `last_value(x) IGNORE NULLS OVER (…)` (also `lag`, `lead`, `first_value`, `nth_value`) | the count-then-group trick to fill forward the last non-null value | 19 | probe:ignore_nulls | [window functions](https://www.postgresql.org/docs/19/functions-window.html) | 2026-12-07 |

## Different from DuckDB (don't carry these over)
- **No `QUALIFY`, `* EXCLUDE`, `ASOF JOIN`, `UNION BY NAME` or lambdas**, through Postgres 19. Use `DISTINCT ON` or a
  subquery for window filters, name the columns, and use `LATERAL … ORDER BY … LIMIT 1` for the closest row in time.
- **No DuckDB-style `GROUP BY ALL`.** Postgres accepts `GROUP BY ALL a`, but there `ALL` means "keep duplicate
  grouping sets" (the default), so it does nothing. `GROUP BY ALL` with no columns is a syntax error. List the
  columns, or group by the primary key.
- **No `arg_max` / `max_by`**, through 19. Use `DISTINCT ON` or `LATERAL … LIMIT 1`.
- **`1 / 2` is 0.** Dividing two integers truncates toward zero; cast one side (`1::numeric / 2`) for a fraction.
- **No `if()` or `ifnull()`.** Use `CASE` or `coalesce`.
- **`->>` returns text from JSON by key** (`j->>'family'`), not by JSONPath as in DuckDB.
- **`ORDER BY ALL` and `FROM`-first don't exist.**

Sources: [Postgres 19 docs](https://www.postgresql.org/docs/19/) ·
[versioning policy](https://www.postgresql.org/support/versioning/) · release notes for
[15](https://www.postgresql.org/docs/15/release-15.html), [17](https://www.postgresql.org/docs/17/release-17.html),
[18](https://www.postgresql.org/docs/18/release-18.html), [19](https://www.postgresql.org/docs/19/release-19.html)
