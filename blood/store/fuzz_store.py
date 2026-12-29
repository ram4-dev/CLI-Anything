"""Differential fuzz of the store layers against CPython: sqlite3, zipfile, PyYAML safe_load/safe_dump, and tomlkit.
Run it through tools/py.sh --with store/requirements.txt, or directly and it re-runs itself there."""
import os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
from py_iso import ensure
ensure(pathlib.Path(__file__).with_name("requirements.txt"))
import datetime
import json
import math
import random
import shutil
import sqlite3
import struct
import subprocess
import tempfile
import zipfile

import tomlkit
import yaml

binary = sys.argv[1]
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
N = int(sys.argv[3]) if len(sys.argv) > 3 else 120
R = random.Random(SEED)

tmp = tempfile.mkdtemp(prefix="store-fuzz-")
requests = []


def add(req, check):
    requests.append((req, check))


# ── YAML value encoding shared with fuzzcheck.blood ─────────────────────────


def fbits(x):
    if math.isnan(x):
        return "nan"
    return f"{struct.unpack('>Q', struct.pack('>d', x))[0]:016x}"


def encode_py(v):
    if v is None:
        return {"t": "null"}
    if isinstance(v, bool):
        return {"t": "bool", "v": v}
    if isinstance(v, int):
        return {"t": "int", "v": str(v)}
    if isinstance(v, float):
        return {"t": "float", "v": fbits(v)}
    if isinstance(v, str):
        return {"t": "str", "v": v}
    if isinstance(v, datetime.datetime):
        return {"t": "datetime", "v": v.isoformat(" ")}
    if isinstance(v, datetime.date):
        return {"t": "date", "v": v.isoformat()}
    if isinstance(v, list):
        return {"t": "list", "v": [encode_py(x) for x in v]}
    if isinstance(v, dict):
        return {"t": "map", "v": [[encode_py(k), encode_py(val)] for k, val in v.items()]}
    raise TypeError(f"cannot encode {type(v)}")


YAML_CHARS = (
    "abcdeXYZ 0123-_:?#,[]{}&*!|>'\"\\@`%"
    "ñáéíóúü🗺\t\n"
    "\x01\x7f\u0085\u2028\u00a0\ufeff"
)
YAML_WORDS = [
    "hello", "true", "yes", "no", "on", "off", "null", "~", "123", "1.5", ".inf",
    "2024-01-02", "", "a b", "a: b", "a#b", "- x", " lead", "trail ", "line1\nline2",
    "line1\nline2\n", "ñandú 🗺", "quote's", 'double"q', "back\\slash", "tab\there",
    "[[[", "x:y", "- - -",
]


def ystr():
    k = R.randrange(5)
    if k == 0:
        return R.choice(YAML_WORDS)
    if k == 1:
        return "word " * R.randint(1, 28)
    if k == 2:
        return "".join(R.choice(YAML_CHARS) for _ in range(R.randrange(0, 12)))
    if k == 3:
        return R.choice(["ñandú", "🗺️ mapa", "é", "中文", "a\u2028b", "a\u00a0b"])
    return "".join(R.choice("abcñ 🗺\n\t'\"\\:#-") for _ in range(R.randrange(0, 10)))


YAML_INTS = [0, 1, -1, 42, -10**6, 2**63 - 1, -(2**63), 2**63, -(2**63) - 1, 10**25, -10**25,
             2**53 - 1, 2**53, 2**53 + 1, 2**53 + 2, -(2**53), -(2**53) - 1, -(2**53) + 1]


def yfloat():
    return R.choice([
        0.0, -0.0, 1.0, -1.0, 3.0, -5.5, 3.14159, 1e20, -1e20, 1e25, -1e25, 1e-7, -2.5e-8, 123456.789,
        float(2**53), float(2**53 + 2), float(-(2**53)), float(2**53 - 2), float(2**63), float(-(2**63)),
        float(2**64), -float(2**64), float(2**53 + 4), 9007199254740992.0,
        float("inf"), float("-inf"), float("nan"),
    ])


def yint():
    return R.choice(YAML_INTS)


def yval(depth=3):
    choices = ["null", "bool", "int", "float", "str", "date", "datetime"]
    if depth > 0:
        choices += ["list", "map"]
    k = R.choice(choices)
    if k == "null":
        return None
    if k == "bool":
        return R.choice([True, False])
    if k == "int":
        return yint()
    if k == "float":
        return yfloat()
    if k == "str":
        return ystr()
    if k == "date":
        return datetime.date(R.randint(1, 9999), R.randint(1, 12), R.randint(1, 28))
    if k == "datetime":
        micro = R.choice([0, 1, 123000, 999999])
        if R.random() < 0.4:
            return datetime.datetime(R.randint(1, 9999), R.randint(1, 12), R.randint(1, 28), R.randint(0, 23), R.randint(0, 59), R.randint(0, 59), micro)
        if R.random() < 0.5:
            tz = datetime.timezone.utc
        else:
            mins = R.randint(-14 * 60, 14 * 60)
            tz = datetime.timezone(datetime.timedelta(minutes=mins))
        return datetime.datetime(R.randint(1, 9999), R.randint(1, 12), R.randint(1, 28), R.randint(0, 23), R.randint(0, 59), R.randint(0, 59), micro, tzinfo=tz)
    if k == "list":
        return [yval(depth - 1) for _ in range(R.randrange(0, 4))]
    d = {}
    for _ in range(R.randrange(0, 4)):
        key = ykey() if R.random() < 0.35 else ystr()
        try:
            if key in d:
                continue
            d[key] = yval(depth - 1)
        except TypeError:
            continue
    return d


def ykey():
    """Mapping keys of any type PyYAML writes, including types that don't compare with each other."""
    k = R.choice(["str", "int", "float", "bool", "null", "date", "datetime"])
    if k == "str":
        return ystr()
    if k == "int":
        return yint()
    if k == "float":
        return yfloat()
    if k == "bool":
        return R.choice([True, False])
    if k == "null":
        return None
    if k == "date":
        return datetime.date(R.randint(1, 9999), R.randint(1, 12), R.randint(1, 28))
    return datetime.datetime(R.randint(1, 9999), R.randint(1, 12), R.randint(1, 28), R.randint(0, 23), R.randint(0, 59), R.randint(0, 59))


def add_yaml_cases():
    for idx in range(N):
        v = yval()
        allow_unicode = R.choice([True, False])
        sort_keys = R.choice([True, False])
        width = R.choice([80, 80, 80, 40])
        opts = {"sort_keys": sort_keys, "allow_unicode": allow_unicode, "width": width}
        try:
            expected_dump = yaml.safe_dump(v, allow_unicode=allow_unicode, sort_keys=sort_keys, default_flow_style=False, width=width)
        except Exception:
            expected_dump = None
        if expected_dump is not None:
            def check_dump(got, expected=expected_dump, idx=idx):
                if "error" in got:
                    return f"yaml_dump {idx}: unexpected error {got['error']}"
                if got.get("text") != expected:
                    return f"yaml_dump {idx}: py={expected!r} blood={got.get('text')!r} value={v!r}"[:1800]
                return None
            add({"op": "yaml_dump", "value": encode_py(v), "opts": opts}, check_dump)

        text = expected_dump if expected_dump is not None and R.random() < 0.7 else yaml.safe_dump(
            v,
            allow_unicode=R.choice([True, False]),
            sort_keys=R.choice([True, False]),
            default_flow_style=False,
        )
        loaded = yaml.safe_load(text)
        expected_loaded = encode_py(loaded)
        def check_load(got, expected=expected_loaded, idx=idx, text=text):
            if "error" in got:
                return f"yaml_load {idx}: unexpected error {got['error']} for {text!r}"
            if got != expected:
                return f"yaml_load {idx}: py={expected!r} blood={got!r} text={text!r}"[:1800]
            return None
        add({"op": "yaml_load", "text": text}, check_load)

    raw = [
        "a: yes\n", "a: NO\n", "a: On\n", "a: true\n", "a: null\n", "a: ~\n", "a:\n",
        "a: 0b1010\n", "a: 0x1F\n", "a: 012\n", "a: 1_000\n", "a: 1:20\n", "a: 1:20.5\n",
        "a: 08\n", "a: .5\n", "a: 1.\n", "a: 1.5e+3\n", "a: .Inf\n", "a: -.inf\n", "a: .NaN\n",
        "a: 2024-1-2\n", "a: 2024-01-02T03:04:05.123456789Z\n", "a: 2024-01-02 03:04:05 -5\n",
        "a: 'yes'\n", "a: \"123\"\n", "a: !!str 123\n", "a: !!int '12'\n", "a: !!float '1.5'\n",
        "a: !!bool yes\n", "a: &x [1, 2]\nb: *x\n", "a: 1\na: 2\nb: 3\n",
        "a: |\n  hi\n  there\n", "{a: 1, b: [2, 3]}\n", "a: 'it''s'\n",
        "a: \"tab\\there\"\n", "a: [1, {b: 2, c: [3]}]\n", "a: 🗺\n",
        "- - '" + chr(0x2028) + "  |'\n", "k: ['" + chr(0x2028) + "  |']\n",
        "? '" + chr(0x2028) + "  |'\n: 1\n", "k:\n  - '" + chr(0x2028) + "  |'\n",
        "k: 1.0e+31_000\n", "k: 1.0e+3_0\n", "k: 1.0e+31000\n",
        "9007199254740993: a\n9007199254740992: b\n", "9007199254740993: a\n9007199254740992.0: b\n",
        "-0.0: a\n0: b\n", "1: a\n1.0: b\ntrue: c\n",
        "100000000000000000000: a\n1.0e+20: b\n", "100000000000000000000: a\n1.0e+25: b\n",
        "=: 1\n", "? =\n: 2\n", "x:\n  =: 1\n", "- {= : 1}\n", "!!value y: 1\n",
        "a: &x 1\nb: *x\n",
    ]
    for idx, text in enumerate(raw):
        expected = encode_py(yaml.safe_load(text))
        def check_raw(got, expected=expected, idx=idx, text=text):
            if "error" in got:
                return f"yaml_raw {idx}: unexpected error {got['error']} for {text!r}"
            if got != expected:
                return f"yaml_raw {idx}: py={expected!r} blood={got!r} text={text!r}"
            return None
        add({"op": "yaml_load", "text": text}, check_raw)

    bad = ["a: [1, 2\n", "a: *nope\n", "a: !unknown 1\n", "a: 2024-13-40\n", "- a\n b: c\n", "a: 1\n---\nb: 2\n", "a: =\n", "a: &x 1\nb: &x 2\n", "- &x 1\n- &x 2\n"]
    for idx, text in enumerate(bad):
        python_fails = False
        try:
            yaml.safe_load(text)
        except Exception:
            python_fails = True
        assert python_fails
        def check_bad(got, idx=idx, text=text):
            if "error" not in got:
                return f"yaml_bad {idx}: expected error for {text!r}, got {got!r}"
            return None
        add({"op": "yaml_load", "text": text}, check_bad)


# ── SQLite ──────────────────────────────────────────────────────────────────

SQLITE_SCHEMA = "CREATE TABLE t(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, n REAL, k TEXT CHECK(k != 'x'))"
SQLITE_EXTRA_SCHEMA = [
    "CREATE TABLE s(id TEXT PRIMARY KEY, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1)",
    "CREATE TABLE u(id TEXT PRIMARY KEY, email TEXT UNIQUE, username TEXT UNIQUE)",
    "CREATE TABLE c(a TEXT, b TEXT, UNIQUE(a,b))",
    "CREATE TABLE e(id INTEGER PRIMARY KEY, code TEXT UNIQUE DEFAULT 'same')",
]
SQLITE_NAMES = ["a", "b", "ñandú 🗺", "", "ç"]


def gen_constraint_ops():
    """Bound-parameter DML on tables with NOT NULL + DEFAULT, several UNIQUEs, composite UNIQUE,
    a UNIQUE DEFAULT and UPSERTs, so constraint error messages are compared with CPython's."""
    ops = []
    for _ in range(R.randint(3, 7)):
        c = R.random()
        ids = ["p", "q", "r"]
        names = [None, "n1", "n2"]
        emails = ["e1", "e2", "e3", None]
        users = ["u1", "u2", "u3", None]
        if c < 0.14:
            ops.append({"kind": "sql", "sql": "INSERT INTO s(id,name) VALUES(?,?)", "params": [R.choice(ids), R.choice(names)]})
        elif c < 0.24:
            ops.append({"kind": "sql", "sql": "INSERT INTO s(id,name,enabled) VALUES(?,?,?)",
                        "params": [R.choice(ids), R.choice(names), R.choice([None, 0, 1])]})
        elif c < 0.33:
            ops.append({"kind": "sql", "sql": "INSERT INTO s(id,name) VALUES(?2,?1)", "params": [R.choice(names), R.choice(ids)]})
        elif c < 0.42:
            ops.append({"kind": "sql", "sql": "UPDATE s SET name = ?, enabled = ? WHERE id = ?",
                        "params": [R.choice(names), R.choice([None, 0, 1]), R.choice(ids)]})
        elif c < 0.55:
            ops.append({"kind": "sql", "sql": "INSERT INTO u(id,email,username) VALUES(?,?,?)",
                        "params": [R.choice(ids), R.choice(emails), R.choice(users)]})
        elif c < 0.64:
            ops.append({"kind": "sql", "sql": "UPDATE u SET email = ?, username = ? WHERE id = ?",
                        "params": [R.choice(emails), R.choice(users), R.choice(ids)]})
        elif c < 0.72:
            ops.append({"kind": "sql", "sql": "INSERT INTO u(id,email,username) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET email = excluded.email",
                        "params": [R.choice(ids), R.choice(emails), R.choice(users)]})
        elif c < 0.79:
            ops.append({"kind": "sql", "sql": "INSERT INTO u(id,email,username) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET username = ?",
                        "params": [R.choice(ids), R.choice(emails), R.choice(users), R.choice(users)]})
        elif c < 0.87:
            ops.append({"kind": "sql", "sql": "INSERT INTO c(a,b) VALUES(?,?)",
                        "params": [R.choice([None, "x", "y"]), R.choice([None, "x", "y"])]})
        elif c < 0.93:
            ops.append({"kind": "sql", "sql": "INSERT INTO e(id) VALUES(?)", "params": [R.randint(1, 3)]})
        else:
            ops.append({"kind": "sql", "sql": "INSERT INTO e(id,code) VALUES(?,?)",
                        "params": [R.randint(1, 3), R.choice([None, "same", "other"])]})
    return ops


def gen_sqlite_ops(include_unique_repro=True):
    ops = [{"kind": "sql", "sql": SQLITE_SCHEMA, "params": []}]
    for stmt in SQLITE_EXTRA_SCHEMA:
        ops.append({"kind": "sql", "sql": stmt, "params": []})
    if include_unique_repro:
        # Leave a UNIQUE column at its own value while another collides: the error must name the
        # column that actually conflicts (issue #91). Half the cases leave table u empty.
        ops.extend([
            {"kind": "sql", "sql": "INSERT INTO u(id,email,username) VALUES(?,?,?)", "params": ["a", "e1", "u1"]},
            {"kind": "sql", "sql": "INSERT INTO u(id,email,username) VALUES(?,?,?)", "params": ["p", "e5", "u3"]},
            {"kind": "sql", "sql": "UPDATE u SET email = ?, username = ? WHERE id = ?", "params": ["e1", "u3", "p"]},
            {"kind": "sql", "sql": "INSERT INTO u(id,email,username) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET email = excluded.email, username = excluded.username", "params": ["p", "e5", "u1"]},
            {"kind": "sql", "sql": "INSERT INTO u(id,email,username) VALUES(?,?,?) ON CONFLICT DO UPDATE SET email = excluded.email, username = excluded.username", "params": ["q", "e1", "u3"]},
        ])
    ops.extend(gen_constraint_ops())
    bad = [
        ("SELECT * FROM nope", []),
        ("SELECT nope FROM t", []),
        ("SELECT t.nope FROM t", []),
        ("SELEC 1", []),
        ("SELECT", []),
        ("INSERT INTO t(bad) VALUES(1)", []),
        ("UPDATE t SET bad = 1", []),
        ("INSERT INTO t(name) VALUES(?)", []),
        ("SELECT ?", []),
        ("SELECT 1", [2]),
        ("INSERT INTO t(name) VALUES(?)", [[1]]),
        ("SELECT ?", [{"a": 1}]),
        ("SELECT ?", [10**25]),
    ]
    for _ in range(R.randint(4, 15)):
        c = R.random()
        if c < 0.28:
            ops.append({"kind": "sql", "sql": "INSERT INTO t(name, n, k) VALUES(?, ?, ?)",
                        "params": [R.choice(SQLITE_NAMES), R.choice([None, 0, 1.5, -2.25, 3]), R.choice([None, "ok", "z", "x"])]})
        elif c < 0.38:
            ops.append({"kind": "sql", "sql": "UPDATE t SET n = ? WHERE id = ?",
                        "params": [R.choice([None, 4.5, -1.25]), R.randint(1, 4)]})
        elif c < 0.45:
            ops.append({"kind": "sql", "sql": "UPDATE t SET name = ? WHERE id = ?",
                        "params": [R.choice(SQLITE_NAMES), R.randint(1, 4)]})
        elif c < 0.53:
            ops.append({"kind": "sql", "sql": "DELETE FROM t WHERE id = ?", "params": [R.randint(1, 5)]})
        elif c < 0.72:
            q = R.choice([
                ("SELECT id, name, n, k FROM t ORDER BY id", []),
                ("SELECT name FROM t WHERE id = ?", [R.randint(1, 5)]),
                ("SELECT COUNT(*) AS c FROM t", []),
                ("SELECT name AS label, n FROM t WHERE name = ?", [R.choice(SQLITE_NAMES)]),
                ("SELECT * FROM t ORDER BY name", []),
            ])
            ops.append({"kind": "sql", "sql": q[0], "params": q[1]})
        elif c < 0.85:
            q = R.choice(bad)
            ops.append({"kind": "sql", "sql": q[0], "params": q[1]})
        elif c < 0.94:
            ops.append({"kind": R.choice(["commit", "rollback", "begin"])})
        else:
            ops.append({"kind": "sql", "sql": R.choice([
                "INSERT INTO t(name) VALUES(NULL)",
                "INSERT INTO t(name, k) VALUES('b', 'x')",
                "INSERT INTO t(name) VALUES('a')",
                "DROP TABLE nope",
                "CREATE TABLE t(id INT)",
            ]), "params": []})
    return ops


def gen_sqlite_ro_ops():
    """Ops for a database opened read-only: reads work, valid writes fail as readonly."""
    ops = [{"kind": "sql", "sql": "SELECT id, name FROM t ORDER BY id", "params": []}]
    for _ in range(R.randint(3, 9)):
        c = R.random()
        if c < 0.35:
            q = R.choice([
                ("SELECT id, name, n, k FROM t ORDER BY id", []),
                ("SELECT name FROM t WHERE id = ?", [R.randint(1, 5)]),
                ("SELECT COUNT(*) AS c FROM t", []),
                ("SELECT name AS label, n FROM t WHERE name = ?", [R.choice(SQLITE_NAMES)]),
            ])
            ops.append({"kind": "sql", "sql": q[0], "params": q[1]})
        elif c < 0.55:
            ops.append({"kind": "sql", "sql": "INSERT INTO t(name, n, k) VALUES(?, ?, ?)",
                        "params": [R.choice(SQLITE_NAMES), R.choice([None, 0, 1.5]), R.choice([None, "ok"])]})
        elif c < 0.68:
            ops.append({"kind": "sql", "sql": "UPDATE t SET n = ? WHERE id = ?", "params": [1.5, R.randint(1, 4)]})
        elif c < 0.76:
            ops.append({"kind": "sql", "sql": "DELETE FROM t WHERE id = ?", "params": [R.randint(1, 5)]})
        elif c < 0.84:
            ops.append({"kind": "sql", "sql": R.choice(["CREATE INDEX ix ON t(name)", "DROP TABLE t", "PRAGMA user_version = 7"]), "params": []})
        elif c < 0.92:
            ops.append({"kind": R.choice(["commit", "rollback"]), "sql": "", "params": []})
        else:
            ops.append({"kind": "begin"})
    return ops


def run_py_sqlite(path, ops, ro=False):
    # CPython's statement cache reuses a failed cached statement's error; disable it.
    if ro:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, cached_statements=0)
    else:
        conn = sqlite3.connect(path, cached_statements=0)
    conn.row_factory = sqlite3.Row
    out = []
    for op in ops:
        kind = op["kind"]
        if kind == "commit":
            conn.commit()
            out.append(({"ok": True}, False))
            continue
        if kind == "rollback":
            conn.rollback()
            out.append(({"ok": True}, False))
            continue
        if kind == "begin":
            try:
                conn.execute("BEGIN")
                out.append(({"ok": True}, False))
            except Exception as e:
                out.append(({"error": [type(e).__name__, str(e)]}, False))
            continue
        sql = op["sql"]
        params = op["params"]
        try:
            cur = conn.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
            res = {"rows": rows, "changes": cur.rowcount, "last": cur.lastrowid}
            out.append((res, sql.lstrip().upper().startswith(("INSERT", "REPLACE"))))
        except Exception as e:
            out.append(({"error": [type(e).__name__, str(e)]}, False))
    conn.close()
    return out


def add_sqlite_cases():
    for idx in range(N):
        ops = gen_sqlite_ops(include_unique_repro=(idx % 2 == 0))
        exp_path = os.path.join(tmp, f"sqlite-exp-{idx}.db")
        blood_path = os.path.join(tmp, f"sqlite-blood-{idx}.db")
        expected = run_py_sqlite(exp_path, ops)

        def check(got, expected=expected, idx=idx, ops=ops, exp_path=exp_path, blood_path=blood_path):
            if "error" in got:
                return f"sqlite {idx}: open error {got['error']}"
            res = got.get("results")
            if not isinstance(res, list) or len(res) != len(expected):
                return f"sqlite {idx}: result count {len(res) if isinstance(res, list) else res} != {len(expected)}"
            for i, ((exp, cmp_last), g) in enumerate(zip(expected, res)):
                if "error" in exp:
                    if g.get("error") != exp["error"]:
                        return f"sqlite {idx} op {i} {ops[i]}: py={exp['error']!r} blood={g!r}"[:1500]
                elif "ok" in exp:
                    if g.get("ok") is not True:
                        return f"sqlite {idx} op {i} {ops[i]}: expected ok, got {g!r}"
                else:
                    if "error" in g:
                        return f"sqlite {idx} op {i} {ops[i]}: unexpected blood error {g['error']} (py {exp})"[:1500]
                    if g.get("rows") != exp["rows"]:
                        return f"sqlite {idx} op {i} {ops[i]}: rows py={exp['rows']!r} blood={g.get('rows')!r}"[:1500]
                    if g.get("changes") != exp["changes"]:
                        return f"sqlite {idx} op {i} {ops[i]}: changes py={exp['changes']} blood={g.get('changes')}"
                    if cmp_last and g.get("last") != exp["last"]:
                        return f"sqlite {idx} op {i} {ops[i]}: last py={exp['last']} blood={g.get('last')}"
            # CPython must read the database Blood wrote: same schema, same rows, integrity ok.
            def snapshot(path):
                c = sqlite3.connect(path)
                c.row_factory = sqlite3.Row
                schema = sorted(tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL"))
                try:
                    rows = sorted((dict(r) for r in c.execute("SELECT id, name, n, k FROM t")), key=lambda r: (r["id"] is None, r["id"]))
                except sqlite3.Error:
                    rows = None
                integrity = [r[0] for r in c.execute("PRAGMA integrity_check")]
                c.close()
                return schema, rows, integrity
            cycle = 0
            while True:
                try:
                    py_state = snapshot(exp_path)
                    blood_state = snapshot(blood_path)
                    break
                except sqlite3.Error:
                    cycle += 1
                    if cycle > 2:
                        return f"sqlite {idx}: CPython cannot read Blood's database"
            if blood_state[2] != ["ok"]:
                return f"sqlite {idx}: CPython integrity_check on Blood's database: {blood_state[2]}"
            if blood_state[0] != py_state[0]:
                return f"sqlite {idx}: CPython sees schema {blood_state[0]!r} != py {py_state[0]!r}"[:1500]
            if blood_state[1] != py_state[1]:
                return f"sqlite {idx}: CPython sees rows in Blood's database {blood_state[1]!r} != py {py_state[1]!r}"[:1500]
            return None

        add({"op": "sqlite", "path": blood_path, "mode": "rw", "ops": ops}, check)

        # Every third case also replays read-only ops against the finished database opened read-only.
        if idx % 3 == 0:
            ro_ops = gen_sqlite_ro_ops()
            ro_expected = run_py_sqlite(exp_path, ro_ops, ro=True)
            def check_ro(got, expected=ro_expected, idx=idx, ops=ro_ops, exp_path=exp_path, blood_path=blood_path):
                if "error" in got:
                    return f"sqlite_ro {idx}: open error {got['error']}"
                res = got.get("results")
                if not isinstance(res, list) or len(res) != len(expected):
                    return f"sqlite_ro {idx}: result count {len(res) if isinstance(res, list) else res} != {len(expected)}"
                for i, ((exp, _), g) in enumerate(zip(expected, res)):
                    if "error" in exp:
                        if g.get("error") != exp["error"]:
                            return f"sqlite_ro {idx} op {i} {ops[i]}: py={exp['error']!r} blood={g!r}"[:1500]
                    elif "ok" in exp:
                        if g.get("ok") is not True:
                            return f"sqlite_ro {idx} op {i} {ops[i]}: expected ok, got {g!r}"
                    else:
                        if "error" in g:
                            return f"sqlite_ro {idx} op {i} {ops[i]}: unexpected blood error {g['error']}"[:1500]
                        if g.get("rows") != exp["rows"]:
                            return f"sqlite_ro {idx} op {i} {ops[i]}: rows py={exp['rows']!r} blood={g.get('rows')!r}"[:1500]
                        if g.get("changes") != exp["changes"]:
                            return f"sqlite_ro {idx} op {i} {ops[i]}: changes py={exp['changes']} blood={g.get('changes')}"
                return None
            add({"op": "sqlite", "path": blood_path, "mode": "ro", "ops": ro_ops}, check_ro)

    # multi-statement error leaves CPython's connection with a stale error for later ops, so it gets its own case
    multi_ops = [
        {"kind": "sql", "sql": SQLITE_SCHEMA, "params": []},
        {"kind": "sql", "sql": "SELECT 1; SELECT 2", "params": []},
    ]
    multi_expected = run_py_sqlite(os.path.join(tmp, "sqlite-exp-multi.db"), multi_ops)
    def check_multi(got, expected=multi_expected):
        res = got.get("results", [])
        if len(res) != len(expected) or res[1].get("error") != expected[1][0]["error"]:
            return f"sqlite multi: py={expected[1][0]} blood={res[1] if len(res) > 1 else res}"
        return None
    add({"op": "sqlite", "path": os.path.join(tmp, "sqlite-blood-multi.db"), "mode": "rw", "ops": multi_ops}, check_multi)


# ── TOML ────────────────────────────────────────────────────────────────────

TOML_STRINGS = ["alpha", "b c", "ñandú 🗺", 'quote"x', "apos'x", "back\\slash", "a=b", "a#b", "", "  pad  ", "tab\there", "nl\nhere", "ctrl\x1b[0m", "bell\x07", "del\x7f", "cr\rhere"]


def toml_basic(s):
    # TOML basic strings escape control characters; JSON leaves DEL raw and uses different escapes.
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\f":
            out.append("\\f")
        elif ch == "\r":
            out.append("\\r")
        elif o < 0x20 or o == 0x7F:
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def toml_lit(s, literal):
    if literal and "'" not in s and all(ord(c) >= 0x20 and ord(c) != 0x7F for c in s):
        return "'" + s + "'"
    return toml_basic(s)


def toml_str_for_style(literal):
    if literal:
        return R.choice(["alpha", "b c", "ñandú 🗺", "back\\slash", "a=b", "a#b", "", "  pad  ", "tab\there"])
    return R.choice(TOML_STRINGS)


def toml_doc():
    lines = []
    leaves = []
    title_style = R.choice(["basic", "literal"])
    title = toml_str_for_style(title_style == "literal")
    lines.append(f"title = {toml_lit(title, title_style == 'literal')}   # keep title")
    leaves.append((("title",), "string", title_style, title))
    count = R.randint(-10, 1000)
    lines.append(f"count = {count} # keep count")
    leaves.append((("count",), "int", None, count))
    ratio = R.choice([0.5, -2.25, 3.125, 10.0])
    lines.append(f"ratio = {ratio!r} # keep ratio")
    leaves.append((("ratio",), "float", None, ratio))
    enabled = R.choice([True, False])
    lines.append(f"enabled = {'true' if enabled else 'false'} # keep enabled")
    leaves.append((("enabled",), "bool", None, enabled))
    flags = [R.randint(-5, 20) for _ in range(3)]
    lines.append(f"flags = [{flags[0]}, {flags[1]}, {flags[2]}] # keep flags")
    for i in range(3):
        leaves.append((("flags", i), "int", None, flags[i]))
    ix = R.randint(0, 50)
    iy = toml_str_for_style(True)
    lines.append(f"inline = {{ x = {ix}, y = {toml_lit(iy, True)} }} # keep inline")
    leaves.append((("inline", "x"), "int", None, ix))
    leaves.append((("inline", "y"), "string", "literal", iy))
    # Keys that differ only by case: TOML distinguishes them, so the style of one never leaks to the other.
    upper_style = R.choice(["basic", "literal"])
    lines.append(f"Case = {toml_lit('upper', upper_style == 'literal')} # keep Case")
    leaves.append((("Case",), "string", upper_style, "upper"))
    lower_style = R.choice(["basic", "literal"])
    lines.append(f"case = {toml_lit('lower', lower_style == 'literal')}")
    leaves.append((("case",), "string", lower_style, "lower"))
    # A triple-quoted multiline string: setting it writes a basic string, as tomlkit does.
    lines.append("multi = '''first")
    lines.append("second'''")
    leaves.append((("multi",), "string", "triple", "first\nsecond"))
    lines.append("")
    lines.append("# server section")
    lines.append("[server]")
    host_style = R.choice(["basic", "literal"])
    host = toml_str_for_style(host_style == "literal")
    lines.append(f"host = {toml_lit(host, host_style == 'literal')}   # keep host")
    leaves.append((("server", "host"), "string", host_style, host))
    port = R.randint(1, 65535)
    lines.append(f"port = {port} # keep port")
    leaves.append((("server", "port"), "int", None, port))
    weights = [R.randint(0, 9), R.randint(0, 9)]
    lines.append(f"weights = [{weights[0]}, {weights[1]}] # keep weights")
    leaves.append((("server", "weights", 1), "int", None, weights[1]))
    lines.append("")
    j0 = toml_str_for_style(True)
    j1 = toml_str_for_style(False)
    lines.append("[[job]]")
    lines.append(f"name = {toml_lit(j0, True)} # keep job0")
    lines.append("[[job]]")
    lines.append(f"name = {toml_lit(j1, False)}")
    leaves.append((("job", 0, "name"), "string", "literal", j0))
    leaves.append((("job", 1, "name"), "string", "basic", j1))
    lines.append("")
    return "\n".join(lines), leaves


def path_str(segs):
    out = ""
    for s in segs:
        if isinstance(s, int):
            out += f"[{s}]"
        elif out:
            out += "." + s
        else:
            out = s
    return out


def toml_set_py(doc, segs, value):
    cur = doc
    for s in segs[:-1]:
        cur = cur[s]
    cur[segs[-1]] = value


def add_toml_cases():
    for idx in range(N):
        text, leaves = toml_doc()
        segs, kind, style, old = R.choice(leaves)
        path = path_str(segs)
        if kind == "string":
            # Both styles go through the typed setter, so tomlkit's quote-style choice is compared too.
            new = R.choice(TOML_STRINGS)
            mode, val = "string", new
        elif kind == "int":
            new = R.randint(-100, 1000)
            mode, val = "int", new
        elif kind == "float":
            new = R.choice([0.5, -2.25, 3.125, 10.0, 1e20])
            mode, val = "float", new
        else:
            new = R.choice([True, False])
            mode, val = "bool", new
        doc = tomlkit.parse(text)
        toml_set_py(doc, segs, new)
        expected_text = tomlkit.dumps(doc)

        def check_set(got, expected=expected_text, idx=idx, text=text, path=path, mode=mode, val=val):
            if "error" in got:
                return f"toml_set {idx} {path} {mode}={val!r}: error {got['error']} on {text!r}"
            if got.get("text") != expected:
                return f"toml_set {idx} {path} {mode}={val!r}: py={expected!r} blood={got.get('text')!r}"[:1800]
            return None
        add({"op": "toml_set", "text": text, "path": path, "mode": mode, "value": val}, check_set)

        expected_parse = tomlkit.parse(text).unwrap()
        def check_parse(got, expected=expected_parse, idx=idx, text=text):
            if "error" in got:
                return f"toml_parse {idx}: unexpected error {got['error']} on {text!r}"
            if got != expected:
                return f"toml_parse {idx}: py={expected!r} blood={got!r}"[:1800]
            return None
        add({"op": "toml_parse", "text": text}, check_parse)

    # Insertions: set a missing path in documents where tomlkit's insertion layout is the same as
    # ours (a missing path under a missing table is not compared: tomlkit raises NonExistentKey
    # there and this layer inserts the table; README says so).
    insert_cases = [
        ("a = 1\n", ["z", "another"]),
        ("# top\n\n[server]\nhost = 'a'\n", ["server.port", "server.z"]),
        ("[t]\na = 1\n", ["z", "t.z"]),
        ("[t]\na = 1\n\n[s]\nb = 2\n", ["t.z", "z"]),
        ("a.b = 1\n", ["a.c"]),
    ]
    for idx in range(min(N, 25)):
        text, paths = R.choice(insert_cases)
        path = R.choice(paths)
        mode = R.choice(["string", "int", "float", "bool"])
        if mode == "string":
            val = R.choice(TOML_STRINGS)
        elif mode == "int":
            val = R.randint(-50, 1000)
        elif mode == "float":
            val = R.choice([0.5, -2.25, 3.125])
        else:
            val = R.choice([True, False])
        doc = tomlkit.parse(text)
        segs = path.split(".")
        cur = doc
        for s in segs[:-1]:
            cur = cur[s]
        cur[segs[-1]] = val
        expected_text = tomlkit.dumps(doc)
        def check_ins(got, expected=expected_text, idx=idx, text=text, path=path, mode=mode, val=val):
            if "error" in got:
                return f"toml_insert {idx} {path} {mode}={val!r}: error {got['error']} on {text!r}"
            if got.get("text") != expected:
                return f"toml_insert {idx} {path} {mode}={val!r}: py={expected!r} blood={got.get('text')!r}"[:1800]
            return None
        add({"op": "toml_set", "text": text, "path": path, "mode": mode, "value": val}, check_ins)

    bad = "a = \n"
    try:
        tomlkit.parse(bad)
        raise AssertionError("bad toml parsed")
    except Exception:
        pass
    def check_bad(got):
        if "error" not in got:
            return f"toml bad: expected error, got {got!r}"
        return None
    add({"op": "toml_parse", "text": bad}, check_bad)


# ── ZIP ─────────────────────────────────────────────────────────────────────


def rand_zip_entries(n=None):
    count = R.randint(0, 5) if n is None else n
    entries = []
    used = set()
    for i in range(count):
        while True:
            parts = []
            if R.random() < 0.35:
                parts.append(R.choice(["dir", "ñandú 🗺", "META-INF", "a b"]))
            parts.append(R.choice(["file", "mimetype", "datos", "image"]) + str(i) + R.choice([".txt", ".xml", ".bin", ""]))
            name = "/".join(parts)
            if name not in used:
                used.add(name)
                break
        method = R.choice(["stored", "deflated"])
        if R.random() < 0.5:
            data = "".join(R.choice("abcñ 🗺\n<>") for _ in range(R.randrange(0, 40))).encode()
        else:
            data = R.randbytes(R.randrange(0, 100))
        entries.append((name, method, data))
    return entries


def write_py_zip(path, entries):
    with zipfile.ZipFile(path, "w") as z:
        for name, method, data in entries:
            zi = zipfile.ZipInfo(name, date_time=(2024, R.randint(1, 12), 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_STORED if method == "stored" else zipfile.ZIP_DEFLATED
            z.writestr(zi, data)


def add_zip_cases():
    for idx in range(N):
        entries = rand_zip_entries()
        in_path = os.path.join(tmp, f"zip-in-{idx}.zip")
        write_py_zip(in_path, entries)
        expected_entries = [
            {"name": name, "method": method, "data": data.hex()} for name, method, data in entries
        ]

        def check_read(got, expected=expected_entries, idx=idx):
            if "error" in got:
                return f"zip_read {idx}: error {got['error']}"
            if got.get("entries") != expected:
                return f"zip_read {idx}: py={expected!r} blood={got.get('entries')!r}"[:1500]
            return None
        add({"op": "zip_read", "path": in_path}, check_read)

        out_entries = rand_zip_entries()
        out_path = os.path.join(tmp, f"zip-out-{idx}.zip")
        req_entries = [{"name": name, "method": method, "data": data.hex()} for name, method, data in out_entries]

        def check_create(got, entries=out_entries, out_path=out_path, idx=idx):
            if "error" in got:
                return f"zip_create {idx}: error {got['error']}"
            try:
                with zipfile.ZipFile(out_path) as z:
                    names = z.namelist()
                    if names != [e[0] for e in entries]:
                        return f"zip_create {idx}: names {names} != {[e[0] for e in entries]}"
                    if z.testzip() is not None:
                        return f"zip_create {idx}: testzip failed"
                    for (name, method, data), info in zip(entries, z.infolist()):
                        want_method = zipfile.ZIP_STORED if method == "stored" else zipfile.ZIP_DEFLATED
                        if info.compress_type != want_method:
                            return f"zip_create {idx} {name}: method {info.compress_type} != {want_method}"
                        if info.date_time != (1980, 1, 1, 0, 0, 0):
                            return f"zip_create {idx} {name}: date {info.date_time}"
                        if not (info.flag_bits & 0x800):
                            return f"zip_create {idx} {name}: UTF-8 flag missing"
                        if z.read(name) != data:
                            return f"zip_create {idx} {name}: data differs"
            except Exception as e:
                return f"zip_create {idx}: Python cannot read output: {e}"
            return None
        add({"op": "zip_create", "path": out_path, "entries": req_entries}, check_create)

        ext_dir = os.path.join(tmp, f"zip-extract-{idx}")
        def check_extract(got, entries=entries, ext_dir=ext_dir, idx=idx):
            if "error" in got:
                return f"zip_extract {idx}: error {got['error']}"
            for name, method, data in entries:
                target = os.path.join(ext_dir, name)
                try:
                    with open(target, "rb") as f:
                        if f.read() != data:
                            return f"zip_extract {idx} {name}: data differs"
                except OSError as e:
                    return f"zip_extract {idx} {name}: {e}"
            return None
        add({"op": "zip_extract", "path": in_path, "dir": ext_dir}, check_extract)

    # unsafe paths and corrupt files
    unsafe_cases = [
        ("../escaped.txt", None),
        ("/abs.txt", None),
        ("a/../../escape.txt", None),
        ("C:\\escape.txt", None),
        ("sub\\..\\..\\escape.txt", None),
        ("link", 0o120777 << 16),
    ]
    for idx, (name, attr) in enumerate(unsafe_cases):
        p = os.path.join(tmp, f"zip-unsafe-{idx}.zip")
        with zipfile.ZipFile(p, "w") as z:
            zi = zipfile.ZipInfo(name)
            if attr is not None:
                zi.external_attr = attr
            z.writestr(zi, b"evil")
        out_dir = os.path.join(tmp, f"zip-unsafe-out-{idx}")
        outside = os.path.join(tmp, "escaped.txt")
        def check_unsafe(got, out_dir=out_dir, idx=idx, name=name, outside=outside):
            if "error" not in got:
                return f"zip_unsafe {idx} {name}: expected error, got {got!r}"
            if got["error"][0] != "ValueError":
                return f"zip_unsafe {idx} {name}: kind {got['error'][0]}"
            if os.path.exists(outside) or os.path.exists("/abs.txt"):
                return f"zip_unsafe {idx} {name}: wrote outside the folder"
            return None
        add({"op": "zip_extract", "path": p, "dir": out_dir}, check_unsafe)

    # a link in the destination folder that leads outside: extract must not write through it
    link_dest = os.path.join(tmp, "zip-link-dest")
    outside_dir = os.path.join(tmp, "zip-outside")
    os.makedirs(link_dest)
    os.makedirs(outside_dir)
    os.symlink(outside_dir, os.path.join(link_dest, "link"))
    link_zip = os.path.join(tmp, "zip-link.zip")
    with zipfile.ZipFile(link_zip, "w") as z:
        z.writestr("link/pwned.txt", "evil")
        z.writestr("fine.txt", "ok")
    def check_link(got, outside=outside_dir, dest=link_dest):
        if "error" not in got:
            return "zip_link: expected ValueError"
        if got["error"][0] != "ValueError":
            return f"zip_link: kind {got['error']}"
        if os.path.exists(os.path.join(outside, "pwned.txt")):
            return "zip_link: wrote through the link"
        if os.path.exists(os.path.join(dest, "fine.txt")):
            return "zip_link: wrote before rejecting"
        return None
    add({"op": "zip_extract", "path": link_zip, "dir": link_dest}, check_link)

    # a link that stays inside the destination folder: extraction still refuses to write through it
    inside_dest = os.path.join(tmp, "zip-inside-dest")
    os.makedirs(os.path.join(inside_dest, "real"))
    os.symlink("real", os.path.join(inside_dest, "rel_link"))
    inside_zip = os.path.join(tmp, "zip-inside.zip")
    with zipfile.ZipFile(inside_zip, "w") as z:
        z.writestr("rel_link/x.txt", "evil")
        z.writestr("ok.txt", "fine")
    def check_inside(got, dest=inside_dest):
        if "error" not in got:
            return "zip_inside: expected instead"
        if got["error"][0] != "ValueError":
            return f"zip_inside: kind {got['error']}"
        if os.path.exists(os.path.join(dest, "real", "x.txt")):
            return "zip_inside: wrote through a link inside the folder"
        return None
    add({"op": "zip_extract", "path": inside_zip, "dir": inside_dest}, check_inside)

    corrupt = os.path.join(tmp, "zip-corrupt.zip")
    with open(corrupt, "wb") as f:
        f.write(b"not a zip file at all")
    def check_corrupt(got):
        if "error" not in got:
            return f"zip corrupt: expected error, got {got!r}"
        if got["error"] != ["BadZipFile", "File is not a zip file"]:
            return f"zip corrupt: {got['error']}"
        return None
    add({"op": "zip_read", "path": corrupt}, check_corrupt)


try:
    add_yaml_cases()
    add_sqlite_cases()
    add_toml_cases()
    add_zip_cases()

    payload = "".join(json.dumps(req, ensure_ascii=False) + "\n" for req, _ in requests).encode()
    proc = subprocess.run([binary], input=payload, capture_output=True)
    lines = proc.stdout.decode().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if proc.returncode != 0 or len(lines) != len(requests):
        sys.exit(f"fuzzcheck failed: code={proc.returncode} lines={len(lines)} of {len(requests)}; stderr={proc.stderr.decode()[-800:]}")
    got_all = [json.loads(line) for line in lines]
    bad = {}
    for (req, check), got in zip(requests, got_all):
        try:
            problem = check(got)
        except Exception as e:
            problem = f"checker raised {type(e).__name__}: {e}"
        if problem:
            bad.setdefault(req["op"], []).append(problem)
    for op, problems in bad.items():
        print(op, len(problems), "differences")
        for p in problems[:3]:
            print("  ", p)
    total = sum(len(v) for v in bad.values())
    print(f"{len(requests) - total}/{len(requests)} identical")
    sys.exit(1 if total else 0)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
