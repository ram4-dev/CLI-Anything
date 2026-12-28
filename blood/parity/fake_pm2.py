"""Stands in for the `pm2` command, so parity proves the arguments, the answers and the errors reach both ports unchanged.

`jlist` prints pm2-state.json from the working folder (seeded on first use with two processes, one of them stopped and
with an uptime fixed at 1d 1h from now); the cases write that file to make it answer anything. The rest of the commands
are answered below as the harness reads them, so multi-step jobs can be compared."""
import json, os, sys, time
from pathlib import Path

STATE = Path(os.environ.get("FAKE_PM2_STATE", "pm2-state.json"))
args = sys.argv[1:]
mode = args[0] if args else ""


def seed():
    now = int(time.time() * 1000)
    return [
        {"name": "api", "pm_id": 0, "pid": 4321, "monit": {"cpu": 0, "memory": 0},
         "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": 0, "pm_exec_path": "/srv/api/index.js", "pm_cwd": "/srv/api",
                     "exec_interpreter": "node", "exec_mode": "fork_mode", "node_version": "22.1.0"}},
        {"name": "ñandú 🗺️", "pm_id": 1, "pid": 9876, "monit": {"cpu": 12.5, "memory": 123456789},
         "pm2_env": {"status": "stopped", "restart_time": 3, "pm_uptime": now - 90061000, "pm_exec_path": "/srv/web/server.py", "pm_cwd": "/srv/web",
                     "exec_interpreter": "python3", "exec_mode": "cluster_mode", "node_version": "N/A"}},
    ]


def state_text():
    if not STATE.exists():
        STATE.write_text(json.dumps(seed(), ensure_ascii=False, indent=1), encoding="utf8")
    return STATE.read_text(encoding="utf8")


def save(data):
    STATE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")


def fail(message, code=1):
    print(message, file=sys.stderr)
    sys.exit(code)


if mode == "jlist":
    print(state_text())
    sys.exit(0)
if mode == "--version" or mode == "-v":
    print("5.4.2")
    sys.exit(0)
if mode == "logs":
    name = args[1]
    lines = 20
    if "--lines" in args:
        lines = int(args[args.index("--lines") + 1])
    print("".join(f"{name} log line {i} ñ\n" for i in range(max(0, lines))))
    sys.exit(0)
if mode in ("start", "restart", "stop", "delete", "flush", "save", "startup"):
    fail(f"[PM2][ERROR] {mode} is not answered by the stand-in yet")
fail(f"fake pm2: unknown command {mode!r}")
