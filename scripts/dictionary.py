import argparse
import csv
import datetime as dt
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ACCOUNT = ROOT / "account"
REFS = ROOT / "references"
STALE_DAYS = 30
DOCS_STALE_DAYS = 60
DIALECTS = ("duckdb", "postgres", "snowflake")
SECTION = {"duckdb": "DuckDB", "postgres": "Postgres", "snowflake": "Snowflake"}
LABEL = {"snowflake": "your Snowflake account", "duckdb": "your DuckDB install", "postgres": "your Postgres server"}
NAME_COL = {"snowflake": "name", "duckdb": "function_name"}
BUILTIN_COL = {"snowflake": "is_builtin", "duckdb": "internal"}


def snapshot(d):
    return ACCOUNT / f"{d}.json"


def version(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:2])


def newer(engine, docs):
    e, r = version(engine), version(docs)
    return e[:len(r)] > r


def today(a):
    return dt.date.fromisoformat(a.today) if getattr(a, "today", None) else dt.date.today()


def load(d):
    p = snapshot(d)
    return json.loads(p.read_text()) if p.exists() else None


def table(lines, first):
    rows, cols = [], None
    for ln in lines:
        if ln.startswith(f"| {first} "):
            cols = [c.strip() for c in ln.strip("|").split(" | ")]
        elif cols and ln.startswith("| ---"):
            continue
        elif cols and ln.startswith("| "):
            cells = [c.strip() for c in ln.strip().strip("|").split(" | ")]
            rows.append(dict(zip(cols, cells)))
        elif cols:
            break
    return rows


def reference(d):
    text = (REFS / f"{d}.md").read_text()
    meta = dict(re.findall(r"^(\w+): (.+)$", text.split("---")[1], re.M))
    rows = table(text.split("\n"), "construct")
    for r in rows:
        r["needs"] = [n.strip() for n in r["needs"].split(",")]
    return meta, rows


def probes(d):
    text = (REFS / "probes.md").read_text()
    part = text.split(f"## {SECTION[d]}\n", 1)[1].split("\n## ", 1)[0]
    found = {r["id"]: re.search(r"`([^`]+)`", r["probe"]).group(1) for r in table(part.split("\n"), "id")}
    for name, sql in found.items():
        if "\\" in sql or sql.lstrip().startswith("."):
            print(f"Refusing to run references/probes.md: probe '{name}' has a backslash or starts with a dot, "
                  f"which psql and duckdb read as a command for the shell. Remove it.")
            sys.exit(2)
    return found


def builtins(rows, d):
    cols = {c.strip().lower(): c for c in rows.fieldnames}
    name, flag = cols[NAME_COL[d]], cols[BUILTIN_COL[d]]
    return sorted({r[name].strip().upper() for r in rows if r[flag].strip().upper() in ("Y", "TRUE")})


def need_met(n, fns, passed):
    kind, _, name = n.partition(":")
    if kind == "fn":
        return name.upper() in fns
    if kind == "probe":
        return passed.get(name)
    return True


def evaluate(d, fns, passed):
    meta, rows = reference(d)
    use, missing, unchecked = [], [], []
    for r in rows:
        results = {n: need_met(n, fns, passed) for n in r["needs"]}
        entry = {k: r[k] for k in ("construct", "replaces", "since", "doc") if k in r}
        if all(results.values()):
            if "docs" in r["needs"]:
                entry["note"] = "checked against the docs only"
            use.append(entry)
        elif any(v is False for v in results.values()):
            entry["missing"] = [n for n, v in results.items() if v is False]
            missing.append(entry)
        else:
            entry["unchecked"] = [n for n, v in results.items() if v is None]
            unchecked.append(entry)
    return meta, use, missing, unchecked


def write(a, d, ver, fns, passed):
    old = load(d)
    meta, use, missing, unchecked = evaluate(d, set(fns), passed)
    ACCOUNT.mkdir(exist_ok=True)
    snap = {
        "dialect": d,
        "version": ver,
        "pulled": today(a).isoformat(),
        "reference": {k: meta.get(k) for k in ("last_pulled", "docs_version", "release_seen")},
        "use": use,
        "not_on_this_version": missing,
        "unchecked": unchecked,
        "probes": passed,
        "functions": fns,
    }
    snapshot(d).write_text(json.dumps(snap, indent=1))
    print(f"Saved {d} {ver}: {len(fns)} built-in functions, {sum(v is True for v in passed.values())}/{len(passed)} probes passed.")
    print(f"Use: {len(use)} of {len(use) + len(missing) + len(unchecked)} constructs in references/{d}.md.")
    for m in missing:
        print(f"  not on {ver}: {m['construct']}" + (f" (since {m['since']})" if m.get("since") else ""))
    for u in unchecked:
        print(f"  unchecked: {u['construct']} ({', '.join(u['unchecked'])})")
    docs = meta.get("docs_version")
    if docs and newer(ver, docs):
        print(f"NOTE: references/{d}.md was checked through {docs}; you're on {ver}, which is newer. Its advice may miss new features.")
    if old:
        added = sorted(set(fns) - set(old["functions"]))
        gone = sorted(set(old["functions"]) - set(fns))
        print(f"New since {old['pulled']} ({old['version']}): {', '.join(added) or 'none'}")
        if gone:
            print(f"No longer listed: {', '.join(gone)}")
        flipped = sorted(k for k, v in passed.items() if v and old.get("probes", {}).get(k) is False)
        if flipped:
            print(f"Clauses that now work: {', '.join(flipped)}")


def run_duckdb(sql):
    return subprocess.run([shutil.which("duckdb"), "-safe", "-csv", "-c", sql], capture_output=True, text=True)


def run_postgres(sql, db):
    cmd = [shutil.which("psql"), "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1"] + (["-d", db] if db else [])
    return subprocess.run(cmd + ["-c", sql], capture_output=True, text=True)


def pull(a):
    d = a.dialect
    exe = {"duckdb": "duckdb", "postgres": "psql"}[d]
    if not shutil.which(exe):
        print(f"No `{exe}` command found, so I can't reach {LABEL[d]}.")
        sys.exit(2)
    if d == "duckdb":
        r = run_duckdb("SELECT version()")
        if r.returncode:
            print(f"Couldn't run duckdb in safe mode: {r.stderr.strip()}\nUpdate the duckdb CLI to a version that has the -safe flag.")
            sys.exit(2)
        ver = r.stdout.split("\n")[1].strip()
        out = run_duckdb("SELECT function_name, internal FROM duckdb_functions()").stdout
        fns = builtins(csv.DictReader(io.StringIO(out)), "duckdb")
        passed = {k: run_duckdb(sql).returncode == 0 for k, sql in probes(d).items()}
    else:
        r = run_postgres("SHOW server_version;", a.db)
        if r.returncode:
            print(f"Couldn't connect: {r.stderr.strip()}\nPass --db with a database name or connection string.")
            sys.exit(2)
        ver = r.stdout.split()[0]
        out = run_postgres("SELECT DISTINCT upper(p.proname) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'pg_catalog' ORDER BY 1;", a.db).stdout
        fns = out.split()
        passed = {k: run_postgres(f"BEGIN;\n{sql}\nROLLBACK;\n", a.db).returncode == 0 for k, sql in probes(d).items()}
    write(a, d, ver, fns, passed)


def save(a):
    if not pathlib.Path(a.csv).is_file():
        print(f"No file at {a.csv}. Export SHOW FUNCTIONS; as CSV and pass its path.")
        sys.exit(2)
    with open(a.csv, newline="") as f:
        fns = builtins(csv.DictReader(f), a.dialect)
    write(a, a.dialect, a.version, fns, {k: None for k in probes(a.dialect)})


def docs_age(a, d):
    meta, _ = reference(d)
    checked = meta.get("last_pulled")
    if not checked:
        return
    age = (today(a) - dt.date.fromisoformat(checked)).days
    if age > DOCS_STALE_DAYS:
        where = meta.get("release_notes") or meta.get("docs")
        print(f"ASK: references/{d}.md was last checked against {SECTION[d]}'s docs on {checked}, {age} days ago. "
              f"Want me to read the release notes ({where}) for anything new since then and add it?")
        return True


def status(a):
    d, s = a.dialect, load(a.dialect)
    stale_docs = docs_age(a, d)
    if not s:
        print(f"ASK: No snapshot of {LABEL[d]} yet. Want me to check which functions and clauses it has?")
        sys.exit(2)
    age = (today(a) - dt.date.fromisoformat(s["pulled"])).days
    print(f"Last pulled {s['pulled']} ({age} days ago): {d} {s['version']}, {len(s['use'])} constructs to use, "
          f"{len(s['not_on_this_version'])} not on this version, {len(s['unchecked'])} unchecked.")
    meta, _ = reference(d)
    ask = []
    if a.version and version(a.version) > version(s["version"]):
        print(f"You're now on {a.version}.")
        ask.append("version")
    if age > STALE_DAYS:
        ask.append("age")
    if meta.get("last_pulled") != s["reference"].get("last_pulled"):
        print(f"references/{d}.md was updated ({meta.get('last_pulled')}) after this snapshot was made.")
        ask.append("reference")
    docs = meta.get("docs_version")
    if docs and newer(a.version or s["version"], docs):
        print(f"NOTE: references/{d}.md was checked through {docs}; {a.version or s['version']} is newer, so its advice may miss new features.")
    if stale_docs and not ask:
        sys.exit(2)
    if ask:
        print(f"ASK: Last pulled {s['pulled']} on {d} {s['version']}. Want me to check {LABEL[d]} again and show what changed?")
        sys.exit(2)


def use(a):
    s = load(a.dialect)
    if not s:
        print(f"No snapshot yet. Use the rows in references/{a.dialect}.md whose since is at or below their version.")
        sys.exit(2)
    print(f"{a.dialect} {s['version']}, pulled {s['pulled']}. Use:")
    for r in s["use"]:
        print(f"  {r['construct']}  <-  {r['replaces']}" + (f"  ({r['note']})" if r.get("note") else ""))
    for key, label in (("not_on_this_version", "Not on this version, don't use"), ("unchecked", "Unchecked, confirm in the docs first")):
        if s[key]:
            print(f"{label}:")
            for r in s[key]:
                print(f"  {r['construct']}" + (f" (since {r['since']})" if r.get("since") else ""))


def has(a):
    s = load(a.dialect)
    if not s:
        print("No snapshot yet.")
        sys.exit(2)
    fns, passed = set(s["functions"]), s["probes"]
    ok = True
    for n in a.names:
        if n.upper() in fns:
            print(f"{n.upper()}: yes")
        elif passed.get(n.lower()):
            print(f"{n.lower()}: yes (probe passed)")
        elif passed.get(n.lower()) is False:
            print(f"{n.lower()}: NOT in {LABEL[a.dialect]} (probe failed)")
            ok = False
        elif s["dialect"] != "snowflake":
            print(f"{n.upper()}: NOT in {LABEL[a.dialect]} (not in its function list)")
            ok = False
        else:
            print(f"{n.upper()}: not in the function list or the probes; check the docs before using it")
            ok = False
    sys.exit(0 if ok else 1)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("status")
    p.add_argument("--dialect", choices=DIALECTS, required=True)
    p.add_argument("--version")
    p.add_argument("--today")
    p.set_defaults(run=status)
    p = sub.add_parser("pull")
    p.add_argument("--dialect", choices=("duckdb", "postgres"), required=True)
    p.add_argument("--db")
    p.add_argument("--today")
    p.set_defaults(run=pull)
    p = sub.add_parser("save")
    p.add_argument("csv")
    p.add_argument("--dialect", choices=("snowflake",), default="snowflake")
    p.add_argument("--version", required=True)
    p.add_argument("--today")
    p.set_defaults(run=save)
    p = sub.add_parser("use")
    p.add_argument("--dialect", choices=DIALECTS, required=True)
    p.set_defaults(run=use)
    p = sub.add_parser("has")
    p.add_argument("names", nargs="+")
    p.add_argument("--dialect", choices=DIALECTS, required=True)
    p.set_defaults(run=has)
    a = ap.parse_args()
    a.run(a)


if __name__ == "__main__":
    main()
