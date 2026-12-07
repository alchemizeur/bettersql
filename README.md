# bettersql

A Claude skill for a first pass on any SQL, whether an AI wrote it or you did. It cuts the bloat, lays the query
out in one consistent house style, and catches the bugs that quietly return the wrong rows, all using only what
your own database version supports.

Every CTE also gets a short summary of what one row holds and why the step is there, so whoever reads the query
next, a person or an AI, can follow it without working through every line.

## Dialects
| dialect | status |
| --- | --- |
| DuckDB | ✅ available |
| Postgres | ✅ available |
| Databricks SQL | 🔜 coming soon |
| Snowflake | 🚧 coming soon: drafted, being tested on a real account |

Bloat shows up the same way no matter who wrote the query: CTEs that only rename things, `SELECT *` carried
through every step, `DISTINCT` covering up a bad join, a ranked subquery where the engine already has
`QUALIFY`, a CTE called `cte_1` that says nothing about what it holds. bettersql pins down what one row is first,
writes the smallest query that answers the question, and runs a rule-based check before handing it back.

## What's in it
- `SKILL.md`: the workflow and rules Claude follows
- `references/duckdb.md`, `references/postgres.md`, `references/snowflake.md`: constructs to prefer, the pattern each replaces, the version it arrived in, and what proves your engine has it (`needs`), each checked against the official docs with a date
- `references/probes.md`: tiny queries that check clauses like `QUALIFY` or `DISTINCT ON`, which function lists don't include
- `scripts/dictionary.py`: checks *your* engine (version, functions, probes) and writes what you can use to `account/<engine>.json`
- `scripts/check.py`: the check, deterministic and Python standard library only
- `examples/duckdb/`, `examples/postgres/`, `examples/snowflake/`: a bloated query and its lean rewrite
- `tests/test_check.py`: tests for the check (`python3 tests/test_check.py`); run them after changing a rule
- `evals/`: three scenarios to run the skill against (review, autofix on Postgres, timestamps), each with the behavior to expect

## Install
Copy the `bettersql` folder into `~/.claude/skills/`. Claude picks it up when you ask it to format, check or fix SQL.

Needs Python 3 (standard library only). To check your own engine version, `pull` also needs the `duckdb` CLI or
`psql` on your PATH.

## Stays current with your version
Engines change fast, and not everyone is on the newest version. So the skill checks yours once and saves it:
```
python3 scripts/dictionary.py pull --dialect postgres
```
```
Saved postgres 15.2: 2646 built-in functions, 11/19 probes passed.
Use: 14 of 20 constructs in references/postgres.md.
  not on 15.2: `any_value(x)` (since 16)
  not on 15.2: `random(min, max)` (since 17)
  ...
```
That writes `account/postgres.json`: your version, your functions, which clauses passed, and the constructs you
can use. Claude and the check both read it, so neither suggests something your version doesn't have. Before
each use, `status` asks whether to check again if your version changed, the snapshot is over 30 days old, or the
reference file was updated since. It also says when you're on a version newer than the reference was checked
against. DuckDB and Postgres check themselves (`pull`); for Snowflake you save a `SHOW FUNCTIONS` export
(`save`). Snapshots live in `account/`, which is git-ignored.

## The check
The check is Claude's first sweep, not the final word. It matches patterns fast; Claude then reads the query,
formats it with judgment, and overrules a finding when the SQL is right. It runs in two modes. **Flag** (the default) reports what it finds and changes nothing:
```
python3 scripts/check.py examples/postgres/before.sql --dialect postgres
```
```
checking against postgres 15.2 (from account/postgres.json, pulled 2026-12-07)
examples/postgres/before.sql:1  keyword-case  29 keyword(s) or function name(s) aren't UPPERCASE  [--fix]
examples/postgres/before.sql:1  missing-cte-summary  add one or two lines above 'orders_raw': what one row is, and what it adds or filters
examples/postgres/before.sql:1  missing-grain  start the query with its grain: '-- one row per <grain>: <what it answers>' (above the first CTE's summary, with a blank line between)
examples/postgres/before.sql:2  clause-own-line  start FROM on its own line  [--fix]
examples/postgres/before.sql:2  select-star  name the columns
examples/postgres/before.sql:4  missing-cte-summary  add one or two lines above 'ranked': what one row is, and what it adds or filters
examples/postgres/before.sql:6  trailing-comma  6 line(s) end with a comma; lead with it instead (', column')  [--fix]
examples/postgres/before.sql:10  use-distinct-on  keep the rn = 1 row with DISTINCT ON (partition columns) ... ORDER BY instead
examples/postgres/before.sql:16  null-case  use COALESCE(x, 0)  [--fix]
examples/postgres/before.sql:18  where-one-equals-one  open WHERE with 1=1 and give each condition its own AND line, so any one can be commented out  [--fix]
examples/postgres/before.sql:19  union-dedupe  UNION sorts to remove duplicates; use UNION ALL unless that's the point
examples/postgres/before.sql:20  clause-own-line  start FROM on its own line  [--fix]
examples/postgres/before.sql:20  one-column-per-line  put SELECT on its own line and each column on its own line  [--fix]
13 finding(s)
```
**Autofix** (`--fix`) applies the fixes marked `[--fix]`, keeps the original as `before.sql.orig`, then lists
what's left:
```
python3 scripts/check.py query.sql --dialect postgres --fix
```
The script only autofixes what a pattern can do safely: the house layout (below), leading commas, `JOIN` → `INNER JOIN`, `WHERE 1=1` with one `AND` per line,
`CASE WHEN x IS NULL …` → `coalesce`, and a do-nothing `ORDER BY` inside a CTE. In the skill's autofix mode,
Claude fixes the rest by reading the query: it swaps in `GROUP BY ALL` once the grouped columns match the
`SELECT`, drops `DISTINCT` over `GROUP BY`, flips right joins, turns nested subqueries into named CTEs and renames
vague ones. It also says plainly which fixes change the results (`= NULL` → `IS NULL`, `UNION` → `UNION ALL`,
moving a filter into a left join's `ON`).

The checks know your engine: the same ranked subquery gets "use QUALIFY" on DuckDB and "use DISTINCT ON" on
Postgres, which has no `QUALIFY`, and `GROUP BY ALL` or `QUALIFY` carried into a Postgres query comes back as
`not-on-engine`. Each `after.sql` passes with 0 findings and returns the same rows as its `before.sql`. The
check reads patterns, not a full parse, so treat its findings as prompts to look, not verdicts.

## The house layout
`--fix` formats every query the same way. It only changes case and whitespace, plus a `1=1` that's always true,
so the results can't change.
On DuckDB (Postgres would list the grouped columns instead of `GROUP BY ALL`):
```sql
-- one row per region: paid revenue

-- one row per customer: lifetime paid revenue
WITH revenue_per_customer AS (
    SELECT
        c.customer_id
        , c.region
        , SUM(p.amount) AS revenue
    FROM customers c
    LEFT JOIN payments p ON p.customer_id = c.customer_id
        AND p.status = 'paid'
    GROUP BY ALL
)
SELECT
    region
    , SUM(revenue) AS revenue
FROM revenue_per_customer
GROUP BY ALL
```
The query opens with its grain, and every CTE summary has the same shape, `-- one row per <grain>: <why>`, so
reading down the left edge gives an outline of the whole query, for a person or an AI. Then: UPPERCASE keywords
and functions, every clause on its own line, one column per line with leading commas, and
4-space indents (clauses at the block's margin, columns one step in). Every `WHERE` opens with `1=1`, and each
condition sits on its own `AND` line, so any one can be commented out with `--` without touching the rest:
```sql
WHERE 1=1
    AND o.status = 'paid'
    -- AND o.region = 'EU'
    AND o.created_at >= '2026-01-01'
```
A `WHERE` built on `OR` gets wrapped whole: `AND (a OR b)`. Subqueries inside a condition (`NOT EXISTS (…)`) are
left as written, and a closing `)` lines up with the line that opened it. Strings, `"quoted"` names, table names
and columns stay as written. Running `--fix` twice changes nothing the second time.

## Four bugs it catches
These don't just make SQL longer. They return the wrong rows, and nothing errors.

**A left join filtered in `WHERE`.** `LEFT JOIN payments p … WHERE p.status = 'paid'` silently turns it into
an inner join: customers with no payment get a NULL status, `WHERE` drops them, and the "left" did nothing.
Move the filter into the `ON`, or make it an inner join on purpose. This is the most common real bug in
AI-generated SQL. (`WHERE p.id IS NULL`, the anti-join pattern, is fine and isn't flagged.)
```sql
-- wrong: customers without a paid payment disappear
from customers c
left join payments p on p.customer_id = c.customer_id
where p.status = 'paid'

-- right: every customer stays; only paid payments join
from customers c
left join payments p on p.customer_id = c.customer_id and p.status = 'paid'
```

**`NOT IN (subquery)`.** If the subquery returns a single NULL, you get zero rows, because `x NOT IN (…, NULL)`
is never true. Use an anti-join: it ignores NULLs, keeps the query flat, and Postgres and DuckDB both plan it as
an anti join, so it's as fast as `NOT EXISTS`.
```sql
-- wrong: one NULL in blocked.customer_id returns nothing
where c.customer_id not in (select customer_id from blocked)

-- right: keep the customers with no match in blocked
from customers c
left join blocked b on b.customer_id = c.customer_id
where b.customer_id is null

-- right, on DuckDB
from customers c
anti join blocked b on b.customer_id = c.customer_id
```

**`= NULL` / `<> NULL`.** These are never true, because NULL compared to anything is NULL, not true or false.
Use `IS NULL` / `IS NOT NULL`.
```sql
-- wrong: returns no rows, even when coupons are missing
where coupon = null

-- right
where coupon is null
```

**`BETWEEN` on timestamps.** `BETWEEN '2026-01-01' AND '2026-01-31'` stops at midnight on the 31st, so it drops
almost all of the last day. Use `>= start AND < next_day`.
```sql
-- wrong: keeps only 00:00:00 on Jan 31
where ordered_at between '2026-01-01' and '2026-01-31'

-- right: all of January
where ordered_at >= '2026-01-01' and ordered_at < '2026-02-01'
```

## Timestamp traps
Time bugs are the worst kind: the query runs, the numbers look plausible, and they're wrong. All of these were
checked on Postgres 15.2 with an hourly table for January 2026 (744 rows).

| wrong | what happens | right |
| --- | --- | --- |
| `ts between '2026-01-01' and '2026-01-31'` | stops at midnight on the 31st: 721 rows, not 744 | `ts >= '2026-01-01' and ts < '2026-02-01'` |
| `ts <= '2026-01-31'` or `<= '… 23:59:59'` | the same: drops the 31st, or its last fraction of a second | `ts < '2026-02-01'` |
| `ts = '2026-01-15'` or `ts = current_date` | matches only midnight: 1 row, not 24 | `ts >= '2026-01-15' and ts < '2026-01-16'` |
| `extract(year …)` with `extract(week …)` | 2025-12-29 lands in "2025 week 1", next to January 2025 | `extract(isoyear …)` with `extract(week …)` |
| `ts::date`, `date_trunc('day', ts)` | days split at the session's time zone, so UTC and New York count different rows as "Jan 15" | `(ts at time zone 'America/New_York')::date` |
| `now()`, `current_date` in a report | the answer changes with the day it runs | a pinned date (fine in a live dashboard) |

A column counts as a timestamp when its name ends in `_at`, `_ts`, `_time`, `timestamp` or `datetime`, so
`order_date <= '2026-01-31'` (a real date) isn't flagged.

## All the checks
| check | flags | `--fix` (script) |
| --- | --- | --- |
| `left-join-where` | a left-joined table filtered in `WHERE` (turns it into an inner join) | |
| `not-in-subquery` | `NOT IN (subquery)`; use a `LEFT JOIN … IS NULL` anti-join (`ANTI JOIN` on DuckDB) | |
| `null-compare` | `= NULL` / `<> NULL`, or a `NULL` inside `NOT IN (…)`, which are never true | |
| `between-timestamp` | `BETWEEN` on a timestamp column (drops the rest of the last day) | |
| `timestamp-le-date` | `ts <= '2026-01-31'` or `<= '… 23:59:59'` | |
| `timestamp-eq-date` | `ts = '2026-01-15'` or `ts = current_date` (matches only midnight) | |
| `week-year-mismatch` | `week` paired with `year` instead of `isoyear` | |
| `day-bucket-no-tz` | a timestamp cut to days with no time zone named | |
| `relative-date` | `now()`, `current_date` and friends, which change the answer daily | |
| `not-on-engine` | `QUALIFY`, `GROUP BY ALL` or `* EXCLUDE` on an engine that doesn't have them | |
| `bare-join` | `JOIN` without saying `INNER` or `LEFT` | ✅ |
| `right-join` | `RIGHT JOIN`; flip it to a left join | |
| `comma-join` | `FROM a, b`, a hidden cross join | |
| `nested-join` | a subquery or parenthesized joins inside `FROM`/`JOIN`; make it a named CTE | |
| `where-one-equals-one` | a `WHERE` that doesn't open with `1=1`, or `AND` conditions sharing a line | ✅ |
| `select-star` | `SELECT *` (or suggests `* EXCLUDE` where the engine has it) | |
| `unused-cte` | a CTE nothing reads | |
| `order-by-in-cte` | `ORDER BY` inside a CTE, where it does nothing | ✅ |
| `distinct-group-by` | `DISTINCT` on top of `GROUP BY` | |
| `use-qualify` / `use-distinct-on` | `row_number()` + `WHERE rn = 1` | |
| `union-dedupe` | `UNION` where `UNION ALL` was likely meant | |
| `null-case` | `CASE WHEN x IS NULL THEN 0 ELSE x END` | ✅ |
| `group-by-all` / `group-by-key` | any hand-written `GROUP BY` list where the engine has `GROUP BY ALL`; on Postgres, a long list that could group by the primary key | |
| `function-on-filter` | Postgres: a function on a filtered column, which skips the index | |
| `old-lambda` | DuckDB: the removed `x -> …` lambda syntax | |
| `vague-cte-name` | CTE names like `cte_1`, `t2`, `tmp`, `final` | |
| `vague-alias` | table aliases like `t1`, `a`, `x` | |
| `missing-cte-summary` / `long-cte-summary` | a CTE with no summary above it, or one over two lines | |
| `padding` | "This CTE", "basically", "in order to"… in a CTE summary | |
| `missing-grain` | a query that doesn't open with `-- one row per <grain>: <what it answers>` | |
| `summary-shape` | a CTE summary that doesn't start with "one row per" | |
| `unnamed-expression` | a computed column with no `AS` name | |
| `ordinal` | `ORDER BY 1` / `GROUP BY 1, 2` | |
| `trailing-comma` | commas at the end of lines; bettersql leads with them | ✅ |
| `keyword-case` | keywords or function names that aren't UPPERCASE | ✅ |
| `clause-own-line` | a clause (`FROM`, a join, `WHERE`…) that doesn't start its own line | ✅ |
| `one-column-per-line` | several columns on one line, or columns on the `SELECT` line | ✅ |
| `indent` | lines off the 4-space layout, or tabs | ✅ |
