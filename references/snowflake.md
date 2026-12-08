---
last_pulled: 2026-12-08
release_seen: 10.43
release_notes: https://docs.snowflake.com/en/release-notes/new-features
sql_improvements: https://docs.snowflake.com/en/release-notes/sql-improvements
---
# Snowflake features to prefer (tier 2)

Pulled from docs.snowflake.com on the date above, covering server releases through the one in `release_seen`.
Each row was checked on its own doc page on the date in the last column.

| construct | replaces | needs | doc | checked |
| --- | --- | --- | --- | --- |
| `QUALIFY` | subquery with `ROW_NUMBER()` + `WHERE rn = 1` | probe:qualify | [qualify](https://docs.snowflake.com/en/sql-reference/constructs/qualify) | 2026-12-06 |
| `MAX_BY` / `MIN_BY` | self-join or ranked subquery for "the value on the latest row" | fn:max_by, fn:min_by | [max_by](https://docs.snowflake.com/en/sql-reference/functions/max_by) · [min_by](https://docs.snowflake.com/en/sql-reference/functions/min_by) | 2026-12-06 |
| `GROUP BY ALL` | repeating every non-aggregate column in `GROUP BY` | probe:group_by_all | [group by](https://docs.snowflake.com/en/sql-reference/constructs/group-by) | 2026-12-06 |
| `SELECT * EXCLUDE` / `RENAME` / `REPLACE` / `ILIKE` | listing every column to drop, rename or rewrite one | probe:star_exclude | [select](https://docs.snowflake.com/en/sql-reference/sql/select) | 2026-12-06 |
| `ASOF JOIN … MATCH_CONDITION (…)` | range join + ranking to find the closest row in time | probe:asof_join | [asof join](https://docs.snowflake.com/en/sql-reference/constructs/asof-join) | 2026-12-06 |
| `FILTER` / `TRANSFORM` / `REDUCE` | `FLATTEN` and re-aggregate for simple array work | fn:filter, fn:transform, fn:reduce | [filter](https://docs.snowflake.com/en/sql-reference/functions/filter) · [transform](https://docs.snowflake.com/en/sql-reference/functions/transform) · [reduce](https://docs.snowflake.com/en/sql-reference/functions/reduce) | 2026-12-06 |
| `LIKE ANY` / `ILIKE ANY` | chains of `OR col LIKE …` | docs | [like_any](https://docs.snowflake.com/en/sql-reference/functions/like_any) · [ilike_any](https://docs.snowflake.com/en/sql-reference/functions/ilike_any) | 2026-12-06 (ILIKE ANY: link only, page not opened) |
| `ZEROIFNULL`, `DIV0`, `EQUAL_NULL`, `IFF` | `CASE` for null-to-zero, divide-by-zero, null-safe equals, one-condition if/else | fn:zeroifnull, fn:div0, fn:equal_null, fn:iff | [zeroifnull](https://docs.snowflake.com/en/sql-reference/functions/zeroifnull) · [div0](https://docs.snowflake.com/en/sql-reference/functions/div0) · [equal_null](https://docs.snowflake.com/en/sql-reference/functions/equal_null) · [iff](https://docs.snowflake.com/en/sql-reference/functions/iff) | 2026-12-06 |
| `CONDITIONAL_CHANGE_EVENT` / `CONDITIONAL_TRUE_EVENT` | `LAG` + running sum to number sessions or streaks | fn:conditional_change_event, fn:conditional_true_event | [change_event](https://docs.snowflake.com/en/sql-reference/functions/conditional_change_event) · [true_event](https://docs.snowflake.com/en/sql-reference/functions/conditional_true_event) | 2026-12-06 |
| `UNION [ALL] BY NAME` | lining up columns by position across unions | probe:union_by_name | [query operators](https://docs.snowflake.com/en/sql-reference/operators-query) | 2026-12-06 |
| `->>` (flow operator) | temp tables or nested queries to chain statements | probe:flow | [flow operators](https://docs.snowflake.com/en/sql-reference/operators-flow) | 2026-12-06 |
| `CREATE SEMANTIC VIEW` | re-deriving the same metric definitions in every query | docs | [create semantic view](https://docs.snowflake.com/en/sql-reference/sql/create-semantic-view) | 2026-12-06 |
| `GROUP BY ROLLUP (…)` / `CUBE` / `GROUPING SETS`, with `GROUPING()` to tell a subtotal row from a NULL | `UNION ALL` of the same query at several levels | probe:grouping_sets | [rollup](https://docs.snowflake.com/en/sql-reference/constructs/group-by-rollup) · [cube](https://docs.snowflake.com/en/sql-reference/constructs/group-by-cube) · [grouping sets](https://docs.snowflake.com/en/sql-reference/constructs/group-by-grouping-sets) | 2026-12-08 |
| `COUNT_IF(cond)` | `SUM(CASE WHEN … THEN 1 ELSE 0 END)` | fn:count_if | [count_if](https://docs.snowflake.com/en/sql-reference/functions/count_if) | 2026-12-08 |
| `BOOLOR_AGG(…)` / `BOOLAND_AGG(…)` | `MAX(CASE WHEN … THEN 1 ELSE 0 END) = 1` | fn:boolor_agg, fn:booland_agg | [boolor_agg](https://docs.snowflake.com/en/sql-reference/functions/boolor_agg) · [booland_agg](https://docs.snowflake.com/en/sql-reference/functions/booland_agg) | 2026-12-08 |
| `RATIO_TO_REPORT(x) OVER (PARTITION BY …)` | `x / SUM(x) OVER (PARTITION BY …)` for a share of the total | fn:ratio_to_report | [ratio_to_report](https://docs.snowflake.com/en/sql-reference/functions/ratio_to_report) | 2026-12-08 |
| `LISTAGG(x, ', ') WITHIN GROUP (ORDER BY x)`, `ARRAY_AGG(x) WITHIN GROUP (ORDER BY …)` | sorting in a subquery before aggregating | fn:listagg, fn:array_agg | [listagg](https://docs.snowflake.com/en/sql-reference/functions/listagg) · [array_agg](https://docs.snowflake.com/en/sql-reference/functions/array_agg) | 2026-12-08 |
| `PIVOT (SUM(v) FOR k IN (…) )`, including `IN (ANY ORDER BY k)`; `UNPIVOT (v FOR k IN (…))` | one `SUM(CASE WHEN k = … END)` per value; `UNION ALL` of one column at a time | probe:pivot, probe:unpivot | [pivot](https://docs.snowflake.com/en/sql-reference/constructs/pivot) · [unpivot](https://docs.snowflake.com/en/sql-reference/constructs/unpivot) | 2026-12-08 |
| `MATCH_RECOGNIZE (… PATTERN (…) DEFINE …)` | stacks of `LAG` / `LEAD` flags to find a sequence of events | probe:match_recognize | [match_recognize](https://docs.snowflake.com/en/sql-reference/constructs/match_recognize) | 2026-12-08 |
| `MEDIAN(x)`, `PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY x)`, `PERCENTILE_DISC(…)` | `ROW_NUMBER` + `COUNT` to find the middle or the 90th-percentile row | fn:median, fn:percentile_cont, fn:percentile_disc | [median](https://docs.snowflake.com/en/sql-reference/functions/median) · [percentile_cont](https://docs.snowflake.com/en/sql-reference/functions/percentile_cont) · [percentile_disc](https://docs.snowflake.com/en/sql-reference/functions/percentile_disc) | 2026-12-08 |
| `MODE(x)` | `GROUP BY` + `COUNT` + ranking to find the most common value | fn:mode | [mode](https://docs.snowflake.com/en/sql-reference/functions/mode) | 2026-12-08 |
| `APPROX_COUNT_DISTINCT`, `APPROX_PERCENTILE(x, 0.9)`, `APPROX_TOP_K(x, k)` | exact `COUNT(DISTINCT)`, percentiles or top-k on huge tables, when an estimate will do | fn:approx_count_distinct, fn:approx_percentile, fn:approx_top_k | [approx_count_distinct](https://docs.snowflake.com/en/sql-reference/functions/approx_count_distinct) · [approx_percentile](https://docs.snowflake.com/en/sql-reference/functions/approx_percentile) · [approx_top_k](https://docs.snowflake.com/en/sql-reference/functions/approx_top_k) | 2026-12-08 |
| `STDDEV_SAMP` / `STDDEV_POP`, `VAR_SAMP` / `VAR_POP`, `CORR(y, x)`, `REGR_SLOPE(y, x)` / `REGR_INTERCEPT` / `REGR_R2`, `SKEW`, `KURTOSIS` | hand-written sums of squares | fn:stddev_samp, fn:stddev_pop, fn:var_samp, fn:var_pop, fn:corr, fn:regr_slope, fn:regr_intercept, fn:regr_r2, fn:skew, fn:kurtosis | [stddev](https://docs.snowflake.com/en/sql-reference/functions/stddev) · [stddev_pop](https://docs.snowflake.com/en/sql-reference/functions/stddev_pop) · [variance](https://docs.snowflake.com/en/sql-reference/functions/variance) · [var_pop](https://docs.snowflake.com/en/sql-reference/functions/var_pop) · [corr](https://docs.snowflake.com/en/sql-reference/functions/corr) · [regr_slope](https://docs.snowflake.com/en/sql-reference/functions/regr_slope) · [regr_intercept](https://docs.snowflake.com/en/sql-reference/functions/regr_intercept) · [regr_r2](https://docs.snowflake.com/en/sql-reference/functions/regr_r2) · [skew](https://docs.snowflake.com/en/sql-reference/functions/skew) · [kurtosis](https://docs.snowflake.com/en/sql-reference/functions/kurtosis) | 2026-12-08 |
| `WIDTH_BUCKET(x, min, max, n)` | a `CASE` ladder of histogram bins | fn:width_bucket | [width_bucket](https://docs.snowflake.com/en/sql-reference/functions/width_bucket) | 2026-12-08 |
| `TIME_SLICE(ts, 15, 'MINUTE')` | `DATE_TRUNC` plus arithmetic for n-minute or n-day buckets | fn:time_slice | [time_slice](https://docs.snowflake.com/en/sql-reference/functions/time_slice) | 2026-12-08 |
| `TABLE(GENERATOR(ROWCOUNT => n))` with `ROW_NUMBER() OVER (ORDER BY SEQ4())`; `ARRAY_GENERATE_RANGE(start, stop)` | a calendar table or recursive CTE for a date or number spine | fn:generator, fn:seq4, fn:array_generate_range | [generator](https://docs.snowflake.com/en/sql-reference/functions/generator) · [seq1](https://docs.snowflake.com/en/sql-reference/functions/seq1) · [array_generate_range](https://docs.snowflake.com/en/sql-reference/functions/array_generate_range) | 2026-12-08 |
| `TRY_CAST(s AS …)`, `TRY_TO_NUMBER`, `TRY_TO_DATE`, `TRY_TO_TIMESTAMP` | `CASE` with a regex check before casting | docs, fn:try_to_number, fn:try_to_date | [try_cast](https://docs.snowflake.com/en/sql-reference/functions/try_cast) | 2026-12-08 |
| `NVL2(x, a, b)` | `CASE WHEN x IS NOT NULL THEN a ELSE b END` | fn:nvl2 | [nvl2](https://docs.snowflake.com/en/sql-reference/functions/nvl2) | 2026-12-08 |
| `SAMPLE SYSTEM (10) SEED (42)` | unseeded random draws that change every run | docs | [sample](https://docs.snowflake.com/en/sql-reference/constructs/sample) | 2026-12-08 |
| `src:customer.name::VARCHAR` (path notation on a `VARIANT`) | `JSON_EXTRACT_PATH_TEXT(…)` or `GET_PATH` on every field | docs | [querying semi-structured data](https://docs.snowflake.com/en/user-guide/querying-semistructured) | 2026-12-08 |
| `LATERAL FLATTEN(INPUT => t.items)` (`OUTER => TRUE` keeps empty arrays) | joining to a numbers table to explode an array | fn:flatten | [flatten](https://docs.snowflake.com/en/sql-reference/functions/flatten) | 2026-12-08 |
| `TRY_PARSE_JSON(s)` | `PARSE_JSON`, which fails the whole query on one bad row | fn:try_parse_json | [try_parse_json](https://docs.snowflake.com/en/sql-reference/functions/try_parse_json) | 2026-12-08 |
| `OBJECT_CONSTRUCT(…)`, `OBJECT_AGG(k, v)`, `ARRAY_AGG(…)` | building JSON by concatenating strings | fn:object_construct, fn:object_agg, fn:array_agg | [object_construct](https://docs.snowflake.com/en/sql-reference/functions/object_construct) · [object_agg](https://docs.snowflake.com/en/sql-reference/functions/object_agg) | 2026-12-08 |
| `ARRAY_CONTAINS(v::VARIANT, arr)`, `ARRAYS_OVERLAP(a, b)` | `FLATTEN` + `EXISTS` to test membership | fn:array_contains, fn:arrays_overlap | [array_contains](https://docs.snowflake.com/en/sql-reference/functions/array_contains) · [arrays_overlap](https://docs.snowflake.com/en/sql-reference/functions/arrays_overlap) | 2026-12-08 |
| `CREATE OR REPLACE TABLE … COPY GRANTS AS SELECT …` | `DROP` + `CREATE` + re-running every `GRANT` | docs | [create table](https://docs.snowflake.com/en/sql-reference/sql/create-table) | 2026-12-08 |
| `CREATE TABLE dev_t CLONE t [AT (OFFSET => -3600)]` | `CREATE TABLE … AS SELECT *` to copy a table for a backup or a dev copy (a clone stores nothing until it changes) | docs | [clone](https://docs.snowflake.com/en/sql-reference/sql/create-clone) | 2026-12-08 |
| `SELECT … FROM t AT (OFFSET => -3600)` / `BEFORE (STATEMENT => '…')`; `UNDROP TABLE t` | backup tables kept just in case | docs | [at / before](https://docs.snowflake.com/en/sql-reference/constructs/at-before) · [undrop](https://docs.snowflake.com/en/sql-reference/sql/undrop-table) | 2026-12-08 |
| `ALTER TABLE t SWAP WITH t_new` | three `RENAME`s to publish a rebuilt table | docs | [alter table](https://docs.snowflake.com/en/sql-reference/sql/alter-table) | 2026-12-08 |
| `MERGE … WHEN MATCHED THEN UPDATE ALL BY NAME WHEN NOT MATCHED THEN INSERT ALL BY NAME` | listing every column in `SET` and `VALUES` | docs | [merge](https://docs.snowflake.com/en/sql-reference/sql/merge) | 2026-12-08 |
| `INSERT OVERWRITE INTO t SELECT …` | `TRUNCATE` + `INSERT`, or `DROP` + `CREATE … AS`, to rebuild a table | docs | [insert](https://docs.snowflake.com/en/sql-reference/sql/insert) | 2026-12-08 |
| `CREATE DYNAMIC TABLE … TARGET_LAG = '1 hour' WAREHOUSE = wh AS SELECT …` | a stream + task pipeline that rebuilds a table on a schedule | docs | [create dynamic table](https://docs.snowflake.com/en/sql-reference/sql/create-dynamic-table) | 2026-12-08 |
| `IDENTIFIER($table_name)` | building SQL strings to swap in a table name | docs | [identifier](https://docs.snowflake.com/en/sql-reference/identifier-literal) | 2026-12-08 |

## Traps (from the docs; don't carry DuckDB or Postgres habits over)
- **JSON field names are case-sensitive** (`src:Name` isn't `src:name`); column names aren't. A path returns a
  `VARIANT`, so strings print in double quotes until you cast: `src:name::VARCHAR`.
- **JSON null isn't SQL NULL.** `PARSE_JSON('null')` is a JSON null; `IS NULL` misses it. Use `IS_NULL_VALUE` to test
  it or `STRIP_NULL_VALUE` to turn it into SQL NULL. `OBJECT_CONSTRUCT` drops keys whose value is SQL NULL; use
  `OBJECT_CONSTRUCT_KEEP_NULL` to keep them.
- **`ARRAY_CONTAINS` takes the value first**, and a string or date value needs a `::VARIANT` cast.
- **`LISTAGG` and `ARRAY_AGG` have no order without `WITHIN GROUP (ORDER BY …)`**; an `ORDER BY` outside the call
  sorts rows, not the list.
- **`STDDEV` and `VARIANCE` are the sample versions**, and return NULL for a single row. Say which one the metric
  means, and use `STDDEV_POP` / `VAR_POP` for the population.
- **`MEDIAN` and `PERCENTILE_CONT` interpolate**, so the answer can be a value that isn't in the data;
  `PERCENTILE_DISC` always returns a real one. The `APPROX_*` functions are estimates: say so when you use one.
- **`ROLLUP` subtotal rows show NULL** in the rolled-up columns; use `GROUPING(col)` to tell them from real NULLs.
- **`PIVOT` takes one aggregate** (`SUM`, `COUNT`, `AVG`, `MIN` or `MAX`). `UNPIVOT` drops NULLs unless you write
  `INCLUDE NULLS`, and it must sit right after a table or subquery, not after a join.
- **`REGEXP_LIKE` (and `RLIKE`) match the whole string:** the pattern is anchored at both ends, so "starts with
  abc" is `REGEXP_LIKE(x, 'abc.*')`, not `'^abc'`. Add `'i'` as the third argument to ignore case.
- **`TIME_SLICE` needs a `DATE` or `TIMESTAMP_NTZ`**; cast an `LTZ` first.
- **`SEQ4()` can skip numbers**; number a spine with `ROW_NUMBER() OVER (ORDER BY SEQ4())`.
- **`SAMPLE … SEED` only works with `SYSTEM` / `BLOCK`**, and not on views or subqueries.
- **`OR REPLACE` drops grants unless you add `COPY GRANTS`**, and can't be combined with `IF NOT EXISTS`.
- **Time Travel keeps 1 day by default** (up to 90 on Enterprise), so `AT`, `UNDROP` and `CLONE … AT` only reach
  back that far.
- **`MERGE` errors when several source rows match one target row** (the default), and has no
  `WHEN NOT MATCHED BY SOURCE`: delete those rows in a separate statement.
- **Dynamic tables refresh on a warehouse**, which costs credits; `TARGET_LAG` is at least 60 seconds.
