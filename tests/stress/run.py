import hashlib
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "scripts"))
from check import DEFAULT, check, fix, tokens


def run(db, sql):
    r = subprocess.run(["duckdb", "-no-agent", "-readonly", "-csv", db, "-c", sql], capture_output=True, text=True)
    return r.returncode, hashlib.md5(r.stdout.encode()).hexdigest(), r.stderr.strip()[:150]


def main():
    if not shutil.which("duckdb"):
        print("Needs the duckdb CLI.")
        sys.exit(2)
    db = str(pathlib.Path(tempfile.mkdtemp()) / "shop.duckdb")
    subprocess.run(["duckdb", "-no-agent", db, "-c", (HERE / "shop.sql").read_text()], check=True, capture_output=True)
    files = sorted((HERE / "queries").glob("*.sql"))
    clean = 0
    for f in files:
        raw = f.read_text()
        try:
            t = time.time()
            once, applied = fix(raw)
            ms = (time.time() - t) * 1000
            twice, _ = fix(once)
            check(once, "duckdb", DEFAULT["duckdb"])
        except Exception as e:
            print(f"CRASH {f.stem}: {type(e).__name__}: {e}")
            continue
        problems = []
        if tokens(once) != tokens(raw):
            problems.append("tokens changed")
        if once != twice:
            problems.append("second --fix changed it")
        problems += [a for a in applied if a.startswith("refused")]
        rc1, h1, e1 = run(db, raw)
        rc2, h2, e2 = run(db, once)
        if rc1:
            problems.append(f"original fails on DuckDB: {e1}")
        elif rc2 or h1 != h2:
            problems.append(f"results differ {e2}")
        clean += not problems
        print(f"{'ok  ' if not problems else 'FAIL'} {f.stem} ({ms:.0f} ms){': ' + ' | '.join(problems) if problems else ''}")
    print(f"\n{clean}/{len(files)} clean: same tokens, stable on a second run, same rows on DuckDB")
    sys.exit(0 if clean == len(files) else 1)


if __name__ == "__main__":
    main()
