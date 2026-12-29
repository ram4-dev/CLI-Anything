"""Every seaclip command against parity/fake_seaclip.py and SQLite databases created in the case folder."""
import pathlib, sys, urllib.request
from _checks import interactive_not_ported, answers_describe
from _server import start

PORT = start("fake_seaclip.py")
P = f"http://127.0.0.1:{PORT}"
ENV = {"SEACLIP_URL": P}
SERIAL = True
M = lambda mode: ["--url", f"{P}/{mode}"]
def both(*args):
    return [list(args), ["--json", *args]]
def reset():
    urllib.request.urlopen(f"{P}/__reset", data=b"").read()

MAKE_DB = """import sqlite3, sys
def connect(path):
    c = sqlite3.connect(path)
    return c
for path in sys.argv[1:]:
    c = connect(path)
    if path == "seed.db":
        c.execute("CREATE TABLE agents (id INTEGER PRIMARY KEY, name TEXT, role TEXT, status TEXT, current_issue_id TEXT, last_completed_at TEXT, last_error TEXT, created_at TEXT, updated_at TEXT)")
        c.executemany("INSERT INTO agents VALUES (?,?,?,?,?,?,?,?,?)", [
            (1, "triage", "triage", "idle", None, None, None, "2026-01-01", "2026-01-02 03:04:05"),
            (2, "ñandú-agent-with-a-very-long-name-que-pasa-de-40-caracteres", "code", "busy", "iss-0001", "2026-01-01 00:00:00", None, "2026-01-02", "2026-01-03"),
            (3, "z", "review", "error", None, "ayer", "boom ñ", "2026-01-03", "2026-01-04"),
        ])
        c.execute("CREATE TABLE schedule_configs (id INTEGER PRIMARY KEY, repo TEXT, enabled INTEGER, interval_minutes INTEGER, target_column TEXT, auto_pipeline INTEGER, pipeline_mode TEXT, ai_mode TEXT, last_synced_at TEXT, issues_synced INTEGER, name TEXT, cron TEXT)")
        c.executemany("INSERT INTO schedule_configs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
            (1, "repo/uno", 1, 15, "todo", 1, "auto", "auto", None, 0, "nightly", "0 2 * * *"),
            (2, "repo/ñandú-🗺️", 0, 60, "done", 0, "manual", "ai", None, 7, "x", "x"),
        ])
        c.execute("CREATE TABLE activity_log (id INTEGER PRIMARY KEY, event_type TEXT, summary TEXT, created_at TEXT)")
        c.executemany("INSERT INTO activity_log VALUES (?,?,?,?)", [
            (1, "issue_created", "New issue ñ", "2026-01-01 10:00:00"),
            (2, "pipeline_started", "P start", "2026-01-02 11:00:00"),
            (3, "issue_moved", "Moved 🗺️", "2026-01-03 12:00:00"),
        ])
    elif path == "empty.db":
        c.execute("CREATE TABLE agents (id INTEGER PRIMARY KEY, name TEXT, role TEXT, status TEXT, current_issue_id TEXT, last_completed_at TEXT, last_error TEXT, created_at TEXT, updated_at TEXT)")
        c.execute("CREATE TABLE schedule_configs (id INTEGER PRIMARY KEY, repo TEXT, enabled INTEGER, interval_minutes INTEGER, target_column TEXT, auto_pipeline INTEGER, pipeline_mode TEXT, ai_mode TEXT, last_synced_at TEXT, issues_synced INTEGER)")
        c.execute("CREATE TABLE activity_log (id INTEGER PRIMARY KEY, event_type TEXT, summary TEXT, created_at TEXT)")
    elif path == "notables.db":
        pass
    elif path == "nocol.db":
        c.execute("CREATE TABLE agents (id INTEGER PRIMARY KEY, name TEXT, role TEXT, status TEXT, current_issue_id TEXT, last_completed_at TEXT, created_at TEXT, updated_at TEXT)")
    c.commit()
    c.close()
"""

GROUPS = [
    ("--help", [[g, "--help"] for g in ("issue", "agent", "pipeline", "scheduler", "activity", "server")]
        + [[g, c, "--help"] for g, c in (("issue", "list"), ("issue", "create"), ("issue", "move"), ("issue", "status"),
           ("issue", "delete"), ("agent", "list"), ("pipeline", "start"), ("pipeline", "status"), ("pipeline", "resume"),
           ("pipeline", "stop"), ("scheduler", "list"), ("scheduler", "add"), ("scheduler", "sync"), ("activity", "list"),
           ("server", "health"))]),
    ("usage errors", [
        ["nope"], ["--json", "nope"], ["--bad"], ["issue"], ["agent"], ["pipeline"], ["scheduler"], ["activity"], ["server"],
        ["issue", "move"], ["issue", "move", "x"], ["issue", "move", "x", "--column"], ["issue", "move", "x", "--column", "done", "extra"],
        ["issue", "status", "x"], ["issue", "create"], ["pipeline", "start"], ["pipeline", "start", "--issue", "x", "--mode", "bogus"],
        ["pipeline", "start", "--issue", "x", "--mode"], ["pipeline", "start", "--issue", "x", "--mode", "AUTO"],
        ["issue", "list", "--limit", "abc"], ["issue", "list", "--limit", "1.5"], ["activity", "list", "--limit", "x"],
        ["activity", "list", "--limit"], ["scheduler", "add", "--name", "n"], ["scheduler", "add", "--name", "n", "--cron"],
        ["scheduler", "sync"], ["scheduler", "sync", "a", "b"], ["--url"], ["issue", "list", "--json"], ["repl"],
        ["issue", "list", "--status"], ["issue", "create", "--title"],
    ]),
    ("--version", [["--version"], ["--json", "--version"], ["--version", "issue", "list"], ["--version", "--json", "issue", "list"]]),
    ("--describe", [["--describe"]]),
    ("interactive mode", [[]]),
    ("server health", [
        *both("--url", P, "server", "health"),
        *both("server", "health"),
        *both("--url", P + "/", "server", "health"),
        *both("--url", "", "server", "health"),
        *both(*M("healthlist"), "server", "health"),
        *both(*M("odd"), "server", "health"),
        *both(*M("slowness"), "server", "health"),
        ("env", {"SEACLIP_URL": P + "/odd"}), *both("server", "health"),
        ("env", {"SEACLIP_URL": P + "/"}), *both("server", "health"),
        ("env", {"SEACLIP_URL": P}),
    ]),
    ("server down", [
        ["--url", "http://127.0.0.1:1", "server", "health"],
        ["--json", "--url", "http://127.0.0.1:1/", "server", "health"],
        ["--json", "--url", "http://127.0.0.1:1", "issue", "list", "--status", "x y", "--priority", "ñ", "--search", "a&b=c", "--limit", "3"],
        ["--url", "http://127.0.0.1:1", "issue", "list"],
        ["--json", "--url", "http://127.0.0.1:1", "issue", "create", "--title", "t"],
        ["--url", "http://127.0.0.1:1", "issue", "move", "id", "--column", "done"],
        ["--url", "http://127.0.0.1:1", "issue", "status", "id", "--set", "done"],
        ["--url", "http://127.0.0.1:1", "issue", "delete", "id"],
        ["--url", "http://127.0.0.1:1", "pipeline", "start", "--issue", "i"],
        ["--url", "http://127.0.0.1:1", "pipeline", "status", "--issue", "i"],
        ["--url", "http://127.0.0.1:1", "pipeline", "resume", "--issue", "i"],
        ["--url", "http://127.0.0.1:1", "pipeline", "stop", "--issue", "i"],
        ["--url", "http://127.0.0.1:1", "scheduler", "add", "--name", "n", "--cron", "c"],
        ["--url", "http://127.0.0.1:1", "scheduler", "sync", "s"],
        ["--json", "--url", "http://127.0.0.1:1", "activity", "list"],
    ]),
    ("issue and pipeline walk", [
        ("call", reset),
        ["--url", P, "issue", "list"], ["--json", "--url", P, "issue", "list"],
        ["--url", P, "issue", "create", "--title", "Primera ñ 🗺️"],
        ["--json", "--url", P, "issue", "create", "--title", "Segunda con título muy largo que pasa de cuarenta caracteres", "--description", "d1\ndos \"q\"", "--priority", "critical"],
        ["--url", P, "issue", "create", "--title", "", "--description", "", "--priority", "low"],
        ["--url", P, "issue", "list"], ["--json", "--url", P, "issue", "list"],
        ["--json", "--url", P, "issue", "list", "--status", "backlog"],
        ["--json", "--url", P, "issue", "list", "--status", "nada"],
        ["--json", "--url", P, "issue", "list", "--priority", "critical"],
        ["--json", "--url", P, "issue", "list", "--search", "título"],
        ["--json", "--url", P, "issue", "list", "--limit", "1"],
        ["--json", "--url", P, "issue", "list", "--limit", "0"],
        ["--json", "--url", P, "issue", "list", "--limit", "-1"],
        ["--url", P, "issue", "move", "iss-0001", "--column", "in_progress"],
        ["--json", "--url", P, "issue", "move", "iss-0001", "--column", "done"],
        ["--url", P, "issue", "move", "nope", "--column", "done"],
        ["--json", "--url", P, "issue", "move", "nope", "--column", "done"],
        ["--url", P, "issue", "status", "iss-0002", "--set", "done"],
        ["--json", "--url", P, "issue", "status", "iss-0002", "--set", "blocked"],
        ["--json", "--url", P, "issue", "status", "nope", "--set", "done"],
        ["--url", P, "pipeline", "start", "--issue", "iss-0001"],
        ["--json", "--url", P, "pipeline", "start", "--issue", "iss-0001", "--mode", "manual"],
        ["--url", P, "pipeline", "status", "--issue", "iss-0001"],
        ["--json", "--url", P, "pipeline", "status", "--issue", "iss-0001"],
        ["--url", P, "pipeline", "status", "--issue", "nope"],
        ["--url", P, "pipeline", "resume", "--issue", "iss-0001"],
        ["--json", "--url", P, "pipeline", "resume", "--issue", "iss-0001"],
        ["--url", P, "pipeline", "stop", "--issue", "iss-0001"],
        ["--json", "--url", P, "pipeline", "stop", "--issue", "iss-0001"],
        ["--url", P, "issue", "delete", "iss-0001"],
        ["--json", "--url", P, "issue", "delete", "iss-0002"],
        ["--url", P, "issue", "delete", "iss-0001"],
        ["--json", "--url", P, "issue", "list"],
    ]),
    ("scheduler http walk", [
        ("call", reset),
        ["--url", P, "scheduler", "add", "--name", "nightly", "--cron", "0 2 * * *"],
        ["--json", "--url", P, "scheduler", "add", "--name", "con repo", "--cron", "*/5 * * * *", "--repo", "https://example.test/ñ"],
        ["--json", "--url", P, "scheduler", "add", "--name", "vacío", "--cron", "c", "--repo", ""],
        ["--url", P, "scheduler", "sync", "sched-0001"],
        ["--json", "--url", P, "scheduler", "sync", "sched-0002"],
        ["--url", P, "scheduler", "sync", "nope"],
    ]),
    ("HTTP errors on every command", [
        arg for base in [f"{P}/err500"] for cmd in [
            ["server", "health"],
            ["issue", "list"], ["issue", "create", "--title", "t"], ["issue", "move", "i", "--column", "c"],
            ["issue", "status", "i", "--set", "s"], ["issue", "delete", "i"],
            ["pipeline", "start", "--issue", "i"], ["pipeline", "status", "--issue", "i"],
            ["pipeline", "resume", "--issue", "i"], ["pipeline", "stop", "--issue", "i"],
            ["scheduler", "add", "--name", "n", "--cron", "c"], ["scheduler", "sync", "s"],
        ] for arg in (["--url", base, *cmd], ["--json", "--url", base, *cmd])
    ]),
    ("bad JSON and odd answers", [
        *both(*M("badjson"), "server", "health"),
        *both(*M("badjson2"), "issue", "list"),
        *both(*M("emptyjson"), "issue", "create", "--title", "t"),
        *both(*M("badjson"), "pipeline", "status", "--issue", "i"),
        *both(*M("badjson2"), "scheduler", "add", "--name", "n", "--cron", "c"),
        *both(*M("badtype"), "server", "health"),
        *both(*M("badtype"), "issue", "list"),
        *both(*M("badtype"), "issue", "create", "--title", "t"),
        *both(*M("badtype"), "pipeline", "status", "--issue", "i"),
        *both(*M("badtype"), "pipeline", "start", "--issue", "i"),
        *both(*M("badtype"), "scheduler", "add", "--name", "n", "--cron", "c"),
        *both(*M("baditem"), "issue", "list"),
        *both(*M("pipemissing"), "pipeline", "status", "--issue", "iss-12345678"),
        *both(*M("pipestring"), "pipeline", "status", "--issue", "i"),
        *both(*M("creatednoid"), "issue", "create", "--title", "t"),
        *both(*M("odd"), "issue", "list"),
        *both(*M("odd"), "issue", "create", "--title", "ñ 🗺️"),
        *both(*M("empty"), "issue", "list"),
        *both(*M("status404"), "issue", "move", "i", "--column", "c"),
        *both(*M("status404"), "issue", "delete", "i"),
        *both(*M("status404"), "scheduler", "sync", "s"),
    ]),
    ("query strings and request bodies", [
        *both(*M("echo"), "issue", "list", "--status", "backlog", "--priority", "ñ 🗺️", "--search", "a b&c=d/e", "--limit", "2"),
        *both(*M("echo"), "server", "health"),
        *both(*M("echobody"), "issue", "create", "--title", "ñ 🗺️ \"q\"", "--description", "l1\nl2", "--priority", "high"),
        *both(*M("echobody"), "issue", "move", "iss ñ/1", "--column", "done 🗺️"),
        *both(*M("echobody"), "issue", "status", "iss ñ/1", "--set", "en progreso"),
        *both(*M("echobody"), "pipeline", "start", "--issue", "iss ñ/1", "--mode", "manual"),
        *both(*M("echobody"), "pipeline", "resume", "--issue", "iss ñ/1"),
        *both(*M("echobody"), "pipeline", "stop", "--issue", "iss ñ/1"),
        *both(*M("echobody"), "scheduler", "add", "--name", "n ñ", "--cron", "0 2 * * *", "--repo", "u"),
        *both(*M("echobody"), "scheduler", "add", "--name", "n", "--cron", "c", "--repo", ""),
        *both(*M("echobody"), "issue", "delete", "iss ñ/1"),
        *both(*M("echobody"), "scheduler", "sync", "s ñ/1"),
    ]),
    ("sqlite databases", [
        ("write", "make_db.py", MAKE_DB),
        *both("--url", P, "agent", "list"), *both("--json", "--url", P, "agent", "list"),
        *both("--url", P, "scheduler", "list"),
        *both("--url", P, "activity", "list"),
        ("env", {"SEACLIP_DB": ""}),
        *both("--url", P, "agent", "list"), *both("--url", P, "scheduler", "list"), *both("--url", P, "activity", "list"),
        ("sh", "python3 make_db.py seed.db empty.db notables.db nocol.db"),
        ("sh", "mkdir dir.db"),
        ("write", "text.db", "hola"),
        ("env", {"SEACLIP_DB": "missing.db"}),
        *both("--url", P, "agent", "list"), *both("--url", P, "scheduler", "list"), *both("--url", P, "activity", "list"),
        ("env", {"SEACLIP_DB": "dir.db"}),
        *both("--url", P, "agent", "list"),
        ("env", {"SEACLIP_DB": "text.db"}),
        *both("--url", P, "agent", "list"),
        ("env", {"SEACLIP_DB": "notables.db"}),
        *both("--url", P, "agent", "list"), *both("--url", P, "scheduler", "list"), *both("--url", P, "activity", "list"),
        ("env", {"SEACLIP_DB": "nocol.db"}),
        *both("--url", P, "agent", "list"),
        ("env", {"SEACLIP_DB": "empty.db"}),
        *both("--url", P, "agent", "list"), *both("--url", P, "scheduler", "list"), *both("--url", P, "activity", "list"),
        ("env", {"SEACLIP_DB": "seed.db"}),
        *both("--url", P, "agent", "list"),
        *both("--url", P, "scheduler", "list"),
        *both("--url", P, "activity", "list"),
        ("sh", 'ln -s seed.db link-rel.db && ln -s "$PWD/seed.db" link-abs.db'),
        ("env", {"SEACLIP_DB": "link-rel.db"}),
        *both("--url", P, "agent", "list"),
        ("env", {"SEACLIP_DB": "link-abs.db"}),
        *both("--url", P, "agent", "list"),
        ("env", {"SEACLIP_DB": "seed.db"}),
        ["--json", "--url", P, "activity", "list", "--limit", "1"],
        ["--json", "--url", P, "activity", "list", "--limit", "0"],
        ["--json", "--url", P, "activity", "list", "--limit", "-1"],
        ["--json", "--url", P, "activity", "list", "--limit", "100"],
        ["--url", P, "activity", "list", "--limit", "2"],
        ("stdin", "texto que se ignora\n"),
        ["--json", "--url", P, "agent", "list"],
    ]),
]

CASES = [(title, steps) for title, steps in GROUPS]

ACCEPTED = {
    "--describe": ("Blood answers --describe; Python Click has no such option", answers_describe("cli-anything-seaclip")),
    "interactive mode": ("Python opens its REPL; Blood refuses interactive mode", interactive_not_ported("cli-anything-seaclip")),
}

IO = {
    "plain": ["--version"], "json": ["--json", "--version"], "bad": ["--help=x"],
    "own": [
        {"name": "server error json stdout full", "args": ["--json", "--url", "http://127.0.0.1:1", "server", "health"], "out": "full", "exit": 120},
        {"name": "server error json stdout closed", "args": ["--json", "--url", "http://127.0.0.1:1", "server", "health"], "out": "closed", "exit": 1},
        {"name": "server error plain stderr full", "args": ["--url", "http://127.0.0.1:1", "server", "health"], "err": "full", "exit": 120},
        {"name": "server error plain stderr closed", "args": ["--url", "http://127.0.0.1:1", "server", "health"], "err": "closed", "exit": 120},
    ],
}
