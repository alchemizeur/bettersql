import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from dictionary import DOCS_STALE_DAYS, reference


def status(dialect, day):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "dictionary.py"), "status", "--dialect", dialect, "--today", day],
                          capture_output=True, text=True)


class DocsAge(unittest.TestCase):
    def test_every_reference_names_where_to_look_for_news(self):
        for d in ("duckdb", "postgres", "snowflake"):
            with self.subTest(dialect=d):
                meta, rows = reference(d)
                self.assertTrue(meta.get("last_pulled"))
                self.assertTrue(meta.get("release_notes", "").startswith("https://"))
                self.assertTrue(rows)

    def test_asks_to_check_the_docs_only_once_they_are_old(self):
        import datetime as dt
        for d in ("duckdb", "postgres", "snowflake"):
            checked = dt.date.fromisoformat(reference(d)[0]["last_pulled"])
            with self.subTest(dialect=d):
                fresh = status(d, (checked + dt.timedelta(days=DOCS_STALE_DAYS)).isoformat())
                stale = status(d, (checked + dt.timedelta(days=DOCS_STALE_DAYS + 1)).isoformat())
                self.assertNotIn("release notes", fresh.stdout)
                self.assertIn(f"ASK: references/{d}.md was last checked", stale.stdout)
                self.assertEqual(stale.returncode, 2)


if __name__ == "__main__":
    unittest.main()
