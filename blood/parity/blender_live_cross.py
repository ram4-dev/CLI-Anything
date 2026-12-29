#!/usr/bin/env python3
"""Cross-checks the Blender live poller across wrappers, pip entry points and the Python harness.

Run with the isolated Python that has the harness in PYTHONPATH:
  tools/py.sh --pythonpath "$PWD/../blender/agent-harness" python parity/blender_live_cross.py
"""
import glob, json, os, pathlib, shutil, signal, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLOOD = ROOT / "dist" / "cli-anything-blender"
FAKE = ROOT / "parity" / "fake_blender"
BASE_PATH = os.environ.get("PATH", "/usr/bin:/bin")

box = pathlib.Path(tempfile.mkdtemp(prefix="blender-live-cross-"))
home = box / "home"; home.mkdir()
work = box / "work"; work.mkdir()
sessions = []
temps = []
failed = []

def check(what, ok):
    print(("✔" if ok else "✖"), what)
    if not ok: failed.append(what)

def env_with(*paths):
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["TMPDIR"] = str(box)
    env["LANG"] = "en_US.UTF-8"
    env["PYTHONPATH"] = str(ROOT.parent / "blender" / "agent-harness")
    env["PATH"] = ":".join([str(p) for p in paths] + ["/usr/bin", "/bin", BASE_PATH])
    return env

def cli(cmd, *args, env=None, cwd=work):
    p = subprocess.run([str(x) for x in cmd] + list(args), cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"{cmd} {args} exited {p.returncode}\n{p.stdout}\n{p.stderr}")
    return json.loads(p.stdout)

def blood(env, *args, project=None):
    a = ["--json"] + (["--project", str(project)] if project else []) + list(args)
    return cli([BLOOD], *a, env=env)

def python_cli(env, *args, project=None):
    a = ["--json"] + (["--project", str(project)] if project else []) + list(args)
    return cli([sys.executable, "-m", "cli_anything.blender.blender_cli"], *a, env=env)

def read_session(session_dir):
    return json.loads((pathlib.Path(session_dir) / "session.json").read_text())

def alive(pid):
    try:
        os.kill(int(pid), 0)
    except (ProcessLookupError, ValueError, TypeError):
        return False
    except PermissionError:
        return True
    try:
        state = pathlib.Path(f"/proc/{int(pid)}/stat").read_text().rsplit(")", 1)[1].split()[0]
        return state not in ("Z", "X")
    except OSError:
        return True

def pollers(session_dir):
    out = subprocess.run(["ps", "-ax", "-o", "pid=,command="], capture_output=True, text=True).stdout
    found = []
    for line in out.splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) != 2: continue
        pid, command = parts
        if f"preview live monitor --session-dir {session_dir}" in command and pathlib.Path(command.split()[0]).name != "sh":
            found.append(int(pid))
    return found

def start_marker(pid):
    try:
        stat = pathlib.Path(f"/proc/{int(pid)}/stat").read_text()
        return stat.rsplit(")", 1)[1].split()[19]
    except OSError:
        pass
    p = subprocess.run(["/bin/ps", "-ww", "-p", str(int(pid)), "-o", "lstart="], capture_output=True, text=True,
                       env={"TZ": "UTC0", "LC_ALL": "C", "LANG": "C"})
    return p.stdout.strip() if p.returncode == 0 else ""

def forget_processes():
    for d in sessions:
        try:
            poller = read_session(d).get("poller", {})
            pid = poller.get("pid")
            stored = poller.get("process_start")
            if pid and stored and alive(pid) and start_marker(pid) == stored:
                os.kill(int(pid), signal.SIGKILL)
        except Exception:
            pass
    for c in temps:
        if c.poll() is None:
            c.kill()
            c.wait()

try:
    fake_base = [FAKE]
    # P5: a wrapper without exec, stopping while a slow render is still running.
    slow = box / "slow_fake"; slow.mkdir()
    (slow / "blender").write_text("#!/bin/sh\n[ \"$1\" = --version ] && { echo Blender 5.3.1; exit 0; }\nsleep 4\nout=$(sed -n \"s/^scene.render.filepath = '\\\\(.*\\\\)'$/\\\\1/p\" \"$3\")\ncp \"$3\" \"$out\"\n")
    (slow / "blender").chmod(0o755)
    nonexec = box / "nonexec"; nonexec.mkdir()
    (nonexec / "cli-anything-blender").write_text(f"#!/bin/sh\nsleep 0.05\n\"{BLOOD}\" \"$@\"\n")
    (nonexec / "cli-anything-blender").chmod(0o755)
    env = env_with(slow, nonexec)
    blood(env, "scene", "new", "-n", "P5", "-o", "p5.json")
    started = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "r5"), project=work / "p5.json")
    d5 = started["_session_dir"]; sessions.append(d5)
    obj = json.loads((work / "p5.json").read_text()); obj["name"] = "P5 changed"; (work / "p5.json").write_text(json.dumps(obj))
    time.sleep(0.7)
    during = blood(env, "preview", "live", "status", "--root-dir", str(box / "r5"), project=work / "p5.json")
    stopped = blood(env, "preview", "live", "stop", "--root-dir", str(box / "r5"), project=work / "p5.json")
    check("non-exec wrapper: running during render and stop terminates", during["poller"]["running"] is True and stopped["poller"]["terminated"] is True)
    time.sleep(5.2)
    after = blood(env, "preview", "live", "status", "--root-dir", str(box / "r5"), project=work / "p5.json")
    check("non-exec wrapper: stop survives the render and the poller is gone", after["status"] == "stopped" and after["poller"]["running"] is False and not alive(during["poller"]["pid"]))

    # P1: three starts with the non-exec wrapper leave one poller.
    env = env_with(FAKE, nonexec)
    blood(env, "scene", "new", "-n", "P1", "-o", "p1.json")
    starts = [blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "r1"), project=work / "p1.json") for _ in range(3)]
    d1 = starts[0]["_session_dir"]; sessions.append(d1)
    time.sleep(0.4)
    ps1 = pollers(d1)
    st1 = blood(env, "preview", "live", "status", "--root-dir", str(box / "r1"), project=work / "p1.json")
    sp1 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "r1"), project=work / "p1.json")
    time.sleep(0.3)
    check("non-exec wrapper: three starts leave one poller and stop ends it", len(ps1) == 1 and st1["poller"]["running"] is True and sp1["poller"]["terminated"] is True and not pollers(d1))

    # Exec wrapper and pip-style entry point: three starts each leave one poller.
    ex = box / "execbin"; ex.mkdir()
    (ex / "cli-anything-blender").write_text(f"#!/bin/sh\nexec \"{BLOOD}\" \"$@\"\n"); (ex / "cli-anything-blender").chmod(0o755)
    pipbin = box / "pipbin"; pipbin.mkdir()
    (pipbin / "cli-anything-blender").write_text(f"#!{sys.executable}\nimport sys\nfrom cli_anything.blender.blender_cli import cli\nif __name__ == '__main__': sys.exit(cli())\n")
    (pipbin / "cli-anything-blender").chmod(0o755)
    for label, bins in (("exec wrapper", ex), ("pip entry point", pipbin)):
        env = env_with(FAKE, bins)
        proj = work / f"{label.split()[0]}.json"
        blood(env, "scene", "new", "-n", label, "-o", proj.name)
        first = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / ("r-" + label.split()[0])), project=proj)
        d = first["_session_dir"]; sessions.append(d)
        for _ in range(2):
            blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / ("r-" + label.split()[0])), project=proj)
        time.sleep(0.4)
        count = len(pollers(d))
        st = blood(env, "preview", "live", "status", "--root-dir", str(box / ("r-" + label.split()[0])), project=proj)
        sp = blood(env, "preview", "live", "stop", "--root-dir", str(box / ("r-" + label.split()[0])), project=proj)
        time.sleep(0.3)
        check(f"{label}: three starts leave one poller", count == 1 and st["poller"]["running"] is True and sp["poller"]["terminated"] is True and not pollers(d))

    # A stale process_start is nothing: stop doesn't warn, start launches a fresh poller, the foreign sleep stays.
    env = env_with(FAKE)
    blood(env, "scene", "new", "-n", "STALE", "-o", "stale.json")
    st0 = blood(env, "preview", "live", "start", "--mode", "manual", "--root-dir", str(box / "rst"), project=work / "stale.json")
    dst = st0["_session_dir"]; sessions.append(dst)
    foreign = subprocess.Popen(["/bin/sleep", "30"]); temps.append(foreign)
    sj = read_session(dst)
    sj["status"] = "active"; sj["live_mode"] = "poll"
    sj["poller"] = {"pid": foreign.pid, "running": False, "spawned_at": "2026-01-01T00:00:00Z", "command": ["/bin/sleep", "30"], "log_path": str(pathlib.Path(dst) / "poller.log"), "process_start": "12345"}
    (pathlib.Path(dst) / "session.json").write_text(json.dumps(sj, indent=2) + "\n")
    stop_stale = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rst"), project=work / "stale.json")
    warned = "warning" in stop_stale
    (pathlib.Path(dst) / "session.json").write_text(json.dumps({**sj, "status": "active"}, indent=2) + "\n")
    started_stale = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "rst"), project=work / "stale.json")
    time.sleep(0.3)
    st_stale = blood(env, "preview", "live", "status", "--root-dir", str(box / "rst"), project=work / "stale.json")
    sp_stale = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rst"), project=work / "stale.json")
    time.sleep(0.3)
    check("stale start marker: stop doesn't warn, start launches a new poller, foreign process untouched",
          not warned and stop_stale["poller"]["terminated"] is False and alive(foreign.pid) and st_stale["poller"]["running"] is True
          and sp_stale["poller"]["terminated"] is True and not pollers(dst) and alive(foreign.pid))
    foreign.terminate(); foreign.wait()

    # 12 simultaneous starts, ten rounds: always one poller.
    env = env_with(FAKE)
    blood(env, "scene", "new", "-n", "RACE", "-o", "race.json")
    race_ok = True
    for r in range(10):
        root = box / f"rrace-{r}"
        procs = [subprocess.Popen([str(BLOOD), "--json", "--project", "race.json", "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root)], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(12)]
        outs = [p.communicate(timeout=60) for p in procs]
        if any(p.returncode != 0 for p in procs): race_ok = False; break
        d = json.loads(outs[0][0])["_session_dir"]; sessions.append(d)
        time.sleep(0.4)
        count = len(pollers(d))
        st = blood(env, "preview", "live", "status", "--root-dir", str(root), project=work / "race.json")
        sp = blood(env, "preview", "live", "stop", "--root-dir", str(root), project=work / "race.json")
        if count != 1 or st["poller"]["running"] is not True or sp["poller"]["terminated"] is not True:
            race_ok = False; break
        time.sleep(0.15)
        if pollers(d): race_ok = False; break
    check("12 simultaneous starts in 10 rounds leave one poller each", race_ok)

    # P2: a Python-started poller counts as busy for Blood, isn't signalled, and Python keeps process_start.
    env = env_with(FAKE)
    python_cli(env, "scene", "new", "-n", "P2", "-o", "p2.json")
    py_start = python_cli(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "r2"), project=work / "p2.json")
    d2 = py_start["_session_dir"]; sessions.append(d2)
    py_pid = read_session(d2)["poller"]["pid"]
    blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "r2"), project=work / "p2.json")
    time.sleep(0.3)
    s2 = read_session(d2)
    busy = len(pollers(d2)) == 1 and s2["poller"]["pid"] == py_pid and "process_start" not in s2["poller"]
    stopped2 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "r2"), project=work / "p2.json")
    check("Python poller: Blood counts it as busy, doesn't spawn or signal it, and warns on stop",
          busy and stopped2["poller"]["terminated"] is False and "not signalled" in stopped2.get("warning", "") and alive(py_pid))
    time.sleep(0.6)
    check("Python poller: leaves after seeing the stopped session", not alive(py_pid))

    # Python rewrite keeps Blood's process_start.
    env = env_with(FAKE)
    blood(env, "scene", "new", "-n", "KEEP", "-o", "keep.json")
    b_start = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "rk"), project=work / "keep.json")
    dk = b_start["_session_dir"]; sessions.append(dk)
    before = read_session(dk)["poller"].get("process_start")
    python_cli(env, "preview", "live", "push", "--root-dir", str(box / "rk"), project=work / "keep.json")
    after = read_session(dk)["poller"].get("process_start")
    stk = blood(env, "preview", "live", "status", "--root-dir", str(box / "rk"), project=work / "keep.json")
    spk = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rk"), project=work / "keep.json")
    time.sleep(0.3)
    check("Python live push keeps Blood's process_start", before is not None and before == after and stk["poller"]["running"] is True and spk["poller"]["terminated"] is True and not pollers(dk))
finally:
    forget_processes()
    shutil.rmtree(box, ignore_errors=True)
sys.exit(bool(failed))
