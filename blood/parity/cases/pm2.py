"""The pm2 binary is a stand-in, parity/fake_pm2.py, found as `pm2` in PATH; it answers jlist from pm2-state.json in
the working folder, which the cases write."""
import atexit, pathlib, shutil, sys, tempfile

BIN = pathlib.Path(tempfile.mkdtemp(prefix="fake-pm2-", dir="/tmp"))
atexit.register(shutil.rmtree, BIN)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_pm2.py"
(BIN / "pm2").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{FAKE}" "$@"\n')
(BIN / "pm2").chmod(0o755)
# Two folders with something called pm2 that can't be run.
for name, make in (("denied", lambda p: p.write_text("#!/bin/sh\nexit 0\n")), ("folder", lambda p: p.mkdir())):
    (BIN / name).mkdir()
    make(BIN / name / "pm2")
# Folders whose pm2 can be found but not started, and ones whose output isn't UTF-8.
for name, body, mode in (
    ("noexec", b"#!/bin/sh\necho hi\n", 0o644),
    ("badelf", b"\x7fELFjunk\n", 0o755),
    ("badshebang", b"#!/nonexistent/interp\n", 0o755),
    ("badout", b'#!/bin/sh\nprintf "abc\\377def"\n', 0o755),
    ("baderr", b'#!/bin/sh\nprintf ok; printf "\\376" >&2\n', 0o755),
    ("silent", b"#!/bin/sh\nexit 0\n", 0o755),
    ("fails", b"#!/bin/sh\necho boom >&2\nexit 3\n", 0o755),
):
    (BIN / name).mkdir()
    (BIN / name / "pm2").write_bytes(body)
    (BIN / name / "pm2").chmod(mode)
(BIN / "dangling").mkdir()
(BIN / "dangling" / "pm2").symlink_to("/nonexistent/interp")
# An empty folder: only the machine's own /usr/bin and /bin remain.
EMPTY = BIN / "empty"
EMPTY.mkdir()
PATH = f"{BIN}:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"
both = lambda *a: [list(a), ["--json", *a]]

MASKS = [(r'"pm_uptime": \d{10,}', '"pm_uptime": <UPTIME>')]
SOLO = '[{"pm_id": 3, "name": "añ 🙂", "monit": {"cpu": 1e2, "memory": 1024}, "pm2_env": {"status": "online", "restart_time": 7, "pm_uptime": 0}}]'

CASES = [
    ("help", [["--help"], ["process", "--help"], ["process", "list", "--help"], ["--json", "--help"], ["--help", "--json"]]),
    ("usage", [["nope"], ["repl"], ["process"], ["process", "--json"], ["process", "list", "x"], ["process", "list", "--json"], ["--json", "process"]]),
    ("interactive", [[], ["--json"], ["--json", "--json"]]),
    ("process list", both("process", "list")),
    ("process list answers", [
        ("write", "pm2-state.json", "[]\n"), *both("process", "list"),
        ("write", "pm2-state.json", '{"not": "a list"}\n'), *both("process", "list"),
        ("write", "pm2-state.json", "not json\n"), *both("process", "list"),
        ("write", "pm2-state.json", '[1, "x"]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"name": "solo"}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", SOLO + "\n"), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "x", "monit": {"cpu": NaN, "memory": 1023.9}, "pm2_env": {"status": "online", "restart_time": 1, "pm_uptime": 0}}]\n'), *both("process", "list"),
        ("write", "pm2-state.json", '[{"pm_id": 1, "name": "x", "monit": {"cpu": 1, "memory": 1048576}, "pm2_env": {"status": "online", "restart_time": 1, "pm_uptime": 5}}]\n'), *both("process", "list"),
    ]),
    ("without pm2", [
        ("env", {"PATH": str(EMPTY)}), ["process", "list"], ["--json", "process", "list"],
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{EMPTY}"}), ["process", "list"],
        ("env", {"PATH": ""}), ["process", "list"],
        ("env", {"PATH": f"{BIN}/denied"}), ["process", "list"],
        ("env", {"PATH": f"{BIN}/folder"}), ["process", "list"],
    ]),
    ("process describe", [
        *both("process", "describe", "api"), *both("process", "describe", "1"), *both("process", "describe", "ñandú 🗺️"),
        *both("process", "describe", "nope"), *both("process", "describe", ""), *both("process", "describe", "0"),
        ("write", "pm2-state.json", '[{"pm_id": 2, "name": "solo", "pid": null, "monit": {"cpu": 0.5, "memory": 2048}, "pm2_env": {"status": "errored", "restart_time": 2, "pm_uptime": 0}}]\n'),
        *both("process", "describe", "solo"), *both("process", "describe", "2"),
        ("write", "pm2-state.json", '[{"name": "sinid"}]\n'), *both("process", "describe", "sinid"),
    ]),
    ("process metrics", [
        *both("process", "metrics"),
        ("write", "pm2-state.json", "[]\n"), *both("process", "metrics"),
        ("write", "pm2-state.json", SOLO + "\n"), *both("process", "metrics"),
        ("write", "pm2-state.json", '[{"name": "m", "monit": {"memory": 1048576}}]\n'), *both("process", "metrics"),
    ]),
    ("lifecycle", [
        *both("lifecycle", "start", "app.js"),
        *both("lifecycle", "start", "app.js", "--name", "api2"),
        *both("lifecycle", "start", "app.js", "--name", ""),
        *both("lifecycle", "start", ""),
        *both("lifecycle", "restart", "api"), *both("lifecycle", "restart", "1"), *both("lifecycle", "restart", "nope"),
        *both("lifecycle", "stop", "api"), *both("lifecycle", "stop", "ñandú 🗺️"), *both("lifecycle", "stop", "missing"),
        *both("lifecycle", "delete", "api2"), *both("lifecycle", "delete", "1"), *both("lifecycle", "delete", "missing"),
        *both("lifecycle", "start", "--name", "x"), *both("lifecycle", "stop"),
        ["lifecycle", "restart", "api", "--json"],
    ]),
    ("logs", [
        *both("logs", "view", "api"), *both("logs", "view", "api", "--lines", "3"), *both("logs", "view", "api", "--lines", "0"),
        *both("logs", "view", "api", "--lines", "-2"), *both("logs", "view", "nologs"), *both("logs", "view", "badlogs"),
        *both("logs", "view", "api", "--lines", "x"), *both("logs", "view", "api", "--lines", "1.5"), *both("logs", "view", "api", "--lines"),
        *both("logs", "view", "ñandú 🗺️", "--lines", "1"), *both("logs", "view"),
        *both("logs", "flush"), *both("logs", "flush", "api"), *both("logs", "flush", ""), *both("logs", "flush", "a", "b"),
    ]),
    ("system", [
        *both("system", "version"), *both("system", "save"), *both("system", "startup"),
        ("write", "pm2-state.json", "[]\n"), *both("system", "save"),
        ("env", {"PATH": "/nonexistent"}), *both("system", "version"), *both("system", "save"), *both("system", "startup"),
        ("env", {"PATH": f"{BIN}:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}),
    ]),
    ("a pm2 that can't start", [
        *[step for name in ("noexec", "badelf", "badshebang", "dangling") for step in (
            ("env", {"PATH": f"{BIN}/{name}"}), ["process", "list"], ["--json", "process", "list"], ["system", "version"])],
    ]),
    ("a pm2 that can't be read", [
        ("env", {"PATH": f"{BIN}/badout"}), *both("process", "list"), *both("system", "version"),
        ("env", {"PATH": f"{BIN}/baderr"}), *both("process", "list"),
    ]),
    ("a pm2 that says nothing or fails", [
        ("env", {"PATH": f"{BIN}/silent"}), *both("process", "list"), *both("system", "version"), *both("system", "save"),
        ("env", {"PATH": f"{BIN}/fails"}), *both("process", "list"), *both("lifecycle", "restart", "x"), *both("logs", "view", "x"), *both("system", "version"), *both("system", "save"), *both("system", "startup"),
    ]),
    ("--describe", [["--describe"]]),
]

ACCEPTED = {
    "interactive": "not ported",
    "--describe": "Blood answers its own description; Python has no such option",
}
