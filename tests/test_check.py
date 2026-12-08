import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check as checker
from check import DEFAULT, check, fix, tokens

G = "-- one row per customer: test\n"
BAD = {
    "left-join-where": "SELECT\n    c.id\n    , p.amount\nFROM customers AS c\nLEFT JOIN payments AS p\n    ON p.customer_id = c.id\nWHERE p.status = 'paid'\n",
    "not-in-subquery": "SELECT\n    c.id\nFROM customers AS c\nWHERE c.id NOT IN (SELECT customer_id FROM banned)\n",
    "null-compare": "SELECT\n    c.id\nFROM customers AS c\nWHERE c.email = NULL\n",
    "between-timestamp": "SELECT\n    o.id\nFROM orders AS o\nWHERE o.created_at BETWEEN '2026-01-01' AND '2026-01-31'\n",
    "select-star": "SELECT\n    *\nFROM orders\n",
    "where-one-equals-one": "SELECT\n    o.id\nFROM orders AS o\nWHERE o.id > 3\n",
    "bare-join": "SELECT\n    o.id\nFROM orders AS o\nJOIN customers AS c\n    ON c.id = o.customer_id\n",
    "distinct-group-by": "SELECT DISTINCT\n    id\n    , SUM(revenue) AS revenue\nFROM t\nGROUP BY id\n",
    "vague-cte-name": "\n-- one row per order: paid ones\nWITH cte_1 AS (\n    SELECT\n        id\n    FROM orders\n)\nSELECT\n    id\nFROM cte_1\n",
    "trailing-comma": "SELECT\n    id,\n    name\nFROM orders\n",
    "keyword-case": "select\n    id\nfrom orders\n",
    "ordinal": "SELECT\n    id\n    , COUNT(*) AS n\nFROM orders\nGROUP BY id\nORDER BY 1\n",
}
GOOD = {
    "left-join-where": "SELECT\n    c.id\n    , p.amount\nFROM\n    customers c\nLEFT JOIN\n    payments p\n    ON p.customer_id = c.id\n    AND p.status = 'paid'\n",
    "not-in-subquery": "SELECT\n    c.id\nFROM\n    customers c\nLEFT JOIN\n    banned b\n    ON b.customer_id = c.id\nWHERE\n    1=1\n    AND b.customer_id IS NULL\n",
    "null-compare": "SELECT\n    c.id\nFROM\n    customers c\nWHERE\n    1=1\n    AND c.email IS NULL\n",
    "between-timestamp": "SELECT\n    o.id\nFROM\n    orders o\nWHERE\n    1=1\n    AND o.created_at >= '2026-01-01'\n    AND o.created_at < '2026-02-01'\n",
}
MESSY = """-- one row per customer: their latest paid order

-- one row per order: paid orders only
with paid_orders as (
    select o.id, o.customer_id from orders as o left join payments as p on p.order_id = o.id and p.amount > 0 where o.id > 0
),
-- one row per customer: their newest paid order
latest_paid as (
    select po.customer_id, max(po.id) as latest_order_id from paid_orders as po group by po.customer_id, po.id
)
select lp.customer_id, lp.latest_order_id from latest_paid as lp order by lp.customer_id desc, lp.latest_order_id
"""
LAYOUT = """-- one row per customer: their latest paid order

WITH
-- one row per order: paid orders only
paid_orders AS (
SELECT
    o.id
    , o.customer_id
FROM
    orders AS o
LEFT JOIN
    payments AS p
    ON p.order_id = o.id
    AND p.amount > 0
WHERE
    o.id > 0
)
-- one row per customer: their newest paid order
, latest_paid AS (
SELECT
    po.customer_id
    , MAX(po.id) AS latest_order_id
FROM
    paid_orders AS po
GROUP BY
    po.customer_id
    , po.id
)
SELECT
    lp.customer_id
    , lp.latest_order_id
FROM
    latest_paid AS lp
ORDER BY
    lp.customer_id DESC
    , lp.latest_order_id
"""
HOUSE = """-- one row per customer: their latest paid order

WITH
paid_orders AS ( -- one row per order: paid orders only
SELECT
    o.id
    , o.customer_id
FROM
    orders o
LEFT JOIN
    payments p
    ON p.order_id = o.id
    AND p.amount > 0
WHERE
    1=1
    AND o.id > 0
)
, latest_paid AS ( -- one row per customer: their newest paid order
SELECT
    po.customer_id
    , MAX(po.id) latest_order_id
FROM
    paid_orders po
GROUP BY
    po.customer_id
    , po.id
)
SELECT
    lp.customer_id
    , lp.latest_order_id
FROM
    latest_paid lp
ORDER BY
    lp.customer_id DESC
    , lp.latest_order_id
"""


def rules(sql, d):
    return {r for _, r, _ in check(sql, d, DEFAULT[d])}


def run(*args, stdin=""):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check.py"), *args], input=stdin, capture_output=True, text=True)


class Rules(unittest.TestCase):
    def test_each_bad_query_gets_its_finding(self):
        for rule, sql in BAD.items():
            for d in ("duckdb", "postgres"):
                with self.subTest(rule=rule, dialect=d):
                    self.assertIn(rule, rules(G + sql, d))

    def test_the_right_way_is_clean(self):
        for rule, sql in GOOD.items():
            for d in ("duckdb", "postgres"):
                with self.subTest(rule=rule, dialect=d):
                    self.assertEqual(rules(G + sql, d), set())

    def test_null_in_a_not_in_list(self):
        sql = G + "SELECT\n    o.id\nFROM orders AS o\nWHERE o.region NOT IN ('test', NULL)\n"
        self.assertIn("null-compare", rules(sql, "postgres"))

    def test_quoted_columns_are_plain_columns(self):
        sql = G + 'SELECT\n    o."Select"\n    , o."from date"\nFROM\n    "Orders Table" o\n'
        self.assertEqual(rules(sql, "postgres"), set())

    def test_not_in_suggests_the_engines_anti_join(self):
        sql = G + BAD["not-in-subquery"]
        msgs = {d: " ".join(m for _, r, m in check(sql, d, DEFAULT[d]) if r == "not-in-subquery") for d in ("duckdb", "postgres")}
        self.assertIn("ANTI JOIN", msgs["duckdb"])
        self.assertIn("IS NULL", msgs["postgres"])

    def test_missing_grain(self):
        self.assertIn("missing-grain", rules(BAD["select-star"], "duckdb"))

    def test_duckdb_never_pairs_group_by_all_with_qualify(self):
        listed = G + "SELECT\n    c.region\n    , SUM(c.v) total\nFROM\n    customers c\nGROUP BY\n    c.region\nQUALIFY ROW_NUMBER() OVER (ORDER BY SUM(c.v)) = 1\n"
        self.assertNotIn("group-by-all", rules(listed, "duckdb"))
        self.assertIn("not-on-engine", rules(listed.replace("GROUP BY\n    c.region", "GROUP BY ALL"), "duckdb"))

    def test_group_by_all_only_where_the_engine_has_it(self):
        self.assertIn("group-by-all", rules(G + BAD["ordinal"], "duckdb"))
        self.assertNotIn("group-by-all", rules(G + BAD["ordinal"], "postgres"))


class Fix(unittest.TestCase):
    def test_fix_is_idempotent(self):
        for rule, sql in BAD.items():
            with self.subTest(rule=rule):
                once, _ = fix(G + sql)
                twice, applied = fix(once)
                self.assertEqual(once, twice)
                self.assertEqual(applied, [])

    def test_fix_only_changes_layout(self):
        queries = [G + q for q in list(BAD.values()) + list(GOOD.values())] + [MESSY, HOUSE]
        queries += [(ROOT / "examples" / d / f).read_text() for d in ("duckdb", "postgres", "snowflake") for f in ("before.sql", "after.sql")]
        for sql in queries:
            with self.subTest(sql=sql[:60]):
                fixed, applied = fix(sql)
                self.assertEqual(tokens(fixed), tokens(sql))
                self.assertFalse([a for a in applied if a.startswith("refused")])

    def test_a_step_that_changes_tokens_is_refused(self):
        real = checker.clause_hits
        checker.clause_hits = lambda sql: [(m.start(), "oops ") for m in __import__("re").finditer(r"\bFROM\b", sql)]
        try:
            sql = G + "SELECT o.id FROM orders o\n"
            fixed, applied = fix(sql)
        finally:
            checker.clause_hits = real
        self.assertIn("refused: clauses moved to their own lines (it would have changed the query, not just its layout)", applied)
        self.assertNotIn("oops", fixed)

    def test_tokens_ignore_layout_but_not_meaning(self):
        self.assertEqual(tokens("select a,\n  b -- note\nfrom t"), tokens("SELECT\n    a\n    , b\nFROM\n    t"))
        self.assertNotEqual(tokens("SELECT a AS x FROM t"), tokens("SELECT a x FROM t"))
        self.assertNotEqual(tokens("WHERE s = 'Paid'"), tokens("WHERE s = 'PAID'"))
        self.assertNotEqual(tokens('SELECT "Total"'), tokens('SELECT "TOTAL"'))

    def test_fix_clears_layout_findings(self):
        for rule in ("trailing-comma", "keyword-case"):
            with self.subTest(rule=rule):
                fixed, _ = fix(G + BAD[rule])
                self.assertNotIn(rule, rules(fixed, "duckdb"))

    def test_messy_query_gets_the_layout_and_leaves_edits_to_claude(self):
        fixed, _ = fix(MESSY)
        self.assertEqual(fixed, LAYOUT)
        self.assertEqual(rules(fixed, "postgres"), {"summary-place", "alias-as", "where-one-equals-one"})
        self.assertEqual(rules(HOUSE, "postgres"), set())
        self.assertEqual(fix(HOUSE)[0], HOUSE)

    def test_where_gets_one_and_per_line(self):
        fixed, _ = fix(G + "SELECT\n    o.id\nFROM orders o\nWHERE 1=1 AND o.a = 1 AND o.d BETWEEN 1 AND 5 AND o.b = 2\n")
        self.assertTrue(fixed.endswith("WHERE\n    1=1\n    AND o.a = 1\n    AND o.d BETWEEN 1 AND 5\n    AND o.b = 2\n"))

    def test_statements_get_their_own_lines(self):
        cases = {
            "create table t2 as select a.id, a.x from t a\n": "CREATE TABLE t2 AS\nSELECT\n    a.id\n    , a.x\nFROM\n    t a\n",
            "insert into t2 (id, x) select a.id, a.x from t a\n": "INSERT INTO t2 (id, x)\nSELECT\n    a.id\n    , a.x\nFROM\n    t a\n",
            "update t set x = 1, y = coalesce(y, 2) where id = 2\n": "UPDATE t\nSET\n    x = 1\n    , y = COALESCE(y, 2)\nWHERE\n    id = 2\n",
            "select a.id from t a union all select b.id from u b\n": "SELECT\n    a.id\nFROM\n    t a\nUNION ALL\nSELECT\n    b.id\nFROM\n    u b\n",
            "merge into t using s on t.id = s.id when matched then update set x = s.x when not matched then insert (id, x) values (s.id, s.x)\n":
                "MERGE INTO t\nUSING s\n    ON t.id = s.id\nWHEN MATCHED THEN UPDATE SET x = s.x\nWHEN NOT MATCHED THEN INSERT (id, x) VALUES (s.id, s.x)\n",
            "with x as (select 1 as n), y as (select n from x) select n from y\n":
                "WITH\nx AS (\nSELECT\n    1 AS n\n)\n, y AS (\nSELECT\n    n\nFROM\n    x\n)\nSELECT\n    n\nFROM\n    y\n",
            "set search_path = foo\n": "SET search_path = foo\n",
            "select a from t join u using (id)\n": "SELECT\n    a\nFROM\n    t\nJOIN\n    u USING (id)\n",
        }
        for sql, want in cases.items():
            with self.subTest(sql=sql[:40]):
                fixed, _ = fix(sql)
                self.assertEqual(fixed, want)
                self.assertEqual(fix(fixed)[0], fixed)

    def test_a_double_dash_inside_a_string_is_not_a_comment(self):
        sql = G + "select 'a, from -- b' s, c.name from customers c where c.name <> 'x' order by c.name\n"
        fixed, applied = fix(sql)
        self.assertFalse([a for a in applied if a.startswith("refused")])
        self.assertIn("SELECT\n    'a, from -- b' s\n    , c.name\nFROM\n    customers c\n", fixed)

    def test_leading_commas_inside_a_function_keep_their_indent(self):
        sql = (G + "SELECT\n    d signup_date\nFROM\n    GENERATE_SERIES(\n        DATE '2026-01-01'\n"
               "        , DATE '2026-01-07'\n        , INTERVAL 1 DAY\n    ) t(d)\n")
        self.assertEqual(fix(sql)[0], sql)
        self.assertNotIn("indent", rules(sql, "duckdb"))

    def test_lateral_flatten_after_a_comma_is_not_a_comma_join(self):
        sql = G + "SELECT\n    e.event_id\n    , i.value:sku::VARCHAR sku\nFROM\n    events e\n    , LATERAL FLATTEN(INPUT => e.payload:items) i\n"
        self.assertNotIn("comma-join", rules(sql, "snowflake"))
        self.assertIn("comma-join", rules(G + "SELECT\n    t.a\nFROM\n    t, u\n", "snowflake"))

    def test_token_edits_are_flagged_not_made(self):
        cases = {
            "where-one-equals-one": "SELECT\n    o.id\nFROM\n    orders o\nWHERE\n    o.a = 1 OR o.b = 2\n",
            "bare-join": BAD["bare-join"],
            "alias-as": "SELECT\n    COUNT(*) AS n\nFROM\n    orders o\n",
        }
        for rule, sql in cases.items():
            with self.subTest(rule=rule):
                fixed, _ = fix(G + sql)
                self.assertIn(rule, rules(fixed, "duckdb"))

    def test_as_is_only_flagged_where_it_can_go(self):
        sql = G + "SELECT\n    EXTRACT(YEAR FROM c.at) AS year\n    , CAST(c.x AS INT) x_int\n    , a IS DISTINCT FROM b changed\n    , SUM(c.v) \"Total Value\"\nFROM\n    customers c\n"
        self.assertEqual(rules(sql, "postgres"), set())

    def test_distinct_on_stays_whole(self):
        fixed, _ = fix(G + "select distinct on (c.id) c.id, c.x from customers c order by c.id, c.x desc\n")
        self.assertIn("SELECT DISTINCT ON (c.id)\n    c.id\n    , c.x\nFROM\n    customers c\nORDER BY\n    c.id\n    , c.x DESC\n", fixed)
        self.assertEqual(rules(fixed, "postgres"), set())

    def test_closing_paren_lines_up_with_its_opener(self):
        sql = (G + "SELECT\n    p.id\nFROM\n    products p\nWHERE\n    1=1\n    AND NOT EXISTS (\n        SELECT 1\n"
               "        FROM order_items oi\n        WHERE oi.product_id = p.id\n    )\n")
        self.assertEqual(rules(sql, "postgres"), set())
        self.assertEqual(fix(sql)[0], sql)

    def test_fix_leaves_results_changing_bugs_for_judgment(self):
        for rule in ("left-join-where", "not-in-subquery", "null-compare"):
            with self.subTest(rule=rule):
                fixed, _ = fix(G + BAD[rule])
                self.assertIn(rule, rules(fixed, "duckdb"))


class Examples(unittest.TestCase):
    def test_after_is_clean_and_before_is_not(self):
        for d in ("duckdb", "postgres", "snowflake"):
            with self.subTest(dialect=d):
                ex = ROOT / "examples" / d
                self.assertEqual(rules((ex / "after.sql").read_text(), d), set())
                self.assertTrue(rules((ex / "before.sql").read_text(), d))


class Errors(unittest.TestCase):
    def test_missing_file(self):
        r = run("no_such_file.sql")
        self.assertEqual(r.returncode, 2)
        self.assertIn("No file at", r.stdout)

    def test_unknown_dialect(self):
        r = run("--dialect", "mysql", stdin="SELECT 1")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Unknown dialect", r.stdout)

    def test_help_and_unknown_options(self):
        self.assertIn("usage: check.py", run("--help").stdout)
        r = run("--dialect=duckdb", stdin="SELECT 1")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Unknown option --dialect=duckdb", r.stdout)

    def test_a_dash_reads_the_piped_query(self):
        self.assertIn("stdin:1  null-compare", run("-", stdin="SELECT a FROM t WHERE a = NULL").stdout)

    def test_a_second_fix_keeps_the_first_original(self):
        with tempfile.TemporaryDirectory() as d:
            q = pathlib.Path(d) / "q.sql"
            q.write_text("select a from t\n")
            run(str(q), "--fix")
            q.write_text(q.read_text() + "select b from t\n")
            r = run(str(q), "--fix")
            self.assertEqual(pathlib.Path(str(q) + ".orig").read_text(), "select a from t\n")
            self.assertIn("earlier original kept", r.stdout)

    def test_a_query_over_the_size_limit_is_refused(self):
        r = run(stdin="SELECT 1 -- " + "x" * checker.MAX_CHARS)
        self.assertEqual(r.returncode, 2)
        self.assertIn("the check takes up to 100,000", r.stdout)

    def test_long_words_and_long_blank_runs_stay_fast(self):
        for sql in ("select " + "a" * 20000 + "_at = '2026-01-01' from t", "select a" + " " * 20000 + "as b from t"):
            start = time.time()
            check(sql, "duckdb", DEFAULT["duckdb"])
            self.assertLess(time.time() - start, 2)

    def test_a_huge_query_stays_fast(self):
        sql = "select " + ",".join(f"c{i} as x{i}" for i in range(2000)) + " from t"
        start = time.time()
        fix(sql)
        self.assertLess(time.time() - start, 2)


if __name__ == "__main__":
    unittest.main()
