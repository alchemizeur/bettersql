import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from check import FIXABLE, check, fix, tokens


def duck(db, sql, *flags):
    return subprocess.run(["duckdb", "-no-agent", *flags, db, "-c", sql], capture_output=True, text=True, timeout=600)


def rows(db, sql):
    r = duck(db, sql, "-readonly", "-csv")
    return r.returncode, hashlib.md5("\n".join(sorted(r.stdout.splitlines())).encode()).hexdigest()


def main():
    if not shutil.which("duckdb"):
        print("Needs the duckdb CLI.")
        sys.exit(2)
    ext = duck(":memory:", "SELECT count(*) FROM duckdb_extensions() WHERE extension_name IN ('tpch', 'tpcds') AND installed", "-csv", "-noheader")
    if ext.stdout.strip() != "2":
        print("Needs DuckDB's official tpch and tpcds extensions. Install them once with:\n  duckdb -c \"INSTALL tpch; INSTALL tpcds;\"")
        sys.exit(2)
    tmp = pathlib.Path(tempfile.mkdtemp())
    ok = True
    for name, gen, fn in (("TPC-H", "CALL dbgen(sf = 0.1)", "tpch_queries"), ("TPC-DS", "CALL dsdgen(sf = 0.1)", "tpcds_queries")):
        db = str(tmp / f"{fn}.duckdb")
        duck(db, gen)
        queries = json.loads(duck(db, f"SELECT query_nr, query FROM {fn}()", "-readonly", "-json").stdout)
        clean, before, after, left = 0, 0, 0, 0
        for q in queries:
            raw = q["query"]
            once, applied = fix(raw)
            before, after = before + raw.count("\n"), after + once.count("\n")
            left += sum(r in FIXABLE for _, r, _ in check(once, "duckdb"))
            same = tokens(once) == tokens(raw) and fix(once)[0] == once and not any(a.startswith("refused") for a in applied)
            r1, r2 = rows(db, raw), rows(db, once)
            if same and r1[0] == 0 and r1 == r2:
                clean += 1
            else:
                print(f"FAIL {name} q{q['query_nr']}")
        ok &= clean == len(queries)
        print(f"{name}: {clean}/{len(queries)} clean (same tokens, stable, same rows); {before} -> {after} lines; layout findings left: {left}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
