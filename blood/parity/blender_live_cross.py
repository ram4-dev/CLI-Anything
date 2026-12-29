#!/usr/bin/env python3
"""Cross-checks the Blender live poller across wrappers, pip entry points and the Python harness.

Run with the isolated Python that has the harness in PYTHONPATH:
  tools/py.sh --pythonpath "$PWD/../blender/agent-harness" python parity/blender_live_cross.py

A SIGKILL of this script (for example its memory or time cap) skips its cleanup: the `blender-live-cross-*`
folder under TMPDIR (or the system temp folder) stays, and any poller it started may keep running. A SIGTERM
cleans both. The script does not sweep folders left by earlier runs.
"""
import concurrent.futures, glob, json, os, pathlib, shutil, signal, subprocess, sys, tempfile, time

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

import atexit
_cleaned = False
def cleanup_box():
    global _cleaned
    if _cleaned: return
    _cleaned = True
    try:
        forget_processes()
    finally:
        shutil.rmtree(box, ignore_errors=True)

def _on_term(signum, frame):
    try:
        cleanup_box()
    finally:
        os._exit(128 + signum)
signal.signal(signal.SIGTERM, _on_term)
atexit.register(cleanup_box)

def check(what, ok, detail=""):
    print(("✔" if ok else "✖"), what, detail if not ok else "")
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

def ric(cmd, *args, env=None):
    p = subprocess.run([str(x) for x in cmd] + list(args), cwd=work, env=env, capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr

def blood_raw(env, *args, project=None):
    a = ["--json"] + (["--project", str(project)] if project else []) + list(args)
    return ric([BLOOD], *a, env=env)

def python_raw(env, *args, project=None):
    a = ["--json"] + (["--project", str(project)] if project else []) + list(args)
    return ric([sys.executable, "-m", "cli_anything.blender.blender_cli"], *a, env=env)

def blood(env, *args, project=None):
    rc, out, err = blood_raw(env, *args, project=project)
    if rc != 0: raise RuntimeError(f"blood {args} exited {rc}\n{out}\n{err}")
    return json.loads(out)

def python_cli(env, *args, project=None):
    rc, out, err = python_raw(env, *args, project=project)
    if rc != 0: raise RuntimeError(f"python {args} exited {rc}\n{out}\n{err}")
    return json.loads(out)

def read_session(session_dir):
    path = pathlib.Path(session_dir) / "session.json"
    last = None
    for _ in range(600):
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, OSError) as exc:
            last = exc
            time.sleep(0.005)
    raise last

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
            stored_pid = poller.get("process_start_pid")
            stored = poller.get("process_start")
            if pid and stored_pid == pid and stored and alive(pid) and start_marker(pid) == stored:
                os.kill(int(pid), signal.SIGKILL)
                continue
            if pid and alive(pid) and is_poller_for_pid(pid, d):
                os.kill(int(pid), signal.SIGKILL)
        except Exception:
            pass
    for c in temps:
        try:
            if c.poll() is None:
                c.kill()
                c.wait()
        except Exception:
            pass

def wait_no_pollers(session_dir, timeout=1.5):
    end = time.time() + timeout
    while time.time() < end:
        if not pollers(session_dir):
            return True
        time.sleep(0.03)
    return not pollers(session_dir)

def turn_sequences(only_sample):
    impls = ("python", "blood")
    actions = ("start", "stop", "status")
    all_seqs = [( (i1, a1), (i2, a2), (i3, a3) ) for i1 in impls for i2 in impls for i3 in impls
                for a1 in actions for a2 in actions for a3 in actions]
    if not only_sample:
        return all_seqs
    # Fixed sample in verify.sh; the full 216 run with --all-turns.
    picks = [
        (("blood","start"),("blood","stop"),("python","start")),
        (("blood","start"),("blood","stop"),("python","start"))[:2] + (("blood","status"),),
        (("blood","start"),("python","start"),("blood","stop")),
        (("python","start"),("blood","status"),("blood","stop")),
        (("python","start"),("blood","start"),("python","stop")),
        (("blood","start"),("python","stop"),("python","start")),
        (("python","start"),("python","stop"),("blood","start")),
        (("blood","start"),("python","status"),("python","stop")),
        (("blood","start"),("blood","stop"),("blood","start")),
        (("python","start"),("blood","stop"),("blood","status")),
        (("blood","start"),("python","start"),("python","status")),
        (("blood","stop"),("python","start"),("blood","start")),
    ]
    return list(dict.fromkeys(picks))

def is_poller_for_pid(pid, session_dir):
    try:
        raw = pathlib.Path(f"/proc/{int(pid)}/cmdline").read_bytes()
        args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
    except OSError:
        return False
    n = len(args)
    return n >= 5 and args[n - 5:n] == ["preview", "live", "monitor", "--session-dir", session_dir]

def record_state(session_dir, poller):
    pid = poller.get("pid")
    if not pid or not alive(pid):
        return "Dead"
    stored = poller.get("process_start")
    marker_pid = poller.get("process_start_pid")
    if isinstance(stored, str) and stored and marker_pid == pid:
        return "Ours" if start_marker(pid) == stored else "Reused"
    return "Ours" if is_poller_for_pid(pid, session_dir) else "Unmarked"

def record_running(impl, poller, session_dir=None):
    pid = poller.get("pid")
    if impl == "python":
        return bool(pid and alive(pid))
    if session_dir is None:
        return bool(pid and alive(pid) and str(poller.get("process_start_pid")) == str(pid)
                    and isinstance(poller.get("process_start"), str) and poller.get("process_start") == start_marker(pid))
    return record_state(session_dir, poller) == "Ours"

def run_turn_sequence(idx, seq):
    env = env_with(FAKE)
    root = box / f"turns-{idx}"
    proj = work / "turns.json"
    session_dir = None
    problems = []
    for step, (impl, action) in enumerate(seq):
        pre_running = None
        if session_dir:
            try: pre_running = record_running(impl, read_session(session_dir).get("poller", {}), session_dir)
            except Exception: pre_running = None
        if action == "start":
            args = ["preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root)]
        elif action == "stop":
            args = ["preview", "live", "stop", "--root-dir", str(root)]
        else:
            args = ["preview", "live", "status", "--root-dir", str(root)]
        fn = python_raw if impl == "python" else blood_raw
        rc, out, err = fn(env, *args, project=proj)
        data = None
        if rc == 0 and out.strip():
            try: data = json.loads(out)
            except Exception: problems.append(f"step {step} {impl} {action}: bad json")
        if action == "start" and data and data.get("_session_dir"):
            session_dir = data["_session_dir"]
        if action == "start":
            time.sleep(0.03)
        if session_dir:
            count = len(pollers(session_dir))
            if count > 1:
                problems.append(f"step {step} {impl} {action}: {count} pollers")
            if action == "status" and rc == 0 and data is not None:
                post_running = record_running(impl, read_session(session_dir).get("poller", {}), session_dir)
                running = data.get("poller", {}).get("running") if isinstance(data.get("poller"), dict) else None
                # A poller can leave between the command reading the session and this check; accept either side of the transition.
                if pre_running is not None and pre_running == post_running:
                    if running is not pre_running:
                        problems.append(f"step {step} {impl} status running={running} expected={pre_running}")
                elif running is not pre_running and running is not post_running:
                    problems.append(f"step {step} {impl} status running={running} expected={pre_running}..{post_running}")
    if session_dir:
        last_stop = None
        for i, (impl, action) in enumerate(seq):
            if action == "stop": last_stop = i
        start_after = last_stop is not None and any(a == "start" for _, a in seq[last_stop + 1:])
        if last_stop is not None and not start_after:
            if not wait_no_pollers(session_dir, 1.5):
                problems.append("poller revived after last stop")
            try:
                if read_session(session_dir).get("status") != "stopped":
                    problems.append("session not stopped after last stop")
            except Exception:
                problems.append("session missing after last stop")
        # cleanup without direct signals: the harnesses' own stop
        try:
            blood(env, "preview", "live", "stop", "--root-dir", str(root), project=proj)
        except Exception:
            pass
        time.sleep(0.1)
        if pollers(session_dir):
            try:
                python_cli(env, "preview", "live", "stop", "--root-dir", str(root), project=proj)
            except Exception:
                pass
            time.sleep(0.3)
        if pollers(session_dir):
            problems.append("leftover poller after cleanup")
        shutil.rmtree(root, ignore_errors=True)
    return problems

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
    sj["poller"] = {"pid": foreign.pid, "running": False, "spawned_at": "2026-01-01T00:00:00Z", "command": ["/bin/sleep", "30"], "log_path": str(pathlib.Path(dst) / "poller.log"), "process_start": "12345", "process_start_pid": foreign.pid}
    (pathlib.Path(dst) / "session.json").write_text(json.dumps(sj, indent=2) + "\n")
    stop_stale = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rst"), project=work / "stale.json")
    warned = "warning" in stop_stale
    (pathlib.Path(dst) / "session.json").write_text(json.dumps({**sj, "status": "active"}, indent=2) + "\n")
    started_stale = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "rst"), project=work / "stale.json")
    time.sleep(0.3)
    st_stale = blood(env, "preview", "live", "status", "--root-dir", str(box / "rst"), project=work / "stale.json")
    sp_stale = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rst"), project=work / "stale.json")
    time.sleep(0.3)
    check("stale start marker: foreign sleep is not ours nor busy; stop doesn't warn, start launches a new poller",
          not warned and stop_stale["poller"]["terminated"] is False and alive(foreign.pid) and st_stale["poller"]["running"] is True
          and sp_stale["poller"]["terminated"] is True and not pollers(dst) and alive(foreign.pid))
    foreign.terminate(); foreign.wait()

    # 12 simultaneous starts on a fresh root-dir, 40 rounds: every start succeeds and one poller remains.
    env = env_with(FAKE)
    blood(env, "scene", "new", "-n", "RACE", "-o", "race.json")
    race_ok = True
    race_problem = ""
    for r in range(40):
        root = box / f"rrace-{r}"
        procs = [subprocess.Popen([str(BLOOD), "--json", "--project", "race.json", "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root)], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(12)]
        outs = [p.communicate(timeout=60) for p in procs]
        bad = [(p.returncode, o[1]) for p, o in zip(procs, outs) if p.returncode != 0]
        if bad:
            race_ok = False; race_problem = f"round {r}: start failed {bad[0]}"; break
        d = json.loads(outs[0][0])["_session_dir"]; sessions.append(d)
        launched_true = 0
        for o in outs:
            try:
                pr = json.loads(o[0]).get("poller", {})
                if isinstance(pr, dict) and pr.get("launched") is True: launched_true += 1
            except Exception:
                pass
        if launched_true != 1:
            race_ok = False; race_problem = f"round {r}: launched true {launched_true} times"; break
        time.sleep(0.05)
        count = len(pollers(d))
        st = blood(env, "preview", "live", "status", "--root-dir", str(root), project=work / "race.json")
        sp = blood(env, "preview", "live", "stop", "--root-dir", str(root), project=work / "race.json")
        if count != 1 or st["poller"]["running"] is not True or sp["poller"]["terminated"] is not True:
            race_ok = False; race_problem = f"round {r}: count={count} status={st['poller']} stop={sp['poller']}"; break
        if not wait_no_pollers(d, 1.0):
            race_ok = False; race_problem = f"round {r}: poller left"; break
    check("12 simultaneous starts on a fresh root-dir in 40 rounds leave one poller each", race_ok, race_problem)

    # Turning Blood -> stop -> Python start on the same project: one poller, Blood start doesn't add one,
    # Blood stop warns and doesn't signal, and nothing comes back after the final stop.
    env = env_with(FAKE)
    blood(env, "scene", "new", "-n", "TURN", "-o", "turn.json")
    root_t = box / "rturn"
    turn0 = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root_t), project=work / "turn.json")
    dturn = turn0["_session_dir"]; sessions.append(dturn)
    turn_stop = blood(env, "preview", "live", "stop", "--root-dir", str(root_t), project=work / "turn.json")
    time.sleep(0.3)
    py_turn = python_cli(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root_t), project=work / "turn.json")
    st_turn = blood(env, "preview", "live", "status", "--root-dir", str(root_t), project=work / "turn.json")
    count_turn = len(pollers(dturn))
    again = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root_t), project=work / "turn.json")
    time.sleep(0.3)
    count_again = len(pollers(dturn))
    stop_turn = blood(env, "preview", "live", "stop", "--root-dir", str(root_t), project=work / "turn.json")
    time.sleep(0.7)
    count_after = len(pollers(dturn))
    st_after = blood(env, "preview", "live", "status", "--root-dir", str(root_t), project=work / "turn.json")
    time.sleep(0.5)
    count_later = len(pollers(dturn))
    check("Blood start/stop then Python start: one poller, Blood start doesn't add one, stop terminates it and nothing revives",
          turn_stop["poller"]["terminated"] is True and count_turn == 1 and st_turn["poller"]["running"] is True
          and count_again == 1 and stop_turn["poller"]["terminated"] is True and "warning" not in stop_turn
          and count_after == 0 and count_later == 0 and st_after["status"] == "stopped")

    # A stale marker with a poller-like command line for this session is ours by its command line: status sees it
    # and stop terminates it without a warning.
    env = env_with(FAKE)
    blood(env, "scene", "new", "-n", "STALEPOLL", "-o", "stalepoll.json")
    sp_start = blood(env, "preview", "live", "start", "--mode", "manual", "--root-dir", str(box / "rstalepoll"), project=work / "stalepoll.json")
    dsp = sp_start["_session_dir"]; sessions.append(dsp)
    stale_poller = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "preview", "live", "monitor", "--session-dir", dsp]); temps.append(stale_poller)
    time.sleep(0.15)
    sjsp = read_session(dsp)
    sjsp["status"] = "active"; sjsp["live_mode"] = "poll"
    sjsp["poller"] = {"pid": stale_poller.pid, "running": False, "command": ["foreign"], "process_start": "12345", "process_start_pid": stale_poller.pid}
    (pathlib.Path(dsp) / "session.json").write_text(json.dumps(sjsp, indent=2) + "\n")
    st_sp = blood(env, "preview", "live", "status", "--root-dir", str(box / "rstalepoll"), project=work / "stalepoll.json")
    stop_sp = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rstalepoll"), project=work / "stalepoll.json")
    time.sleep(0.2)
    check("a stale start marker with a command line naming this session is ours and is stopped",
          st_sp["poller"]["running"] is True and stop_sp["poller"]["terminated"] is True and "warning" not in stop_sp and not alive(stale_poller.pid))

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
    st2 = blood(env, "preview", "live", "status", "--root-dir", str(box / "r2"), project=work / "p2.json")
    stopped2 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "r2"), project=work / "p2.json")
    check("Python poller: Blood counts it as its own poller (live pid, command line naming the session), doesn't spawn another, stop terminates it",
          busy and st2["poller"]["running"] is True and stopped2["poller"]["terminated"] is True and "warning" not in stopped2 and not alive(py_pid))

    # Slow render: Python starts the poller, Blood stops during the render; session stays stopped and nothing is left.
    slow2 = box / "slow_fake2"; slow2.mkdir()
    (slow2 / "blender").write_text("#!/bin/sh\n[ \"$1\" = --version ] && { echo Blender 5.3.1; exit 0; }\nsleep 4\nout=$(sed -n \"s/^scene.render.filepath = '\\\\(.*\\\\)'$/\\\\1/p\" \"$3\")\ncp \"$3\" \"$out\"\n")
    (slow2 / "blender").chmod(0o755)
    env = env_with(slow2, FAKE)
    python_cli(env, "scene", "new", "-n", "PYRENDER", "-o", "pyrender.json")
    root_sr = box / "rslowpy"
    py_sr = python_cli(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root_sr), project=work / "pyrender.json")
    dsr = py_sr["_session_dir"]; sessions.append(dsr)
    py_sr_pid = read_session(dsr)["poller"]["pid"]
    obj = json.loads((work / "pyrender.json").read_text()); obj["name"] = "PYRENDER changed"; (work / "pyrender.json").write_text(json.dumps(obj))
    time.sleep(0.9)
    # The Python poller is inside the slow render now.
    stop_sr = blood(env, "preview", "live", "stop", "--root-dir", str(root_sr), project=work / "pyrender.json")
    check("Python slow render: Blood stop terminates the unmarked poller by its command line",
          stop_sr["poller"]["terminated"] is True and "warning" not in stop_sr and not alive(py_sr_pid))
    time.sleep(5.5)
    after_sr = blood(env, "preview", "live", "status", "--root-dir", str(root_sr), project=work / "pyrender.json")
    left_sr = subprocess.run(["ps", "-ax", "-o", "pid=,command="], capture_output=True, text=True).stdout
    blender_left = [l for l in left_sr.splitlines() if str(slow2 / "blender") in l and "ps -ax" not in l]
    check("Python slow render: session stays stopped after the render would have finished and no process is left",
          after_sr["status"] == "stopped" and after_sr["poller"]["running"] is False and len(pollers(dsr)) == 0 and len(blender_left) == 0)

    # Folders with a space, two spaces, a line break, quotes and non-ASCII letters: a Python poller is unmarked,
    # and Blood stops it by its command line during a slow render, in --root-dir and in the project path. A job for
    # another folder that starts or ends like this one is never signalled.
    weird_names = [
        ("space", "Mis Proyectos"),
        ("two spaces", "Mis  Proyectos"),
        ("line break", "Mis\nProyectos"),
        ("quotes", "Mis \"Pro'yectos\""),
        ("non-ASCII", "Mís Proyéctos ñ"),
    ]
    odd_jobs = [(i, label, name, place) for i, (label, name) in enumerate(weird_names) for place in ("root", "project")]

    def odd_case(job):
        i, label, name, placement = job
        where = f"{label} in --root-dir" if placement == "root" else f"{label} in project path"
        idx = i * 2 + (0 if placement == "root" else 1)
        slow_dir = box / f"odd-slow-{idx}"
        slow_dir.mkdir()
        marker = box / f"odd-slow-{idx}.started"
        script = slow_dir / "blender"
        script.write_text(f"#!{sys.executable}\n"
                          "import ast, pathlib, sys, time\n"
                          "if sys.argv[1:2] == ['--version']:\n    print('Blender 5.3.1'); sys.exit(0)\n"
                          f"pathlib.Path({str(marker)!r}).touch()\n"
                          "time.sleep(2)\n"
                          "body = pathlib.Path(sys.argv[3]).read_text()\n"
                          "line = [l for l in body.splitlines() if l.startswith('scene.render.filepath = ')][0]\n"
                          "pathlib.Path(ast.literal_eval(line.split(' = ', 1)[1])).write_text(body)\n")
        script.chmod(0o755)
        env = env_with(slow_dir, FAKE)
        if placement == "root":
            root = box / f"odd-root-{idx}" / name
            projdir = work / f"odd-projdir-root-{idx}"
            projdir.mkdir(exist_ok=True)
            project = projdir / "scene.json"
            root_args = ["--root-dir", str(root)]
        else:
            projdir = box / f"odd-projdir-{idx}" / name
            projdir.mkdir(parents=True, exist_ok=True)
            project = projdir / "scene.json"
            root_args = []
        blood(env, "scene", "new", "-n", f"ODD{idx}", "-o", str(project))
        started = python_cli(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", *root_args, project=project)
        d = started["_session_dir"]; sessions.append(d)
        pid = read_session(d)["poller"]["pid"]
        obj = json.loads(project.read_text()); obj["name"] = f"ODD{idx} changed"; project.write_text(json.dumps(obj))
        deadline = time.time() + 12
        while not marker.exists() and time.time() < deadline:
            time.sleep(0.02)
        rendered = marker.exists()
        stopped = blood(env, "preview", "live", "stop", *root_args, project=project)
        stopped_ok = stopped["poller"]["terminated"] is True and "warning" not in stopped
        gone = not alive(pid)
        end = time.time() + 8
        while time.time() < end:
            ps_out = subprocess.run(["ps", "-ax", "-o", "pid=,command="], capture_output=True, text=True).stdout
            if str(slow_dir) not in ps_out:
                break
            time.sleep(0.05)
        time.sleep(0.4)
        after = blood(env, "preview", "live", "status", *root_args, project=project)
        sess = read_session(d)
        stayed = (after["status"] == "stopped" and after["poller"]["running"] is False
                  and sess.get("status") == "stopped" and not alive(pid))
        contrary_ok = True
        if not alive(pid):
            args_line = [sys.executable, "-c", "import time; time.sleep(30)", "preview", "live", "monitor", "--session-dir"]
            prefix_proc = subprocess.Popen(args_line + [d + "x"]); temps.append(prefix_proc)
            suffix_proc = subprocess.Popen(args_line + ["/x" + d]); temps.append(suffix_proc)
            time.sleep(0.15)
            sj = read_session(d)
            sj["status"] = "active"; sj["live_mode"] = "poll"
            for proc, other in ((prefix_proc, d + "x"), (suffix_proc, "/x" + d)):
                sj["poller"] = {"pid": proc.pid, "running": True, "command": ["foreign", other]}
                (pathlib.Path(d) / "session.json").write_text(json.dumps(sj, indent=2) + "\n")
                refused = blood(env, "preview", "live", "stop", *root_args, project=project)
                contrary_ok = contrary_ok and refused["poller"]["terminated"] is False and "warning" in refused and alive(proc.pid)
            prefix_proc.terminate(); suffix_proc.terminate(); prefix_proc.wait(); suffix_proc.wait()
        ok = rendered and stopped_ok and gone and stayed and contrary_ok
        detail = "" if ok else f"rendered={rendered} stopped={stopped.get('poller')} gone={gone} stayed={stayed} after={after.get('status')} contrary={contrary_ok}"
        return where, ok, detail

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        odd_results = list(pool.map(odd_case, odd_jobs))
    for where, ok, detail in odd_results:
        check(f"Python slow render stopped by Blood, and no similar folder signalled: {where}", ok, detail)

    # A process with another session folder or a similar text never receives a signal.
    env = env_with(FAKE)
    python_cli(env, "scene", "new", "-n", "OTHER", "-o", "other.json")
    py_other = python_cli(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "rother"), project=work / "other.json")
    d_other = py_other["_session_dir"]; sessions.append(d_other)
    other_pid = read_session(d_other)["poller"]["pid"]
    # A session record pointing at the other session's poller, stopped from a different folder record.
    blood(env, "scene", "new", "-n", "MINE", "-o", "mine.json")
    mine_start = blood(env, "preview", "live", "start", "--mode", "manual", "--root-dir", str(box / "rmine"), project=work / "mine.json")
    dmine = mine_start["_session_dir"]; sessions.append(dmine)
    # unmarked foreign sleep with similar text in its argument list
    similar = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "preview", "live", "monitor", "--session-dir", dmine + "x"]); temps.append(similar)
    prefix = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "monitor", "--session-dir", dmine]); temps.append(prefix)
    time.sleep(0.2)
    # Stop dmine: its record is a dead/empty poller? It has manual start no poller. Write foreign pid into dmine poller record (unmarked) then stop: none matches dmine, so none signalled.
    sm = read_session(dmine)
    sm["status"] = "active"; sm["poller"] = {"pid": similar.pid, "running": True, "command": ["python", "preview", "live", "monitor", "--session-dir", dmine + "x"]}
    (pathlib.Path(dmine) / "session.json").write_text(json.dumps(sm, indent=2) + "\n")
    stop_mine = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rmine"), project=work / "mine.json")
    check("similar text in another argument order is not signalled; stop warns",
          stop_mine["poller"]["terminated"] is False and "warning" in stop_mine and alive(similar.pid) and alive(prefix.pid))
    sm["poller"] = {"pid": prefix.pid, "running": True, "command": ["python", "monitor", "--session-dir", dmine]}
    (pathlib.Path(dmine) / "session.json").write_text(json.dumps(sm, indent=2) + "\n")
    stop_mine2 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rmine"), project=work / "mine.json")
    check("a shorter command line for this folder is not signalled either",
          stop_mine2["poller"]["terminated"] is False and "warning" in stop_mine2 and alive(prefix.pid))
    # session record for dmine pointing at other session's live poller (its own command line names d_other, not dmine)
    sm["status"] = "active"; sm["poller"] = {"pid": other_pid, "running": True, "command": ["foreign"]}
    (pathlib.Path(dmine) / "session.json").write_text(json.dumps(sm, indent=2) + "\n")
    stop_mine3 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rmine"), project=work / "mine.json")
    check("another session's poller with its own folder is not signalled",
          stop_mine3["poller"]["terminated"] is False and "warning" in stop_mine3 and alive(other_pid) and len(pollers(d_other)) == 1)
    similar.terminate(); prefix.terminate(); similar.wait(); prefix.wait()
    # clean the other Python poller with its own harness
    py_other_stop = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rother"), project=work / "other.json")
    check("Blood stops the Python poller in its own session folder", py_other_stop["poller"]["terminated"] is True and not alive(other_pid))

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

    # Three-step sequences turning Python and Blood over one project, with start, stop and status.
    blood(env_with(FAKE), "scene", "new", "-n", "TURNS", "-o", "turns.json")
    seqs = turn_sequences("--all-turns" not in sys.argv)
    turn_bad = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(run_turn_sequence, i, seq): seq for i, seq in enumerate(seqs)}
        for fut in concurrent.futures.as_completed(futs):
            problems = fut.result()
            if problems:
                turn_bad.append((futs[fut], problems))
    check(f"turn sequences ({len(seqs)}): at most one poller, true status, none revive after last stop", not turn_bad,
          f"e.g. {turn_bad[:2]}" if turn_bad else "")
    if turn_bad:
        for seq, problems in turn_bad[:5]:
            print("  ", seq, problems)
finally:
    cleanup_box()
sys.exit(bool(failed))
