import contextlib
import io
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import dictionary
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


class Probes(unittest.TestCase):
    def test_every_probe_in_the_repo_is_allowed(self):
        for d in ("duckdb", "postgres", "snowflake"):
            self.assertTrue(dictionary.probes(d))

    def test_a_probe_that_could_reach_the_shell_is_refused(self):
        real = dictionary.REFS
        for bad in ("\\! echo hi", ".shell echo hi", "SELECT 1; \\copy t TO 'x'"):
            with self.subTest(probe=bad), tempfile.TemporaryDirectory() as d:
                (pathlib.Path(d) / "probes.md").write_text(f"## DuckDB\n| id | probe |\n| --- | --- |\n| x | `{bad}` |\n")
                dictionary.REFS = pathlib.Path(d)
                try:
                    with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
                        dictionary.probes("duckdb")
                    self.assertIn("Refusing to run", out.getvalue())
                finally:
                    dictionary.REFS = real

    def test_probes_run_in_safe_mode_and_never_through_stdin(self):
        calls = []
        real = dictionary.subprocess.run
        dictionary.subprocess.run = lambda cmd, **kw: calls.append((cmd, kw)) or None
        try:
            dictionary.run_duckdb("SELECT 1")
            dictionary.run_postgres("SELECT 1", None)
        finally:
            dictionary.subprocess.run = real
        self.assertIn("-safe", calls[0][0])
        self.assertEqual(calls[1][0][-2:], ["-c", "SELECT 1"])
        self.assertNotIn("input", calls[1][1])


if __name__ == "__main__":
    unittest.main()
