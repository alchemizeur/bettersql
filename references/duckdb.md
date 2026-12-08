---
last_pulled: 2026-12-08
docs_version: 2.0
docs: https://duckdb.org/docs/2.0/
release_notes: https://github.com/duckdb/duckdb/releases
---
# DuckDB features to prefer (tier 1)

Checked against the DuckDB 2.0 docs on the date in each row, and run on DuckDB v2.0.0 on 2026-12-06. duckdb.org/docs redirects to the newest version,
so links are pinned to /docs/2.0/.

| construct | replaces | needs | doc | checked |
| --- | --- | --- | --- | --- |
| `QUALIFY` | subquery with `row_number()` + `WHERE rn = 1` | probe:qualify | [qualify](https://duckdb.org/docs/2.0/sql/query_syntax/qualify.html) | 2026-12-06 |
| `arg_max(arg, val)` / `arg_min` (aliases `max_by` / `min_by`) | self-join or ranked subquery for "the value on the latest row" | fn:arg_max, fn:arg_min | [aggregates](https://duckdb.org/docs/2.0/sql/functions/aggregates.html) | 2026-12-06 |
| `GROUP BY ALL` | repeating every non-aggregate column in `GROUP BY` | probe:group_by_all | [group by](https://duckdb.org/docs/2.0/sql/query_syntax/groupby.html#group-by-all) | 2026-12-06 |
| `ORDER BY ALL` | listing every column to sort by all of them, left to right | probe:order_by_all | [order by](https://duckdb.org/docs/2.0/sql/query_syntax/orderby.html#order-by-all) | 2026-12-06 |
| `SELECT * EXCLUDE (…)` / `* REPLACE (…)` | listing every column to drop or rewrite one (no `RENAME` in the docs) | probe:star_exclude | [select](https://duckdb.org/docs/2.0/sql/query_syntax/select.html) | 2026-12-06 |
| `COLUMNS('regex')`, `min(COLUMNS(*))` | writing the same expression for many columns | probe:columns | [select](https://duckdb.org/docs/2.0/sql/query_syntax/select.html) | 2026-12-06 |
| `FROM tbl SELECT …` / `FROM tbl` | nothing to cut; shorter for quick looks | probe:from_first | [from-first](https://duckdb.org/docs/2.0/sql/query_syntax/from.html#from-first-syntax) | 2026-12-06 |
| `ASOF JOIN … ON a.k = b.k AND a.t >= b.t` | range join + ranking to find the closest row in time | probe:asof_join | [as-of joins](https://duckdb.org/docs/2.0/sql/query_syntax/from.html#as-of-joins) | 2026-12-06 |
| `UNION [ALL] BY NAME` | lining up columns by position; missing columns become NULL | probe:union_by_name | [set operations](https://duckdb.org/docs/2.0/sql/query_syntax/setops.html#union-all-by-name) | 2026-12-06 |
| `list_filter` / `list_transform` / `list_reduce` with `lambda x : …` | `unnest` and re-aggregate for simple list work | fn:list_filter, fn:list_transform, fn:list_reduce, probe:lambda | [lambdas](https://duckdb.org/docs/2.0/sql/functions/lambda.html) | 2026-12-06 |
| `coalesce(x, 0)` / `ifnull(x, 0)`, `if(c, a, b)` | `CASE` for null-to-zero or a one-condition if/else (`coalesce` and `ifnull` are built into the grammar, so they aren't in `duckdb_functions()`) | probe:coalesce_if | [utility](https://duckdb.org/docs/2.0/sql/functions/utility.html) | 2026-12-06 |
| `setseed(0.42)` then `random()` | unseeded random draws that change every run | fn:setseed, fn:random | [numeric](https://duckdb.org/docs/2.0/sql/functions/numeric.html#setseedx) | 2026-12-06 |
| `sum(x) FILTER (WHERE …)`, `count(*) FILTER (WHERE …)` | `sum(CASE WHEN … THEN x ELSE 0 END)` or `sum(if(…, 1, 0))` | probe:agg_filter | [filter](https://duckdb.org/docs/2.0/sql/query_syntax/filter.html) | 2026-12-08 |
| `median(x)`, `quantile_cont(x, 0.9)`, `quantile_disc(x, 0.9)` | `row_number` + `count` to find the middle or the 90th-percentile row | fn:median, fn:quantile_cont, fn:quantile_disc | [aggregates](https://duckdb.org/docs/2.0/sql/functions/aggregates.html) | 2026-12-08 |
| `bool_or(…)` / `bool_and(…)` | `max(CASE WHEN … THEN 1 ELSE 0 END) = 1` | fn:bool_or, fn:bool_and | [aggregates](https://duckdb.org/docs/2.0/sql/functions/aggregates.html) | 2026-12-08 |
| `string_agg(x, ', ' ORDER BY x)` | sorting in a subquery before aggregating | fn:string_agg | [aggregates](https://duckdb.org/docs/2.0/sql/functions/aggregates.html) | 2026-12-08 |
| `regexp_matches(x, '^[a-d]', 'i')` | chains of `OR x LIKE …`, or `LEFT()` / `lower()` comparisons for a character pattern | fn:regexp_matches | [regular expressions](https://duckdb.org/docs/2.0/sql/functions/regular_expressions.html) | 2026-12-08 |

## Different from Snowflake (don't carry these over)
- **No `ZEROIFNULL`, `DIV0`, `IFF`, `EQUAL_NULL` or `CONDITIONAL_CHANGE_EVENT`.** Use `coalesce` / `ifnull`, `if()`,
  and `TRY(x // y)` for a NULL instead of a divide-by-zero error.
- **Lambdas are `lambda x : x + 1`.** The `x -> x + 1` form is deprecated, off by default in 2.0, and removed in 2.1.
- **`->>` pulls a string out of JSON** (`j->>'$.family'`). It isn't Snowflake's pipe operator.
- **`QUALIFY` can't be combined with `GROUP BY ALL`** ("not supported yet" on v2.0.0, 2026-12-08). Group by the
  listed columns when the query filters with `QUALIFY`.
- **`1 / 2` is 0.5.** Integer division is `//`.
- **Sampling** (`USING SAMPLE 10%`, `TABLESAMPLE 10 ROWS`): the docs don't show sampling *with replacement*.
