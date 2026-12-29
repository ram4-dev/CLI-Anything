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
    extra = [f"{k}={v}" for k, v in sorted(os.environ.items()) if k in ("PM2_CASE", "BLOOD_EXTRA", "BLOOD_FOO")]
    print("5.4.2" + (" " + " ".join(extra) if extra else ""))
    sys.exit(0)
if mode == "logs":
    name = args[1]
    lines = 20
    if "--lines" in args:
        lines = int(args[args.index("--lines") + 1])
    if name == "nologs":
        sys.exit(0)
    if name == "badlogs":
        fail("[PM2][ERROR] no such process")
    # More than the stand-in cares to print: three lines and a note.
    count = lines if 0 <= lines <= 50 else (0 if lines < 0 else 3)
    print("".join(f"{name} log line {i} ñ\n" for i in range(count)), end="")
    sys.exit(0)
if mode == "flush":
    target = args[1] if len(args) > 1 else "all"
    print(f"[PM2] Flushed logs for {target}")
    sys.exit(0)
if mode == "save":
    Path(os.environ.get("FAKE_PM2_SAVED", "dump.pm2")).write_text(state_text(), encoding="utf8")
    print("[PM2] Successfully saved dump to " + os.environ.get("FAKE_PM2_SAVED", "dump.pm2"))
    sys.exit(0)
if mode == "startup":
    print("#!/bin/sh\n# pm2 startup for " + os.environ.get("USER", "user"))
    sys.exit(0)
if mode in ("start", "restart", "stop", "delete"):
    name = args[1] if len(args) > 1 else ""
    if name == "missing" or name.startswith("bad"):
        fail(f"[PM2][ERROR] Process or Namespace {name} not found")
    data = json.loads(state_text())
    if mode == "start":
        extra = args[3:] if len(args) > 3 else []
        given = extra[1] if len(extra) > 1 and extra[0] == "--name" else Path(name).stem
        data = [p for p in data if p.get("name") != given]
        data.append({"name": given, "pm_id": (max([p.get("pm_id", 0) for p in data] or [-1]) + 1), "monit": {"cpu": 0, "memory": 1024},
                     "pm2_env": {"status": "online", "restart_time": 0, "pm_uptime": 0, "pm_exec_path": name}})
        save(data)
        print(f"[PM2] Started {given}")
        sys.exit(0)
    found = [p for p in data if p.get("name") == name or str(p.get("pm_id")) == name]
    if not found:
        fail(f"[PM2][ERROR] Process or Namespace {name} not found")
    if mode == "restart":
        for p in found:
            p["pm2_env"]["status"] = "online"
            p["pm2_env"]["restart_time"] = p["pm2_env"].get("restart_time", 0) + 1
        print(f"[PM2] Restarted {name}")
    if mode == "stop":
        for p in found:
            p["pm2_env"]["status"] = "stopped"
        print(f"[PM2] Stopped {name}")
    if mode == "delete":
        data = [p for p in data if p not in found]
        print(f"[PM2] Deleted {name}")
    save(data)
    sys.exit(0)
fail(f"fake pm2: unknown command {mode!r}")
