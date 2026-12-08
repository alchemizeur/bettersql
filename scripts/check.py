import json
import pathlib
import re
import signal
import sys

ACCOUNT = pathlib.Path(__file__).resolve().parent.parent / "account"
DEFAULT = {
    "duckdb": {"qualify": True, "group_by_all": True, "star_exclude": True},
    "snowflake": {"qualify": True, "group_by_all": True, "star_exclude": True},
    "postgres": {"qualify": False, "group_by_all": False, "star_exclude": False, "distinct_on": True, "pk_group_by": True},
}
NULL_FIX = {"snowflake": "use COALESCE / ZEROIFNULL", "duckdb": "use COALESCE(x, 0) / IFNULL(x, 0)", "postgres": "use COALESCE(x, 0)"}
CLAUSE = {
    "qualify": (r"\bqualify\b", "QUALIFY"),
    "group_by_all": (r"\bgroup\s+by\s+all\s*(?=having\b|order\b|limit\b|qualify\b|\)|;|$)", "GROUP BY ALL"),
    "star_exclude": (r"\*\s*exclude\s*\(", "* EXCLUDE"),
}
VAGUE = re.compile(r"(cte|t|tmp|temp|sub|subq|q|step|stage|part|x|data|base|final|result|results|output|joined|agg|df)_?\d*", re.I)
VAGUE_ALIAS = re.compile(r"(t\d+|tmp|temp|sub\d*|subq\d*|q\d*|[a-z]\d*)", re.I)
PADDING = re.compile(r"\b(this cte|this query|here we|we|basically|simply|just|essentially|actually|in order to|note that|helper|various|etc|step \d+)\b", re.I)
JOIN_KINDS = {"inner", "left", "outer", "cross", "full", "asof", "positional", "semi", "anti", "natural"}
KEYWORDS = {"on", "using", "where", "group", "order", "limit", "join", "inner", "left", "right", "full", "cross", "select",
            "union", "qualify", "having", "window", "natural", "lateral", "as", "asof", "positional", "semi", "anti", "tablesample", "using"}
CLAUSE_END = r"\b(?:group\s+by|order\s+by|having|qualify|limit|window|union|except|intersect)\b|\)|;"
DATE_ONLY = re.compile(r"'\d{4}-\d{2}-\d{2}'")
END_OF_DAY = re.compile(r"'\d{4}-\d{2}-\d{2}[ T]23:59(:59(\.9+)?)?'")
TIME_COL = re.compile(r"[\w.]*(?:_at|_ts|_time|timestamp|datetime)\b", re.I)
FIXABLE = {"indent", "trailing-comma", "keyword-case", "one-column-per-line", "clause-own-line"}
KW = set("""select from where group by order having qualify limit offset with as on and or not in is null join inner left
right full outer cross lateral union all distinct case when then else end between like ilike exists asc desc nulls
first last over partition window filter within cast true false recursive materialized using except intersect values
insert into update set delete merge matched returning create table view temporary temp replace exclude asof positional
semi anti any some fetch tablesample repeatable bernoulli system at time zone lambda rows range unbounded preceding
following current row ignore respect natural rollup cube grouping sets array current_date current_timestamp
interval""".split())
TYPES = set("date timestamp timestamptz int integer bigint smallint text varchar numeric decimal boolean float double real json jsonb uuid".split())
PARTS = set("year isoyear quarter month week day dow isodow doy hour minute second epoch".split())
CLAUSES = re.compile(r"\b(?:from|where|group\s+by|having|qualify|window|order\s+by|limit|union(?:\s+all)?|except|intersect|"
                     r"(?:(?:inner|left|right|full|cross|asof|positional|semi|anti|natural)\s+(?:outer\s+)?)?join)\b", re.I)


QUOTED = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|--[^\n]*|/\*.*?\*/", re.S)


def has_comment(raw, start, stop):
    return any(m.group()[0] in "-/" for m in QUOTED.finditer(raw) if start <= m.start() < stop)


def strip(sql):
    def blank(m):
        t = m.group()
        if t[0] == '"':
            return t
        if t[0] == "'":
            return "'" + re.sub(r"[^\n]", " ", t[1:-1]) + "'"
        return re.sub(r"[^\n]", " ", t)
    return QUOTED.sub(blank, sql)


def back(raw, pos):
    while pos > 0 and raw[pos - 1] in " \t":
        pos -= 1
    return pos


def line_of(sql, pos):
    return sql.count("\n", 0, pos) + 1


def close_paren(sql, pos):
    depth = 0
    for i in range(pos, len(sql)):
        depth += {"(": 1, ")": -1}.get(sql[i], 0)
        if depth == 0:
            return i
    return len(sql)


def top_level(body):
    out, depth = [], 0
    for ch in body:
        if ch == "(":
            depth += 1
            out.append(" ")
        elif ch == ")":
            depth -= 1
            out.append(")" if depth < 0 else " ")
        else:
            out.append(ch if depth == 0 else ("\n" if ch == "\n" else " "))
    return "".join(out)


def summary(raw, pos):
    lines = raw[:pos].split("\n")[:-1]
    if lines and re.fullmatch(r"\s*with(\s+recursive)?\s*", lines[-1], re.I):
        lines.pop()
    got = []
    while lines and lines[-1].strip().startswith("--"):
        got.insert(0, lines.pop().strip()[2:].strip())
    return got


def ctes(raw, sql):
    found = []
    for m in re.finditer(r"(?:\bwith(?:\s+recursive)?|,)\s*(\w+)\s+as\s*(?:(?:not\s+)?materialized\s*)?\(", sql, re.I):
        start = m.start(1)
        line_start = sql.rfind("\n", 0, start) + 1
        prefix = sql[line_start:start]
        anchor = line_start if re.fullmatch(r"\s*(?:with(?:\s+recursive)?\s+|,\s*)?", prefix, re.I) else start
        found.append((m.group(1), start, summary(raw, anchor), m.end() - 1))
    return found


def mask(raw):
    sql = strip(raw)
    return re.sub(r'"(?:[^"]|"")*"', lambda m: '"' + " " * (len(m.group()) - 2) + '"', sql)


def levels(sql):
    depth, keep_at, out = 0, {}, []
    for _, _, _, paren in ctes(sql, sql):
        keep_at[paren] = None
    stack = []
    for i, ch in enumerate(sql):
        if ch == "(":
            depth += 1
            stack.append(i in keep_at)
            out.append(" ")
        elif ch == ")":
            depth -= 1
            if stack:
                stack.pop()
            out.append(" ")
        elif ch == "\n":
            out.append("\n")
        else:
            out.append(ch if depth == 0 or (stack and stack[-1]) else " ")
    return "".join(out)


def indent_of(sql, pos):
    start = sql.rfind("\n", 0, pos) + 1
    line = sql[start:]
    return line[: len(line) - len(line.lstrip(" \t"))]


def case_hits(sql):
    hits = []
    for m in re.finditer(r"[A-Za-z_]\w*", sql):
        w, s, e = m.group(), m.start(), m.end()
        if (s and (sql[s - 1].isalnum() or sql[s - 1] in "_.$")) or w == w.upper():
            continue
        lw = w.lower()
        before = sql[max(0, s - 200):s].rstrip()
        prev = re.search(r"(\w+)\s*$", before)
        prev = prev.group(1).lower() if prev else ""
        after = sql[e:e + 3].lstrip()
        if lw in KW:
            hits.append((s, e))
        elif lw in TYPES and (before.endswith("::") or after.startswith("'") or (prev == "as" and sql[e:].lstrip().startswith(")"))):
            hits.append((s, e))
        elif lw in PARTS and re.search(r"\bextract\s*\(\s*$", before, re.I):
            hits.append((s, e))
        elif re.match(r"\s*\(", sql[e:]) and prev not in ("as", "into", "table") and not before.endswith(")"):
            hits.append((s, e))
    return hits


STATEMENT_PARTS = re.compile(r"\bselect\b|\bset\b|\busing\b|\bwhen\s+(?:not\s+)?matched\b", re.I)


def statement_part(lv, m):
    w = m.group().lower()
    before = lv[:m.start()]
    stmt = before[max(before.rfind(";"), 0):]
    if w == "select":
        return not re.search(r"\(\s*$", lv[lv.rfind("\n", 0, m.start()) + 1:m.start()])
    if w == "set":
        return bool(re.search(r"\bupdate\s+[\w.\"]+(?:\s+(?:as\s+)?\w+)?\s*$", before, re.I))
    return bool(re.search(r"\bmerge\s+into\b", stmt, re.I))


def clause_hits(sql):
    lv = levels(sql)
    for m in CLAUSES.finditer(lv):
        if m.group().lower() == "from" and re.search(r"\bdistinct\s*$", lv[:m.start()], re.I):
            continue
        line_start = lv.rfind("\n", 0, m.start()) + 1
        if sql[line_start:m.start()].strip():
            sel = [s.start() for s in re.finditer(r"\b(?:select|with)\b", lv[:m.start()], re.I)]
            yield m.start(), indent_of(sql, sel[-1]) if sel else ""
    for m in STATEMENT_PARTS.finditer(lv):
        line_start = lv.rfind("\n", 0, m.start()) + 1
        if lv[m.start()] != " " and sql[line_start:m.start()].strip() and statement_part(lv, m):
            yield m.start(), indent_of(sql, m.start())
    for _, pos, _, paren in ctes(sql, sql):
        close = close_paren(sql, paren)
        if close < len(sql) and sql[sql.rfind("\n", 0, close) + 1:close].strip():
            yield close, indent_of(sql, pos)
        comma = len(sql[:pos].rstrip()) - 1
        if comma >= 0 and sql[comma] == "," and "\n" not in sql[comma:pos] and sql[sql.rfind("\n", 0, comma) + 1:comma].strip():
            yield comma, indent_of(sql, pos)


def select_lists(sql):
    lv = levels(sql)
    for m in re.finditer(r"\bselect\b(?:\s+all\b|\s+distinct\b(?:\s+on\s*\([^)]*\))?)?", sql, re.I):
        if lv[m.start()] == " ":
            continue
        rest = top_level(sql[m.end():])
        end = None
        for e in re.finditer(r"\bfrom\b|\bunion\b|\bexcept\b|\bintersect\b|\binto\b|;|\)", rest, re.I):
            if e.group().lower() == "from" and re.search(r"\bdistinct\s*$", rest[:e.start()], re.I):
                continue
            end = e
            break
        stop = end.start() if end else len(rest.rstrip())
        commas = [m.end() + i for i, ch in enumerate(rest[:stop]) if ch == ","]
        yield m, m.end(), m.end() + stop, commas, (end.group().lower() if end else "")


STARTERS = re.compile(r"(?:select|with|from|where|group|having|qualify|window|order|limit|offset|union|except|intersect|"
                      r"create|insert|update|delete|merge|set|using|values|returning|when\s+(?:not\s+)?matched|"
                      r"inner|left|right|full|cross|asof|positional|semi|anti|natural|join)\b", re.I)


def open_paren(sql, pos):
    depth = 0
    for i in range(pos, -1, -1):
        depth += {")": 1, "(": -1}.get(sql[i], 0)
        if depth == 0:
            return i
    return -1


WITH_GAP = re.compile(r"[ \t]*\n(?:[ \t]*--[^\n]*\n)*[ \t]*")


def withs(raw):
    sql = mask(raw)
    for m in re.finditer(r"\bwith(?:\s+recursive)?(?=\s+\w+\s+as\s*(?:(?:not\s+)?materialized\s*)?\()", sql, re.I):
        name = re.compile(r"\S").search(sql, m.end()).start()
        line_start = sql.rfind("\n", 0, m.start()) + 1
        alone = not sql[line_start:m.start()].strip()
        yield m, name, line_start, alone and bool(WITH_GAP.fullmatch(raw[m.end():name]))


def inline_summary(raw, paren):
    eol = raw.find("\n", paren)
    eol = len(raw) if eol == -1 else eol
    rest = raw[paren + 1:eol].strip()
    if not rest.startswith("--"):
        return None
    got = [rest[2:].strip()]
    for ln in raw[eol + 1:].split("\n"):
        if not ln.strip().startswith("--"):
            break
        got.append(ln.strip()[2:].strip())
    return got


BODY = re.compile(r"^[ \t]*(select|set|from|(?:(?:inner|left|right|full|cross|asof|positional|semi|anti|natural)\s+(?:outer\s+)?)?join|where|group\s+by|having|qualify|order\s+by)\b", re.I | re.M)
SELECT_KW = re.compile(r"select\b(?:\s+all\b|\s+distinct\b(?:\s+on\s*\([^)]*\))?)?", re.I)


def clause_bodies(sql):
    lv = levels(sql)
    for m in BODY.finditer(lv):
        kw = m.group(1).lower()
        end = SELECT_KW.match(sql, m.start(1)).end() if kw == "select" else m.end(1)
        eol = sql.find("\n", end)
        line = sql[end:eol if eol != -1 else len(sql)]
        if not line.strip() or (kw != "select" and re.match(r"\s*(?:all\b|lateral\b|\()", line, re.I)):
            continue
        if kw == "set" and not re.search(r"\bupdate\s+[\w.\"]+(?:\s+(?:as\s+)?\w+)?\s*$", lv[:m.start(1)], re.I):
            continue
        yield m.start(1), end, end + len(line) - len(line.lstrip(" \t")), " ".join(sql[m.start(1):end].split()).upper()


def ons(sql):
    lv = levels(sql)
    for m in re.finditer(r"(?<!distinct )\bon\b(?!\s*\()", lv, re.I):
        if lv[lv.rfind("\n", 0, m.start()) + 1:m.start()].strip():
            yield m


def by_lists(sql):
    lv = levels(sql)
    for m in re.finditer(r"\b(?:group|order)\s+by\b|\bset\b", lv, re.I):
        if m.group().lower() == "set" and not re.search(r"\bupdate\s+[\w.\"]+(?:\s+(?:as\s+)?\w+)?\s*$", lv[:m.start()], re.I):
            continue
        rest = top_level(sql[m.end():])
        end = re.search(r"\b(?:having|qualify|limit|offset|window|union|except|intersect|order\s+by|where|from|returning)\b|\)|;", rest, re.I)
        seg = rest[:end.start() if end else len(rest)]
        for c in re.finditer(r",", seg):
            at = m.end() + c.start()
            if sql[sql.rfind("\n", 0, at) + 1:at].strip() and sql[at + 1:sql.find("\n", at) if sql.find("\n", at) != -1 else len(sql)].strip():
                yield m, at


def on_segments(sql):
    lv = levels(sql)
    for m in re.finditer(r"(?<!distinct )\bon\b(?!\s*\()", lv, re.I):
        rest = top_level(sql[m.end():])
        end = re.search(r"\b(?:(?:inner|left|right|full|cross|asof|positional|semi|anti|natural)\s+)?(?:outer\s+)?join\b|\b(?:where|group\s+by|having|qualify|window|order\s+by|limit|union|except|intersect)\b|\)|;", rest, re.I)
        stop = m.end() + (end.start() if end else len(rest))
        while stop > m.end() and sql[stop - 1] in " \t\n":
            stop -= 1
        yield m.start(), m.end(), stop


def needs_as(alias):
    return alias.strip('"').lower() in KW | {"year", "month", "day", "hour", "minute", "second"} if not alias.startswith('"') else False


def alias_as(raw):
    sql = mask(raw)
    for m in re.finditer(r"(?<!distinct )\b(?:from|join)\s+(?:\w+|\"[^\"]*\")(?:\.(?:\w+|\"[^\"]*\"))*(\s+as\s+)(\w+)", sql, re.I):
        if not needs_as(m.group(2)):
            yield m.start(1), m.end(1)
    for _, start, stop, commas, _ in select_lists(sql):
        for b, e in zip([start] + [c + 1 for c in commas], commas + [stop]):
            a = re.search(r"(?<!\s)\s+(as)\s+(\w+|\"[^\"]*\")\s*$", sql[b:e], re.I)
            if a and top_level(sql[b:e])[a.start(1)] != " " and not needs_as(raw[b + a.start(2):b + a.end(2)]):
                yield b + a.start(), b + a.start(2)


def wheres(sql):
    lv = levels(sql)
    for m in re.finditer(r"\bwhere\b", lv, re.I):
        rest = top_level(sql[m.end():])
        end = re.search(CLAUSE_END, rest, re.I)
        stop = m.end() + (end.start() if end else len(rest))
        while stop > m.end() and sql[stop - 1] in " \t\n":
            stop -= 1
        yield m.start(), m.end(), stop


def and_breaks(sql, start, stop):
    breaks, between = [], False
    for t in re.finditer(r"\b(?:between|and)\b", top_level(sql[start:stop]), re.I):
        if t.group().lower() == "between":
            between = True
        elif between:
            between = False
        elif sql[sql.rfind("\n", 0, start + t.start()) + 1:start + t.start()].strip():
            breaks.append(start + t.start())
    return breaks


def indents(raw):
    sql = mask(raw)
    lv = levels(sql)
    out, delta, pos, wants = [], 0, 0, {}
    for i, line in enumerate(raw.split("\n")):
        start, pos = pos, pos + len(line) + 1
        code = sql[start:start + len(line)]
        if not code.strip():
            out.append((i, line, None))
            continue
        lead = len(code) - len(code.lstrip())
        at = start + lead
        base = 0
        word = code.lstrip()
        if word.startswith(")"):
            o = open_paren(sql, at)
            want = wants.get(sql.count("\n", 0, o), base) if o >= 0 else base
        elif re.match(r",?\s*\w+\s+as\s*(?:(?:not\s+)?materialized\s*)?\(", word, re.I):
            want = base
        elif lv[at] != " ":
            if STARTERS.match(word):
                want = base
            elif re.match(r"(?:when|else)\b", word, re.I):
                want = base + 8
            else:
                want = base + 4
        else:
            want = max(0, lead + delta)
            wants[i] = want
            out.append((i, line, want))
            continue
        delta = want - lead
        wants[i] = want
        out.append((i, line, want))
    return out


def grain_block(raw, sql):
    code = re.search(r"\S", sql)
    if not code:
        return None
    head = raw[: code.start()]
    blocks = [b for b in re.split(r"\n\s*\n", head) if b.strip()]
    blocks = [[ln.strip()[2:].strip() for ln in b.split("\n") if ln.strip().startswith("--")] for b in blocks]
    adjacent = not re.search(r"\n\s*\n\s*$", head) and bool(blocks)
    if re.match(r"\s*with\b", sql[code.start():], re.I) and adjacent:
        blocks = blocks[:-1]
    return blocks[0] if blocks else []


def capabilities(dialect):
    p = ACCOUNT / f"{dialect}.json"
    if dialect and p.exists():
        s = json.loads(p.read_text())
        return s["probes"], f"{dialect} {s['version']} (from account/{dialect}.json, pulled {s['pulled']})"
    if dialect in DEFAULT:
        return DEFAULT[dialect], f"{dialect} (no snapshot yet; run dictionary.py {'save' if dialect == 'snowflake' else 'pull'} to check your version)"
    return {}, "no dialect given"


def trailing_commas(sql):
    hits = []
    lines = sql.split("\n")
    offset = 0
    for i, ln in enumerate(lines):
        body = ln.rstrip()
        if body.endswith(","):
            nxt = next((l for l in lines[i + 1:] if l.strip()), "")
            if re.match(r"\s*\w+\s+as\s*(?:(?:not\s+)?materialized\s*)?\(", nxt, re.I) or not re.fullmatch(r"\s*\)\s*,", body):
                hits.append(offset + len(body) - 1)
        offset += len(ln) + 1
    return hits


def joins(sql):
    for m in re.finditer(r"\bjoin\b", sql, re.I):
        before = re.findall(r"\w+", sql[max(0, m.start() - 40):m.start()])
        prev = before[-1].lower() if before else ""
        yield m, prev


def order_in_ctes(sql):
    for name, pos, _, paren in ctes(sql, sql):
        end = close_paren(sql, paren)
        body = sql[paren + 1:end]
        flat = top_level(body)
        o = re.search(r"\border\s+by\b", flat, re.I)
        if o and not re.search(r"\b(limit|offset|fetch)\b|\bdistinct\s+on\b", flat, re.I):
            yield name, paren + 1 + o.start(), paren + 1 + len(body.rstrip())


def check(raw, dialect=None, caps=None):
    sql = strip(raw)
    found = []
    caps = capabilities(dialect)[0] if caps is None else caps

    def add(pos, rule, msg):
        found.append((line_of(sql, pos), rule, msg))

    for key, (pattern, name) in CLAUSE.items():
        if caps.get(key) is False:
            for m in re.finditer(pattern, sql, re.I):
                add(m.start(), "not-on-engine", f"{name} doesn't exist on your {dialect} version")

    for m in re.finditer(r"\bselect\s+(?:distinct\s+)?\*(?!\s*(?:exclude|rename|replace|ilike)\b)", sql, re.I):
        add(m.start(), "select-star", "name the columns" + (", or use * EXCLUDE (...)" if caps.get("star_exclude") is not False else ""))

    grain = grain_block(raw, sql)
    if grain is not None and not any(re.match(r"one row per\b", ln, re.I) for ln in grain):
        found.append((1, "missing-grain", "start the query with its grain: '-- one row per <grain>: <what it answers>' (at the very top, with a blank line after it)"))

    for m in re.finditer(r"\b(?:order|group)\s+by\s+\d+(?:\s*,\s*\d+)*\b", sql, re.I):
        add(m.start(), "ordinal", "name the columns instead of numbering them")

    for name, pos, notes, paren in ctes(raw, sql):
        if len(re.findall(rf"\b{name}\b", sql, re.I)) < 2:
            add(pos, "unused-cte", f"CTE '{name}' is never used")
        if VAGUE.fullmatch(name):
            add(pos, "vague-cte-name", f"'{name}' says nothing about what it holds; name it for one row (e.g. latest_order_per_customer)")
        inline = inline_summary(raw, paren)
        if inline is None and notes:
            add(pos, "summary-place", f"move the summary above '{name}' onto its line, right after the open paren: {name} AS ( -- one row per ...")
        notes = inline or notes
        if not notes:
            add(pos, "missing-cte-summary", f"add a summary right after '{name} AS (': -- one row per <grain>: <why>")
        elif len(notes) > 2:
            add(pos, "long-cte-summary", f"the summary for '{name}' is {len(notes)} lines; keep it to two")
        if notes and not re.match(r"one row per\b", notes[0], re.I):
            add(pos, "summary-shape", f"start the summary for '{name}' with 'one row per <grain>: <why>'")
        for word in sorted({w.group().lower() for n in notes for w in PADDING.finditer(n)}):
            add(pos, "padding", f"cut '{word}' from the summary for '{name}'")

    for name, pos, _ in order_in_ctes(sql):
        add(pos, "order-by-in-cte", f"ORDER BY inside '{name}' does nothing; sort only the final result")

    for m in re.finditer(r"\bselect\s+distinct\b", sql, re.I):
        rest = sql[m.end():]
        stop = re.search(r"\bselect\b", rest, re.I)
        scope = rest[: stop.start()] if stop else rest
        if re.search(r"\bgroup\s+by\b", scope, re.I):
            add(m.start(), "distinct-group-by", "DISTINCT on top of GROUP BY does nothing")

    if not re.search(r"\bqualify\b", sql, re.I):
        for m in re.finditer(r"\brow_number\s*\(\s*\)\s*over\s*\([^)]*\)\s*(?:as\s+)?(\w+)", sql, re.I):
            if not re.search(rf"\b{m.group(1)}\s*=\s*1\b", sql, re.I):
                continue
            if caps.get("qualify") is not False:
                add(m.start(), "use-qualify", f"filter on {m.group(1)} = 1 with QUALIFY instead")
            elif caps.get("distinct_on"):
                add(m.start(), "use-distinct-on", f"keep the {m.group(1)} = 1 row with DISTINCT ON (partition columns) ... ORDER BY instead")

    for m in re.finditer(r"\bunion\b(?!\s+all\b)(?!\s+by\b)", sql, re.I):
        add(m.start(), "union-dedupe", "UNION sorts to remove duplicates; use UNION ALL unless that's the point")

    for m in re.finditer(r"\bcase\s+when\s+([\w.]+)\s+is\s+null\s+then\s+(.+?)\s+else\s+\1\s+end\b", sql, re.I | re.S):
        add(m.start(), "null-case", NULL_FIX.get(dialect, "use COALESCE"))

    if dialect == "duckdb":
        for m in re.finditer(r"\bgroup\s+by\s+all\b", sql, re.I):
            if re.search(r"\bqualify\b", re.split(r"\)|;", sql[m.end():], maxsplit=1)[0], re.I):
                add(m.start(), "not-on-engine", "DuckDB can't combine QUALIFY with GROUP BY ALL; list the GROUP BY columns")

    for m in re.finditer(r"\bgroup\s+by\s+(?!all\b)([^;]+?)(?=\bhaving\b|\border\b|\bqualify\b|\blimit\b|\)|;|$)", sql, re.I | re.S):
        if re.search(r"\b(?:rollup|cube|grouping\s+sets)\b", m.group(1), re.I):
            continue
        then = re.split(r"\)|;", sql[m.end():], maxsplit=1)[0]
        if dialect == "duckdb" and re.search(r"\bqualify\b", then, re.I):
            continue
        if caps.get("group_by_all") is not False:
            add(m.start(), "group-by-all", "use GROUP BY ALL: it groups by every non-aggregate column, so the list can't drift out of sync with SELECT")
        elif m.group(1).count(",") >= 3:
            if caps.get("pk_group_by"):
                add(m.start(), "group-by-key", "long GROUP BY list; if it includes a table's primary key, group by just the key")

    for m in re.finditer(r"\b(?:join|from)\s*(?:lateral\s*)?\(\s*select\b", sql, re.I):
        add(m.start(), "nested-join", "move this subquery into a named CTE (with its summary) and join to that")
    for m in re.finditer(r"\bjoin\s*\(\s*[\w.]+(?:\s+(?:as\s+)?\w+)?\s+(?:\w+\s+)*join\b", sql, re.I):
        add(m.start(), "nested-join", "unnest the parenthesized joins into one flat join chain")

    for m, prev in joins(sql):
        if prev == "right":
            add(m.start(), "right-join", "flip it to a LEFT JOIN so the query reads from the main table outward")
        elif prev not in JOIN_KINDS:
            add(m.start(), "bare-join", "say which join: INNER JOIN or LEFT JOIN")

    for m in re.finditer(r"(?<!distinct )\bfrom\s+[\w.]+(?:\s+(?:as\s+)?(?!(?:%s)\b)\w+)?\s*,\s*(?!lateral\b|table\s*\(|unnest\s*\()[\w.]+" % "|".join(KEYWORDS), sql, re.I):
        add(m.start(), "comma-join", "comma join is a hidden CROSS JOIN; write INNER JOIN … ON, or CROSS JOIN if that's the point")

    for m, _, _, ok in withs(raw):
        if not ok:
            add(m.start(), "clause-own-line", "put WITH on its own line, with the first CTE on the next line")
    for at, _, _, kw in clause_bodies(mask(raw)):
        add(at, "clause-own-line", f"put what follows {kw} on the next line, one step in")
    for m in ons(mask(raw)):
        add(m.start(), "clause-own-line", "start ON on its own line, one step in")
    for m, at in by_lists(mask(raw)):
        add(at, "one-column-per-line", f"one item per line after {' '.join(m.group().split()).upper()}, with leading commas")
    for _, end, stop in on_segments(mask(raw)):
        for b in and_breaks(mask(raw), end, stop):
            add(b, "clause-own-line", "start AND on its own line")
    for at, _ in alias_as(raw):
        add(at, "alias-as", "drop AS before the alias (orders o, SUM(x) revenue); keep it only when the alias is a keyword like year or order")
    for start, end, stop in wheres(mask(raw)):
        if not re.match(r"\s*1\s*=\s*1\b", sql[end:stop]):
            add(start, "where-one-equals-one", "open WHERE with 1=1 and give each condition its own AND line, so any one can be commented out")
        for b in and_breaks(mask(raw), end, stop):
            add(b, "clause-own-line", "start AND on its own line")

    for m in re.finditer(r"\bleft\s+(?:outer\s+)?join\s+([\w.]+)(?:\s+(?:as\s+)?(?!(?:%s)\b)(\w+))?" % "|".join(KEYWORDS), sql, re.I):
        alias = m.group(2) or m.group(1).split(".")[-1]
        scope = top_level(sql[m.end():])
        w = re.search(r"\bwhere\b", scope, re.I)
        if not w:
            continue
        cond = scope[w.end():]
        end = re.search(CLAUSE_END, cond, re.I)
        cond = sql[m.end() + w.end(): m.end() + w.end() + (end.start() if end else len(cond))]
        if re.search(rf"\b{re.escape(alias)}\.\w+\s*(?:=|<>|!=|<=|>=|<|>|\bin\b|\blike\b|\bilike\b|\bbetween\b)", cond, re.I):
            add(m.start(), "left-join-where", f"WHERE filters on '{alias}' after a LEFT JOIN, which makes it an inner join; move the filter into ON, or use INNER JOIN on purpose")

    for m in re.finditer(r"\bnot\s+in\s*\(\s*select\b", sql, re.I):
        anti = "ANTI JOIN t ON ..." if dialect == "duckdb" else "LEFT JOIN t ON ... with WHERE t.key IS NULL"
        add(m.start(), "not-in-subquery", f"NOT IN (subquery) returns no rows if the subquery has one NULL; use an anti-join: {anti}")

    for m in re.finditer(r"\b(?:where|on|when|and|or|having)\s+[\w.()]+\s*(?:=|<>|!=)\s*null\b", sql, re.I):
        add(m.start(), "null-compare", "= NULL / <> NULL is never true; use IS NULL / IS NOT NULL")

    for m in re.finditer(r"\bnot\s+in\s*\([^()]*\bnull\b[^()]*\)", sql, re.I):
        add(m.start(), "null-compare", "NOT IN (..., NULL) is never true, so it returns no rows; drop the NULL, and add OR ... IS NULL if NULLs should count")

    for m in re.finditer(r"(?<![\w.])([\w.]+)\s+between\b", sql, re.I):
        if TIME_COL.fullmatch(m.group(1)):
            add(m.start(), "between-timestamp", f"BETWEEN includes the end instant; on '{m.group(1)}' use >= start AND < the day after")

    col = r"(?<![\w.])([\w.]*(?:_at|_ts|_time|timestamp|datetime))\b"
    for m in re.finditer(col + r"\s*(<=|=)\s*('[^']*'|current_date\b)", sql, re.I):
        lit = raw[m.start(3):m.end(3)]
        if m.group(2) == "<=" and (DATE_ONLY.fullmatch(lit) or END_OF_DAY.fullmatch(lit)):
            add(m.start(), "timestamp-le-date", f"{m.group(1)} <= {lit} stops at that instant and drops the rest of the day; use < the next day")
        elif m.group(2) == "=" and (DATE_ONLY.fullmatch(lit) or lit.lower() == "current_date"):
            add(m.start(), "timestamp-eq-date", f"{m.group(1)} = {lit} matches only midnight; use >= that day AND < the next")

    if re.search(r"\b(?:extract\s*\(\s*week\b|date_part\s*\(\s*'week')", sql, re.I) or re.search(r"date_part\s*\(\s*'week'", raw, re.I):
        for m in re.finditer(r"\bextract\s*\(\s*year\b|\bdate_part\s*\(\s*'year'|\byear\s*\(", raw, re.I):
            add(m.start(), "week-year-mismatch", "week numbers are ISO weeks; pair them with isoyear, not year (2025-12-29 is week 1 of 2026)")

    for m in re.finditer(col + r"\s*::\s*date\b|\bdate_trunc\s*\(\s*'\s*'\s*,\s*" + col + r"\s*\)|\b(?:date|to_date)\s*\(\s*" + col + r"\s*\)|\bcast\s*\(\s*" + col + r"\s+as\s+date\s*\)", sql, re.I):
        name = next(g for g in m.groups() if g)
        add(m.start(), "day-bucket-no-tz", f"days for '{name}' follow the session's time zone; convert first, e.g. ({name} at time zone 'America/New_York')::date")

    for m in re.finditer(r"\b(?:now\s*\(\s*\)|current_date|current_timestamp|getdate\s*\(\s*\)|today\s*\(\s*\))", sql, re.I):
        add(m.start(), "relative-date", "results change with the day it runs; fine for a live dashboard, but pin the date for a report")

    for m in re.finditer(r"\b(?:from|join)\s+([\w.]+)\s+(?:as\s+)?(\w+)\b", sql, re.I):
        table, alias = m.group(1).split(".")[-1], m.group(2)
        if alias.lower() in KEYWORDS or not VAGUE_ALIAS.fullmatch(alias):
            continue
        if len(alias) == 1 and table[:1].lower() == alias.lower():
            continue
        add(m.start(2), "vague-alias", f"alias '{alias}' doesn't say which table it is; use one tied to '{table}'")

    if dialect == "postgres":
        for w in re.finditer(r"\bwhere\b", sql, re.I):
            cond = sql[w.end():]
            end = re.search(CLAUSE_END, top_level(cond), re.I)
            cond_end = w.end() + (end.start() if end else len(cond))
            for m in re.finditer(r"\b(?:date|date_trunc|lower|upper|to_char|extract)\s*\([^)]*\)\s*(?:=|<>|<=|>=|<|>|\bin\b|\bbetween\b)|[\w.]+::\w+\s*(?:=|<|>)", sql[w.end():cond_end], re.I):
                add(w.end() + m.start(), "function-on-filter", "a function on the filtered column stops Postgres from using its index; compare the bare column to a range")

    layout = mask(raw)
    hits = case_hits(layout)
    if hits:
        add(hits[0][0], "keyword-case", f"{len(hits)} keyword(s) or function name(s) aren't UPPERCASE")
    for pos, _ in clause_hits(layout):
        add(pos, "clause-own-line", f"start {layout[pos:pos + 12].split()[0].upper()} on its own line")
    for m, start, stop, commas, _ in select_lists(layout):
        bounds = [start] + [c + 1 for c in commas]
        for b, e in zip(bounds, commas + [stop]):
            col = layout[b:e].strip()
            if not col or re.fullmatch(r"(?:[\w.]+\.)?\*(?:\s+(?:exclude|replace|rename)\s*\(.*\))?|(?:\w+|\"[^\"]*\")(?:\.(?:\w+|\"[^\"]*\"))*", col, re.I | re.S):
                continue
            implicit = re.search(r"[)}\w'\"]\s+(\w+|\"[^\"]*\")\s*$", col)
            if not re.search(r"\bas\s+(?:\w+|\"[^\"]*\")\s*$", col, re.I) and not (implicit and implicit.group(1).lower() not in KW):
                at = b + len(layout[b:e]) - len(layout[b:e].lstrip())
                add(at, "unnamed-expression", f"name this column: {' '.join(col.split())[:40]} <name>")
        if not commas:
            continue
        mid = [c for c in commas if layout[layout.rfind("\n", 0, c) + 1:c].strip() and layout[c + 1:layout.find("\n", c) if layout.find("\n", c) != -1 else stop].strip()]
        first_inline = "\n" not in layout[start:start + len(layout[start:stop]) - len(layout[start:stop].lstrip())]
        if mid or first_inline:
            add(m.start(), "one-column-per-line", "put SELECT on its own line and each column on its own line")
    bad = [i + 1 for i, line, want in indents(raw) if want is not None and ("\t" in line[: len(line) - len(line.lstrip())] or len(line) - len(line.lstrip()) != want)]
    if bad:
        found.append((bad[0], "indent", f"{len(bad)} line(s) are off the 4-space layout (clauses at the margin, columns one step in)"))

    trailing = trailing_commas(sql)
    if trailing:
        add(trailing[0], "trailing-comma", f"{len(trailing)} line(s) end with a comma; lead with it instead (', column')")

    if dialect == "duckdb":
        for m in re.finditer(r"\blist_\w+\s*\([^;]*?,\s*\(?\s*\w+(?:\s*,\s*\w+)*\s*\)?\s*->(?!>)", sql, re.I):
            add(m.start(), "old-lambda", "x -> ... is off in DuckDB 2.0; write lambda x : ...")

    return sorted(set(found))


TOKEN = re.compile(r"--[^\n]*|/\*.*?\*/|'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|\d+(?:\.\d+)?|\w+|::|<=|>=|<>|!=|\|\||->>|->|=>|\S", re.S)


def tokens(sql):
    out = []
    for t in TOKEN.findall(sql):
        if t.startswith("--") or t.startswith("/*"):
            continue
        out.append(t if t[0] in "'\"" else t.lower())
    return out


def fix(raw):
    applied = []

    def keep(old, new, label, n):
        if tokens(new) != tokens(old):
            applied.append(f"refused: {label} (it would have changed the query, not just its layout)")
            return old
        if n:
            applied.append(f"{label}: {n}")
        return new

    def edit(raw, spans, label, n=None):
        new = raw
        for start, end, text in sorted(spans, reverse=True):
            new = new[:start] + text + new[end:]
        return keep(raw, new, label, len(spans) if n is None else n) if spans else raw

    sql = mask(raw)
    spans = []
    for pos, base in clause_hits(sql):
        spans.append((back(raw, pos), pos, "\n" + base))
    raw = edit(raw, spans, "clauses moved to their own lines")

    spans = []
    for m, name, line_start, ok in withs(raw):
        if ok or raw[line_start:m.start()].strip():
            continue
        ind = raw[line_start:m.start()]
        above = raw[:line_start].split("\n")[:-1]
        notes = []
        while above and above[-1].strip().startswith("--"):
            notes.insert(0, above.pop().strip())
        start = len("\n".join(above)) + (1 if above else 0) if notes else line_start
        notes += [ln.strip() for ln in raw[m.end():name].split("\n") if ln.strip().startswith("--")]
        word = " ".join(raw[m.start():m.end()].split()).upper()
        spans.append((start, name, ind + word + "\n" + "".join(ind + n + "\n" for n in notes) + ind))
    raw = edit(raw, spans, "WITH on its own line")

    sql = mask(raw)
    spans = []
    for start, end, stop in wheres(sql):
        cond = end + len(raw[end:stop]) - len(raw[end:stop].lstrip())
        if cond >= stop:
            continue
        ind = indent_of(sql, start) + "    "
        breaks = []
        for b in and_breaks(sql, end, stop):
            breaks.append((back(raw, b), b, "\n" + ind))
        spans += breaks
    raw = edit(raw, spans, "one AND per line in WHERE")

    sql = mask(raw)
    spans = []
    for at, end, content, _ in clause_bodies(sql):
        spans.append((end, content, "\n" + indent_of(sql, at) + "    "))
    for m in ons(sql):
        ls = sql.rfind("\n", 0, m.start()) + 1
        spans.append((back(raw, m.start()), m.start(), "\n" + indent_of(sql, ls) + ("" if re.match(r"\s*(?:\w+\s+)*join\b", sql[ls:], re.I) is None else "    ")))
    raw = edit(raw, spans, "clause contents on the next line")

    sql = mask(raw)
    spans = []
    for start, end, stop in on_segments(sql):
        ind = indent_of(sql, start)
        for b in and_breaks(sql, end, stop):
            spans.append((back(raw, b), b, "\n" + ind))
    raw = edit(raw, spans, "one AND per line in ON")

    sql = mask(raw)
    spans = []
    for m, at in by_lists(sql):
        ind = indent_of(sql, m.start()) + "    "
        e = at + 1
        while e < len(raw) and raw[e] in " \t":
            e += 1
        spans.append((back(raw, at), e, "\n" + ind + ", "))
    raw = edit(raw, spans, "one GROUP BY / ORDER BY item per line")

    sql = mask(raw)
    spans = []
    for m, start, stop, commas, term in select_lists(sql):
        if not commas or term not in ("from", "union", "except", "intersect", "into") or has_comment(raw, m.start(), stop):
            continue
        base = indent_of(sql, m.start())
        bounds = [start] + [c + 1 for c in commas]
        ends = commas + [stop]
        cols = [raw[b:e].strip() for b, e in zip(bounds, ends)]
        body = raw[m.start():start].rstrip() + "\n" + base + "    " + cols[0]
        body += "".join("\n" + base + "    , " + c for c in cols[1:])
        new = body + "\n" + base
        stop_ws = stop
        while stop_ws < len(raw) and raw[stop_ws] in " \t\n":
            stop_ws += 1
        if raw[m.start():stop_ws] != new:
            spans.append((m.start(), stop_ws, new))
    raw = edit(raw, spans, "one column per line")

    sql = strip(raw)
    hits = trailing_commas(sql)
    if hits:
        spans = []
        for pos in hits:
            nxt = pos + 1
            while True:
                eol = raw.find("\n", nxt)
                line = raw[eol + 1: raw.find("\n", eol + 1) if raw.find("\n", eol + 1) != -1 else len(raw)]
                if eol == -1:
                    break
                nxt = eol + 1
                if line.strip() and not line.strip().startswith("--"):
                    indent = len(line) - len(line.lstrip())
                    spans.append((nxt + indent, nxt + indent, ", "))
                    break
            spans.append((pos, pos + 1, ""))
        raw = edit(raw, spans, "commas moved to the front", len(hits))
        raw = re.sub(r"[ \t]+\n", "\n", raw)

    sql = mask(raw)
    hits = case_hits(sql)
    raw = edit(raw, [(s, e, raw[s:e].upper()) for s, e in hits], "UPPERCASE keywords")

    lines, moved = [], 0
    for i, line, want in indents(raw):
        if want is not None and len(line) - len(line.lstrip()) != want or "\t" in line[: len(line) - len(line.lstrip())]:
            moved += 1
            line = " " * want + line.lstrip()
        lines.append(line)
    if moved:
        raw = keep(raw, "\n".join(lines), "re-indented", moved)
    return raw, applied


USAGE = """usage: check.py [query.sql] [--dialect duckdb|postgres|snowflake] [--fix]
  query.sql   the file to check; leave it off (or pass -) to pipe the query in
  --dialect   check against that engine, using account/<engine>.json if it exists
  --fix       apply the layout fixes; the original is kept as query.sql.orig"""


TIME_LIMIT = 30
MAX_CHARS = 100_000


SAVED = []


def too_slow(*_):
    after = f"The layout fixes were already saved (original in {SAVED[0]}.orig); the findings weren't listed." if SAVED else "Nothing was changed."
    print(f"Stopped after {TIME_LIMIT} seconds: this input is too large or too unusual for the check. {after}")
    sys.exit(2)


def main():
    args = sys.argv[1:]
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, too_slow)
        signal.alarm(TIME_LIMIT)
    if "-h" in args or "--help" in args or (not args and sys.stdin.isatty()):
        print(USAGE)
        sys.exit(0)
    dialect, do_fix = None, "--fix" in args
    if do_fix:
        args.remove("--fix")
    if "--dialect" in args:
        i = args.index("--dialect")
        dialect = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
        if dialect not in DEFAULT:
            print(f"Unknown dialect '{dialect}'. Use one of: {', '.join(DEFAULT)}, or leave --dialect off for standard SQL.")
            sys.exit(2)
    unknown = [a for a in args if a.startswith("--")]
    if unknown:
        print(f"Unknown option {unknown[0]}.\n{USAGE}")
        sys.exit(2)
    path = args[0] if args and args[0] != "-" else None
    if path and not pathlib.Path(path).is_file():
        print(f"No file at {path}. Pass the path to a .sql file, or pipe the query in.")
        sys.exit(2)
    raw = open(path).read() if path else sys.stdin.read()
    if len(raw) > MAX_CHARS:
        print(f"{path or 'The query'} is {len(raw):,} characters; the check takes up to {MAX_CHARS:,}. Split it and check the parts.")
        sys.exit(2)
    caps, source = capabilities(dialect)
    if do_fix:
        fixed, applied = fix(raw)
        for r in [a for a in applied if a.startswith("refused")]:
            print(f"BUG in check.py, {r}; skipped that step. Please report it.", file=sys.stderr)
        applied = [a for a in applied if not a.startswith("refused")]
        if path and applied:
            orig = pathlib.Path(path + ".orig")
            kept = orig.exists()
            if not kept:
                orig.write_text(raw)
            pathlib.Path(path).write_text(fixed)
            SAVED.append(path)
            print(f"fixed {path} ({'earlier original kept' if kept else 'original saved'} as {path}.orig): " + "; ".join(applied))
        elif not path:
            sys.stdout.write(fixed)
            print("\n-- fixed: " + ("; ".join(applied) or "nothing"), file=sys.stderr)
            return
        else:
            print("nothing to fix automatically")
        raw = fixed
    print(f"checking against {source}")
    found = check(raw, dialect, caps)
    for line, rule, msg in found:
        tag = "  [--fix]" if rule in FIXABLE and not do_fix else ""
        print(f"{path or 'stdin'}:{line}  {rule}  {msg}{tag}")
    print(f"{len(found)} finding(s)" + (" left for judgment" if do_fix else ""))
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
