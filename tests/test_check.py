import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from check import DEFAULT, check, fix

G = "-- one row per customer: test\n"
BAD = {
    "left-join-where": "SELECT\n    c.id\n    , p.amount\nFROM customers AS c\nLEFT JOIN payments AS p\n    ON p.customer_id = c.id\nWHERE p.status = 'paid'\n",
    "not-in-subquery": "SELECT\n    c.id\nFROM customers AS c\nWHERE c.id NOT IN (SELECT customer_id FROM banned)\n",
    "null-compare": "SELECT\n    c.id\nFROM customers AS c\nWHERE c.email = NULL\n",
    "between-timestamp": "SELECT\n    o.id\nFROM orders AS o\nWHERE o.created_at BETWEEN '2026-01-01' AND '2026-01-31'\n",
    "select-star": "SELECT\n    *\nFROM orders\n",
    "one-equals-one": "SELECT\n    o.id\nFROM orders AS o\nWHERE 1=1\n    AND o.id > 3\n",
    "bare-join": "SELECT\n    o.id\nFROM orders AS o\nJOIN customers AS c\n    ON c.id = o.customer_id\n",
    "distinct-group-by": "SELECT DISTINCT\n    id\n    , SUM(revenue) AS revenue\nFROM t\nGROUP BY id\n",
    "vague-cte-name": "\n-- one row per order: paid ones\nWITH cte_1 AS (\n    SELECT\n        id\n    FROM orders\n)\nSELECT\n    id\nFROM cte_1\n",
    "trailing-comma": "SELECT\n    id,\n    name\nFROM orders\n",
    "keyword-case": "select\n    id\nfrom orders\n",
    "ordinal": "SELECT\n    id\n    , COUNT(*) AS n\nFROM orders\nGROUP BY id\nORDER BY 1\n",
}
GOOD = {
    "left-join-where": "SELECT\n    c.id\n    , p.amount\nFROM customers AS c\nLEFT JOIN payments AS p\n    ON p.customer_id = c.id\n    AND p.status = 'paid'\n",
    "not-in-subquery": "SELECT\n    c.id\nFROM customers AS c\nWHERE NOT EXISTS (SELECT 1 FROM banned AS b WHERE b.customer_id = c.id)\n",
    "null-compare": "SELECT\n    c.id\nFROM customers AS c\nWHERE c.email IS NULL\n",
    "between-timestamp": "SELECT\n    o.id\nFROM orders AS o\nWHERE o.created_at >= '2026-01-01'\n    AND o.created_at < '2026-02-01'\n",
}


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
        sql = G + 'SELECT\n    o."Select"\n    , o."from date"\nFROM "Orders Table" AS o\n'
        self.assertEqual(rules(sql, "postgres"), set())

    def test_missing_grain(self):
        self.assertIn("missing-grain", rules(BAD["select-star"], "duckdb"))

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

    def test_fix_clears_layout_findings(self):
        for rule in ("trailing-comma", "keyword-case", "one-equals-one", "bare-join"):
            with self.subTest(rule=rule):
                fixed, _ = fix(G + BAD[rule])
                self.assertNotIn(rule, rules(fixed, "duckdb"))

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


if __name__ == "__main__":
    unittest.main()
