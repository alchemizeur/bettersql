---
last_pulled: 2026-12-06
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
