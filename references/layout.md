# The house layout

`--fix` does the parts that only move whitespace, line breaks and commas or change keyword case. It checks that
the query's tokens are unchanged before it keeps a step. Everything marked **(you)** changes tokens, so the script
only flags it and you make the edit, reading the query first. Each one is a default, not a law: if it would make a
query harder to read or change what it means, leave it and say why.

```sql
-- one row per region: paid revenue

WITH
revenue_per_customer AS ( -- one row per customer: lifetime paid revenue
SELECT
    c.customer_id
    , c.region
    , SUM(p.amount) revenue
FROM
    customers c
LEFT JOIN
    payments p
    ON p.customer_id = c.customer_id
    AND p.status = 'paid'
WHERE
    1=1
    AND c.region IS NOT NULL
GROUP BY ALL
)
SELECT
    region
    , SUM(revenue) revenue
FROM
    revenue_per_customer
GROUP BY ALL
ORDER BY
    revenue DESC
    , region
```

## Shape (script)
- `WITH` alone on its line; each CTE starts at the margin; later CTEs as `)` then `, next AS (`.
- CTE bodies flush at the margin, like the final `SELECT`.
- Each clause keyword (`SELECT`, `FROM`, each join, `WHERE`, `GROUP BY`, `HAVING`, `QUALIFY`, `ORDER BY`) on its own
  line, its contents 4 spaces in underneath. `GROUP BY ALL` and `LIMIT n` stay on one line.
- One column or item per line, with leading commas.
- `ON` on its own line under the joined table, and each `AND` in `ON` or `WHERE` on its own line.
- UPPERCASE keywords and functions; strings, `"quoted"` names, tables and columns as written.
- A closing `)` lines up with the line that opened it, and a CTE's `)` gets its own line.
- Statements around a query: `CREATE TABLE t AS` / `INSERT INTO t (…)` on their own line with the `SELECT` under
  them; `UNION ALL`, `EXCEPT` and `INTERSECT` alone between two `SELECT`s; `UPDATE t`, then `SET` with one
  assignment per line; `MERGE INTO t`, `USING s`, `ON …` and each `WHEN [NOT] MATCHED THEN …` on its own line.

## Situational (you, by judgment)
Anything the script leaves on one line that reads badly is yours to break: a long `MERGE` action, a long
`VALUES` list, a long `CASE`, a long function call, other DDL (`CREATE VIEW`, `ALTER`, column definitions). Follow
the same habits: one item per line, leading commas, contents 4 spaces in.

## Edits (you)
- **Grain first:** `-- one row per <grain>: <what it answers>`, then a blank line.
- **Summaries inline:** `name AS ( -- one row per <grain>: <why>`. Move a summary written above the CTE there.
- **`WHERE` opens with `1=1`**, then one `AND` per condition, so any one can be commented out. A `WHERE` built on
  `OR` gets wrapped whole: `AND (a OR b)`, keeping the parentheses the precedence needs.
- **No `AS` before aliases:** `customers c`, `SUM(p.amount) revenue`. Keep it for `name AS (`, `CAST(x AS INT)`,
  and an alias that's a keyword (`year`, `month`, `day`, `hour`, `order`, `desc`, `limit`, `from`, `filter`,
  `over`, `window`), which fails bare on Postgres and DuckDB.
- **`JOIN` → `INNER JOIN`**, so every join says what it is.
- **`CASE WHEN x IS NULL THEN y ELSE x END` → `COALESCE(x, y)`.**
- **Drop `ORDER BY` inside a CTE** unless a `LIMIT`, `DISTINCT ON` or window depends on it.

After your edits, run the check again. When an edit could change the rows (anything beyond the list above), run
the query before and after on the engine if you can, and compare.
