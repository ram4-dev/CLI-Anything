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
    elif path == "lock.db":
        c.execute("CREATE TABLE agents (id INTEGER PRIMARY KEY, name TEXT, role TEXT, status TEXT, current_issue_id TEXT, last_completed_at TEXT, last_error TEXT, created_at TEXT, updated_at TEXT)")
        c.execute("INSERT INTO agents VALUES (1, 'triage', 'triage', 'idle', NULL, NULL, NULL, '2026-01-01', '2026-01-02 03:04:05')")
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

BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-seaclip"
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "seaclip" / "agent-harness"
RUN_CLI = """#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  PYTHONPATH="$PYTHONPATH:__HARNESS__" exec "__PYTHON__" -c "import sys; sys.argv[0]='cli-anything-seaclip'; from cli_anything.seaclip.seaclip_cli import main; main()" "$@"
else
  exec "__BLOOD__" "$@"
fi
""".replace("__HARNESS__", str(HARNESS)).replace("__BLOOD__", str(BLOOD)).replace("__PYTHON__", sys.executable)

# Runs the CLI with stdout on a pty so ReplSkin thinks it is a terminal, and writes the raw bytes it saw.
TTY_RUN = r"""import os, pty, subprocess, sys
out_file = sys.argv[1]
master, slave = pty.openpty()
p = subprocess.Popen(["./run-cli.sh", *sys.argv[2:]], stdin=subprocess.DEVNULL, stdout=slave, stderr=subprocess.PIPE)
os.close(slave)
chunks = []
while True:
    try:
        data = os.read(master, 65536)
    except OSError:
        break
    if not data:
        break
    chunks.append(data)
err = p.stderr.read()
rc = p.wait()
with open(out_file, "wb") as f:
    f.write(b"rc=%d\n" % rc + b"".join(chunks) + b"\n--err--\n" + err)
"""

# Sends SIGINT once the server reports it received the slow request, with the disposition inherited from the parent.
CTRL_SRC = r"""import json, os, signal, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path
out_file, mode, url = sys.argv[1], sys.argv[2], sys.argv[3]
def pre():
    if mode == "ignore":
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    else:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
parsed = urllib.parse.urlsplit(url)
state_url = f"{parsed.scheme}://{parsed.netloc}/__state"
def slow_count():
    with urllib.request.urlopen(state_url, timeout=2) as r:
        return json.loads(r.read().decode("utf-8")).get("slow_received", 0)
before = slow_count()
args = ["./run-cli.sh", "--url", url, *sys.argv[4:]]
proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, preexec_fn=pre)
deadline = time.time() + 15
seen = False
while time.time() < deadline:
    if slow_count() > before:
        seen = True
        break
    if proc.poll() is not None:
        break
    time.sleep(0.01)
if not seen:
    proc.kill()
    out, err = proc.communicate()
    Path(out_file).write_text(f"rc={proc.returncode}\n" + f"out={out!r}\n" + f"err={err!r}\n" + "saw_slow=False\n")
    raise SystemExit("the slow request never reached the server")
t0 = time.time()
os.kill(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=10)
    dt = time.time() - t0
except subprocess.TimeoutExpired:
    proc.kill()
    out, err = proc.communicate()
    dt = None
Path(out_file).write_text(f"rc={proc.returncode}\n" + f"out={out!r}\n" + f"err={err!r}\n" + f"aborted_fast={dt is not None and dt < 0.7}\n" + "saw_slow=True\n")
"""

LOCK_DB_SRC = r"""import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.execute("BEGIN EXCLUSIVE")
print("locked", flush=True)
sys.stdin.read()
c.rollback()
c.close()
"""

# Sends SIGINT once the CLI is in SQLite's busy wait; closes the holder's stdin so it rolls back and closes.
CTRL_DB_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
out_file, db, url = sys.argv[1], sys.argv[2], sys.argv[3]
proc = None
holder = subprocess.Popen([sys.executable, "lock_db.py", db], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def stop_holder():
    if holder.poll() is None:
        try:
            holder.stdin.close()
        except OSError:
            pass
        try:
            holder.wait(timeout=10)
        except subprocess.TimeoutExpired:
            holder.kill()
            holder.wait()
    if holder.stdout is not None:
        holder.stdout.close()
    return holder.returncode
try:
    if holder.stdout.readline().strip() != "locked":
        raise SystemExit("the lock holder did not take the lock")
    env = dict(os.environ, SEACLIP_DB=db)
    proc = subprocess.Popen(["./run-cli.sh", "--url", url, "agent", "list"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            stdin=subprocess.DEVNULL, env=env, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    has_proc = os.path.isdir("/proc")
    def waiting(pid):
        # The CLI is inside sqlite's busy wait (nanosleep / clock_nanosleep), not still starting up.
        try:
            return open(f"/proc/{pid}/syscall").read().split()[0] in ("35", "115", "230")
        except OSError:
            return False
    deadline = time.time() + 15
    hits = 0
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        if has_proc:
            hits = hits + 1 if waiting(proc.pid) else 0
            if hits >= 3:
                break
            time.sleep(0.01)
        else:
            time.sleep(1.0)
            break
    if proc.poll() is not None or (has_proc and hits < 3):
        proc.kill()
        out, err = proc.communicate()
        Path(out_file).write_text(f"rc={proc.returncode}\n" + f"out={out!r}\n" + f"err={err!r}\n")
        raise SystemExit("the CLI never reached the database wait")
    os.kill(proc.pid, signal.SIGINT)
    try:
        out, err = proc.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
    Path(out_file).write_text(f"rc={proc.returncode}\n" + f"out={out!r}\n" + f"err={err!r}\n")
finally:
    if proc is not None and proc.poll() is None:
        proc.kill()
        proc.wait()
    rc = stop_holder()
    if rc != 0:
        raise SystemExit(f"the lock holder exited with {rc}")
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
        ["--json", "--url", "http://[::1]:1", "issue", "list"],
        ["--url", "http://[::1]:1", "server", "health"],
        ["--url", "http://127.0.0.1:1/p?q=1", "issue", "list", "--status", "x"],
        ["--json", "--url", "http://127.0.0.1:1/p?q=1", "issue", "list", "--status", "x"],
        ["--url", "http://127.0.0.1:1?x", "issue", "list", "--status", "x"],
        ["--url", "http://127.0.0.1:1#frag", "server", "health"],
        ["--url", "http://127.0.0.1:1#frag", "issue", "list", "--status", "x"],
        ["--url", "http://127.0.0.1:1", "issue", "move", "a b?c#d", "--column", "done"],
        ["--json", "--url", "http://127.0.0.1:1", "issue", "move", "a b?c#d", "--column", "done"],
        ["--url", "http://127.0.0.1:1", "issue", "status", "a b?c#d", "--set", "done"],
        ["--url", "http://127.0.0.1:1", "issue", "delete", "ñ"],
        ["--json", "--url", "http://127.0.0.1:1", "pipeline", "status", "--issue", "a b?c#d"],
        ["--url", "http://127.0.0.1:1", "scheduler", "sync", "a b?c#d"],
        ["--url", "http://usuario:secreto@127.0.0.1:1/p?q=1", "issue", "list", "--status", "x"],
        ["--json", "--url", "http://usuario:secreto@127.0.0.1:1/p?q=1", "issue", "list", "--status", "x"],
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
    ("terminal codes from the server", [
        *both(*M("ansi"), "server", "health"),
        *both(*M("ansi"), "issue", "list"),
    ]),
    ("colored terminal bytes", [
        ("write", "tty_run.py", TTY_RUN),
        ("write", "run-cli.sh", RUN_CLI),
        ("sh", 'chmod +x run-cli.sh && python3 tty_run.py table.out --url "' + P + '" issue list'),
        ("sh", 'python3 tty_run.py ansi.out --url "' + P + '/ansi" server health'),
        ("sh", 'python3 tty_run.py ansi-table.out --url "' + P + '/ansi" issue list'),
        ("sh", 'python3 tty_run.py error.out --url http://127.0.0.1:1 server health'),
        ("env", {"NO_COLOR": "\udcff"}),
        ("sh", 'python3 tty_run.py nocolor.out --url "' + P + '" issue list'),
        ("env", {"NO_COLOR": ""}),
        ("env", {"CLI_ANYTHING_NO_COLOR": "\udcff"}),
        ("sh", 'python3 tty_run.py nocolor-cli.out --url "' + P + '" issue list'),
        ("env", {"CLI_ANYTHING_NO_COLOR": ""}),
    ]),
    ("non-UTF-8 environment", [
        ("env", {"SEACLIP_URL": P + "/echo/health#\udcff"}),
        *both("server", "health"),
        ("env", {"SEACLIP_URL": P}),
    ]),
    ("ctrl-c aborts a waiting request", [
        ("write", "run-cli.sh", RUN_CLI),
        ("sh", "chmod +x run-cli.sh"),
        ("write", "ctrl.py", CTRL_SRC),
        ("sh", f'"{sys.executable}" ctrl.py plain.txt default "{P}/slow" server health'),
        ("sh", f'"{sys.executable}" ctrl.py json.txt default "{P}/slow" --json server health'),
        ("sh", f'"{sys.executable}" ctrl.py ignored.txt ignore "{P}/slow" server health'),
        ("sh", f'"{sys.executable}" ctrl.py ignored-json.txt ignore "{P}/slow" --json server health'),
    ]),
    ("ctrl-c during a locked database", [
        ("write", "make_db.py", MAKE_DB),
        ("write", "run-cli.sh", RUN_CLI),
        ("sh", "chmod +x run-cli.sh"),
        ("write", "lock_db.py", LOCK_DB_SRC),
        ("write", "ctrl_db.py", CTRL_DB_SRC),
        ("sh", f'"{sys.executable}" ctrl_db.py locked.txt lock.db "{P}"'),
    ]),
    ("query strings and request bodies", [
        *both(*M("echo"), "issue", "list", "--status", "backlog", "--priority", "ñ 🗺️", "--search", "a b&c=d/e", "--limit", "2"),
        *both(*M("echo"), "issue", "list", "--limit", "99999999999999999999"),
        *both(*M("echo"), "issue", "list", "--limit", "-99999999999999999999"),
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
        ("sh", "python3 make_db.py missing_\ufffd.db"),
        ("env", {"SEACLIP_DB": "missing_\udcff.db"}),
        *both("--url", P, "agent", "list"),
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
        *both("--url", P, "activity", "list", "--limit", "99999999999999999999"),
        *both("--url", P, "activity", "list", "--limit", "-99999999999999999999"),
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
