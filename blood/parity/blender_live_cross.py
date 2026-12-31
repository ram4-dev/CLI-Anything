#!/usr/bin/env python3
"""Cross-checks the Blender live poller across wrappers, pip entry points and the Python harness.

Run with the isolated Python that has the harness in PYTHONPATH:
  tools/py.sh --pythonpath "$PWD/../blender/agent-harness" python parity/blender_live_cross.py

A SIGKILL of this script (for example its memory or time cap) skips its cleanup: the `blender-live-cross-*`
folder under TMPDIR (or the system temp folder) stays, and any poller it started may keep running. SIGHUP,
SIGINT and SIGTERM clean both. The script does not sweep folders left by earlier runs.
"""
import concurrent.futures, glob, json, os, pathlib, shutil, signal, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLOOD = ROOT / "dist" / "cli-anything-blender"
FAKE = ROOT / "parity" / "fake_blender"
BASE_PATH = os.environ.get("PATH", "/usr/bin:/bin")
LINUX = sys.platform.startswith("linux")

box = pathlib.Path(tempfile.mkdtemp(prefix="blender-live-cross-")).resolve()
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

_STOP_SIGNALS = [s for s in (getattr(signal, "SIGHUP", None), signal.SIGINT, signal.SIGTERM) if s is not None]

def _on_signal(signum, frame):
    for s in _STOP_SIGNALS:
        try:
            signal.signal(s, signal.SIG_IGN)
        except Exception:
            pass
    try:
        cleanup_box()
    finally:
        os._exit(128 + signum)
for _s in _STOP_SIGNALS:
    signal.signal(_s, _on_signal)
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

def ric(cmd, *args, env=None, cwd=work):
    p = subprocess.run([str(x) for x in cmd] + list(args), cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr

def blood_raw(env, *args, project=None, cwd=work):
    a = ["--json"] + (["--project", str(project)] if project else []) + list(args)
    return ric([BLOOD], *a, env=env, cwd=cwd)

def python_raw(env, *args, project=None, cwd=work):
    a = ["--json"] + (["--project", str(project)] if project else []) + list(args)
    return ric([sys.executable, "-m", "cli_anything.blender.blender_cli"], *a, env=env, cwd=cwd)

def blood(env, *args, project=None, cwd=work):
    rc, out, err = blood_raw(env, *args, project=project, cwd=cwd)
    if rc != 0: raise RuntimeError(f"blood {args} exited {rc}\n{out}\n{err}")
    return json.loads(out)

def python_cli(env, *args, project=None, cwd=work):
    rc, out, err = python_raw(env, *args, project=project, cwd=cwd)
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
        pass
    # macOS has no /proc: ask ps, so a zombie the parent hasn't reaped counts as gone.
    p = subprocess.run(["/bin/ps", "-p", str(int(pid)), "-o", "stat="], capture_output=True, text=True, env={"LC_ALL": "C", "LANG": "C"})
    if p.returncode == 0:
        s = p.stdout.strip()
        if s.startswith("Z") or s.startswith("X"): return False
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
        n = len(args)
        return n >= 5 and args[n - 5:n] == ["preview", "live", "monitor", "--session-dir", session_dir]
    except OSError:
        pass
    # macOS: ps joins the arguments with spaces; match the trailing folder the way kit's is_poller_text does.
    p = subprocess.run(["/bin/ps", "-ww", "-p", str(int(pid)), "-o", "command="], capture_output=True, text=True,
                       env={"TZ": "UTC0", "LC_ALL": "en_US.UTF-8", "LANG": "en_US.UTF-8"})
    if p.returncode != 0: return False
    line = p.stdout.strip()
    marker = " preview live monitor --session-dir "
    at = line.rfind(marker)
    if at < 0: return False
    arg = line[at + len(marker):]
    if not arg.startswith("/") or "\n" in arg or "\r" in arg or arg.startswith(" ") or arg.endswith(" "): return False
    try:
        if os.path.exists(arg) and os.path.exists(session_dir):
            return os.path.realpath(arg) == os.path.realpath(session_dir)
    except OSError:
        pass
    return arg == session_dir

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

def spelled_paths(path, is_dir, variant, base):
    if variant == "plain":
        return str(path), str(base)
    if variant == "relative":
        return os.path.relpath(str(path), str(base)), str(base)
    if variant == "dots":
        rel = os.path.relpath(str(path), str(base))
        return f"{base}/sub/../{rel}", str(base)
    if is_dir:
        return str(path) + "/", str(base)
    return str(path.parent) + "//" + path.name, str(base)

def link_layout(env, base, placement, label):
    (base / "sub").mkdir(parents=True, exist_ok=True)
    other = base / "other"
    other.mkdir(parents=True, exist_ok=True)
    real_proj = base / ("proj-real" if placement == "project" else "proj")
    real_proj.mkdir(parents=True, exist_ok=True)
    project = real_proj / "scene.json"
    root_path = None
    if placement == "project":
        link_proj = base / "proj-link"
        os.symlink(real_proj, link_proj)
        project = link_proj / "scene.json"
    elif placement == "cli":
        target = other / ".cli-anything"
        target.mkdir(parents=True, exist_ok=True)
        os.symlink(target, real_proj / ".cli-anything")
    elif placement == "root":
        root_path = base / "root"
        root_path.mkdir(parents=True, exist_ok=True)
        target = other / "blender"
        target.mkdir(parents=True, exist_ok=True)
        os.symlink(target, root_path / "blender")
    elif placement == "session":
        root_path = base / "root"
        (root_path / "blender").mkdir(parents=True, exist_ok=True)
        (other / "live").mkdir(parents=True, exist_ok=True)
        os.symlink(other / "live", root_path / "blender" / "live")
    blood(env, "scene", "new", "-n", label, "-o", str(project), cwd=base)
    return project, root_path, real_proj, other

def manual_live(env, project, root_path, base):
    args = ["preview", "live", "start", "--mode", "manual"]
    if root_path is not None:
        args += ["--root-dir", str(root_path)]
    return blood(env, *args, project=project, cwd=base)

def logical_of(d, placement, real_proj, root_path):
    name = pathlib.Path(d).name
    if placement == "cli":
        return real_proj / ".cli-anything" / "previews" / "blender" / "live" / name
    if placement == "root":
        return root_path / "blender" / "live" / name
    if placement == "session":
        return root_path / "blender" / "live" / name
    return pathlib.Path(d)

def unmarked_code(finish_marker):
    return (
        "import json, pathlib, sys, time\n"
        "time.sleep(1.5)\n"
        f"pathlib.Path({str(finish_marker)!r}).write_text('done')\n"
        "target = pathlib.Path(sys.argv[-1])\n"
        "if not target.is_absolute():\n"
        "    target = pathlib.Path.cwd() / target\n"
        "session = target.resolve() / 'session.json'\n"
        "try:\n"
        "    data = json.loads(session.read_text())\n"
        "    data['status'] = 'active'\n"
        "    data.setdefault('poller', {})['running'] = True\n"
        "    session.write_text(json.dumps(data, indent=2) + '\\n')\n"
        "except Exception:\n"
        "    pass\n"
    )

def set_poller_record(session_dir, pid):
    path = pathlib.Path(session_dir) / "session.json"
    data = json.loads(path.read_text())
    data["status"] = "active"
    data["live_mode"] = "poll"
    data["poller"] = {"pid": pid, "running": True, "command": ["foreign"],
                      "spawned_at": "2026-01-01T00:00:00Z",
                      "log_path": str(pathlib.Path(session_dir) / "poller.log")}
    path.write_text(json.dumps(data, indent=2) + "\n")

def wait_process_gone(path_marker, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        ps_out = subprocess.run(["ps", "-ax", "-o", "pid=,command="], capture_output=True, text=True).stdout
        if str(path_marker) not in ps_out:
            return True
        time.sleep(0.05)
    return False

def vis_escape_ps_text(text):
    out = []
    for b in text.encode("utf-8"):
        if b == 9:
            out.append("\\011")
        elif b == 10:
            out.append("\\012")
        elif b == 0x20 or 0x21 <= b <= 0x7e:
            out.append(chr(b))
        elif b >= 0x80:
            low = b & 0x7f
            out.append("M")
            if low < 0x20 or low == 0x7f:
                out.append("^" + ("?" if low == 0x7f else chr(low + 0x40)))
            else:
                out.append("-" + chr(low))
        else:
            out.append("^" + ("?" if b == 0x7f else chr(b + 0x40)))
    return "".join(out)

def macos_ambiguous(folder):
    # Documented in NOTES.md: on macOS ps joins arguments with spaces and prints them through strvis.
    # A folder beginning/ending with a space, or whose escaped spelling is another existing folder,
    # gets no signal and stop returns terminated:false with a warning.
    if sys.platform != "darwin":
        return False
    if folder.startswith(" ") or folder.endswith(" "):
        return True
    escaped = vis_escape_ps_text(folder)
    if escaped == folder:
        return False
    try:
        if os.path.exists(escaped):
            return os.path.realpath(escaped) != os.path.realpath(folder)
    except OSError:
        pass
    return False

def symlink_case(job):
    idx, placement, kind, variant = job
    base = box / f"sym-{idx}"
    base.mkdir()
    marker = base / "render.started"
    finish_marker = base / "unmarked.finished"
    env_fast = env_with(FAKE)
    if kind == "python":
        slow_dir = base / "slow"
        slow_dir.mkdir()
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
    else:
        env = env_with(FAKE)
    project, root_path, real_proj, other = link_layout(env_fast, base, placement, f"SYM{idx}")
    root_args = []
    if placement in ("root", "session"):
        rarg, _ = spelled_paths(root_path, True, variant, base)
        root_args = ["--root-dir", rarg]
    parg, cwd = spelled_paths(project, False, variant, base)
    prep_disk = None
    logical = None
    if placement == "session":
        pre = manual_live(env_fast, project, root_path, base)
        d = pre["_session_dir"]; sessions.append(d)
        logical = logical_of(d, placement, real_proj, root_path)
        if not os.path.islink(str(root_path / "blender" / "live")):
            return f"{kind} poller, link in {placement}, {variant}", False, "link not taken"
        if kind == "python":
            pre = None
        else:
            prep_disk = d
    if kind == "python":
        started = python_cli(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", *root_args, project=parg, cwd=cwd)
        d = started["_session_dir"]; sessions.append(d)
        pid = read_session(d)["poller"]["pid"]
        marker.unlink(missing_ok=True)
        again = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", *root_args, project=parg, cwd=cwd)
        start_ok = (again["poller"].get("running") is True and again["poller"].get("launched") is not True
                    and alive(pid) and len(pollers(d)) == 1)
        marker.unlink(missing_ok=True)
        obj = json.loads(project.read_text()); obj["name"] = f"SYM{idx} changed"; project.write_text(json.dumps(obj))
        deadline = time.time() + 12
        while not marker.exists() and time.time() < deadline:
            time.sleep(0.02)
        rendered = marker.exists()
        st = blood(env, "preview", "live", "status", *root_args, project=parg, cwd=cwd)
        running = st["poller"]["running"] is True
        stopped = blood(env, "preview", "live", "stop", *root_args, project=parg, cwd=cwd)
        stopped_ok = stopped["poller"]["terminated"] is True and "warning" not in stopped
        gone = not alive(pid)
        slow_left = not wait_process_gone(slow_dir, 8)
        time.sleep(0.4)
        after = blood(env, "preview", "live", "status", *root_args, project=parg, cwd=cwd)
        sess = read_session(d)
        stayed = (after["status"] == "stopped" and after["poller"]["running"] is False
                  and sess.get("status") == "stopped" and not alive(pid) and len(pollers(d)) == 0)
        ok = rendered and start_ok and running and stopped_ok and gone and stayed and not slow_left
        detail = "" if ok else (f"rendered={rendered} start={start_ok} running={running} stop={stopped.get('poller')} "
                                f"gone={gone} stayed={stayed} slow_left={slow_left}")
        return f"{kind} poller, link in {placement}, {variant}", ok, detail
    if kind == "unmarked" and placement == "session":
        d = prep_disk
    elif kind == "unmarked":
        pre = manual_live(env_fast, project, root_path, base)
        d = pre["_session_dir"]; sessions.append(d)
    if logical is None:
        logical = logical_of(d, placement, real_proj, root_path)
    arg, pcwd = spelled_paths(logical, True, variant, base)
    proc = subprocess.Popen([sys.executable, "-c", unmarked_code(finish_marker), "preview", "live", "monitor", "--session-dir", arg],
                            cwd=pcwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    temps.append(proc)
    time.sleep(0.15)
    set_poller_record(d, proc.pid)
    st = blood(env, "preview", "live", "status", *root_args, project=parg, cwd=cwd)
    running = st["poller"]["running"] is True
    again = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", *root_args, project=parg, cwd=cwd)
    start_ok = again["poller"].get("running") is True and again["poller"].get("launched") is not True and alive(proc.pid)
    stopped = blood(env, "preview", "live", "stop", *root_args, project=parg, cwd=cwd)
    stopped_ok = stopped["poller"]["terminated"] is True and "warning" not in stopped
    gone = not alive(proc.pid)
    if sys.platform == "darwin" and variant == "relative":
        # macOS ps doesn't show the working folder, so an unmarked poller named with a relative --session-dir
        # cannot be resolved: it is busy, start launches no new poller, stop warns and doesn't signal it.
        ok = (not running and alive(proc.pid)
              and again.get("poller", {}).get("launched") is not True
              and not stopped_ok and stopped["poller"].get("terminated") is False and "warning" in stopped)
        time.sleep(1.8)
        if proc.poll() is None:
            proc.kill(); proc.wait()
        return f"{kind} poller, link in {placement}, {variant}", ok, "" if ok else (
            f"running={running} start={again.get('poller')} stop={stopped.get('poller')} alive={alive(proc.pid)}")
    time.sleep(1.8)
    after = blood(env, "preview", "live", "status", *root_args, project=parg, cwd=cwd)
    sess = read_session(d)
    stayed = (after["status"] == "stopped" and after["poller"]["running"] is False
              and sess.get("status") == "stopped" and not alive(proc.pid) and not finish_marker.exists())
    if proc.poll() is None:
        proc.kill(); proc.wait()
    ok = running and start_ok and stopped_ok and gone and stayed
    detail = "" if ok else (f"running={running} start={start_ok} stop={stopped.get('poller')} gone={gone} "
                            f"stayed={stayed} finish={finish_marker.exists()}")
    return f"{kind} poller, link in {placement}, {variant}", ok, detail


SWAP_HOOK = r"""
#include <fcntl.h>
#include <spawn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
typedef int (*open_t)(const char *, int, ...);
struct interpose_s { const void *replacement; const void *replacee; };
static int hook_open(const char *path, int flags, ...);
__attribute__((used)) static struct interpose_s open_inter = { (const void *)&hook_open, (const void *)&open };
__attribute__((used)) static struct interpose_s _interpose_hook __attribute__((section("__DATA,__interpose"))) = { (const void *)&hook_open, (const void *)&open };
static int hook_open(const char *path, int flags, ...) {
    mode_t mode = 0;
    if (flags & O_CREAT) { va_list ap; va_start(ap, flags); mode = va_arg(ap, int); va_end(ap); }
    open_t real = (open_t)open_inter.replacee;
    const char *ctl = getenv("BLOOD_BLENDER_SWAP_CTL");
    size_t n = path ? strlen(path) : 0;
    if (ctl && n >= 10 && strcmp(path + n - 10, "poller.log") == 0 && (flags & O_APPEND)) {
        char notice[4096], release[4096];
        snprintf(notice, sizeof notice, "%s/notice", ctl);
        snprintf(release, sizeof release, "%s/release", ctl);
        int nf = real(notice, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (nf >= 0) close(nf);
        for (int i = 0; i < 60000; i++) { if (access(release, F_OK) == 0) break; usleep(1000); }
    }
    return real(path, flags, mode);
}
"""

def poller_log_swap_case():
    """A link put at poller.log while start has opened its own file and is about to launch: on macOS the path is
    reopened with append, so the start must compare the path with its open descriptor, stop the child and fail; the
    outside file must not change. The hook pauses the second open until the test swapped the path (no fixed times)."""
    base = box / "logswap"; base.mkdir()
    ctl = base / "ctl"; ctl.mkdir()
    src = base / "swap.c"; dylib = base / "swap.dylib"
    src.write_text(SWAP_HOOK)
    cc = os.environ.get("BLOOD_CC") or shutil.which("clang") or "clang"
    cenv = dict(os.environ); cenv["TMPDIR"] = str(base); cenv["HOME"] = str(base)
    built = subprocess.run([cc, "-dynamiclib", "-o", str(dylib), str(src)], capture_output=True, text=True, timeout=60, env=cenv)
    what = "poller.log swapped for a link while starting is refused, child stopped, outside file unchanged"
    if built.returncode != 0:
        check(what, False, f"helper build failed: {built.stderr[-300:]}")
        return
    env = env_with(FAKE)
    env["DYLD_INSERT_LIBRARIES"] = str(dylib)
    env["BLOOD_BLENDER_SWAP_CTL"] = str(ctl)
    name = "logswap.json"
    blood(env_with(FAKE), "scene", "new", "-n", "SWAP", "-o", name)
    project = work / name
    root = base / "root"
    target = base / "outside.txt"; target.write_text("outside\n")
    proc = subprocess.Popen([str(BLOOD), "--json", "--project", str(project), "preview", "live", "start",
                             "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(root)],
                            cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    temps.append(proc)
    notice = ctl / "notice"
    deadline = time.time() + 15
    while not notice.exists() and proc.poll() is None and time.time() < deadline:
        time.sleep(0.01)
    if not notice.exists():
        try: out, err = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); out, err = proc.communicate()
        check(what, False, f"hook notice not seen rc={proc.returncode} out={out[-200:]} err={err[-200:]}")
        return
    logs = sorted(root.glob("blender/live/*/poller.log"))
    if len(logs) != 1:
        (ctl / "release").write_text("go\n")
        try: out, err = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); out, err = proc.communicate()
        check(what, False, f"expected one poller.log, found {len(logs)}")
        return
    log = logs[0]
    d = str(log.parent)
    sessions.append(d)
    log.unlink()
    log.symlink_to(target)
    (ctl / "release").write_text("go\n")
    try: out, err = proc.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill(); out, err = proc.communicate()
        check(what, False, "start did not return")
        return
    refused = proc.returncode != 0 and "changed while starting" in (out + err)
    if proc.returncode == 0:
        # Without the check the poller is running with its stdout on the link's target: make it leave by stopping
        # the session record, so it prints its last answer there.
        try:
            sj_path = log.parent / "session.json"
            sj = json.loads(sj_path.read_text()); sj["status"] = "stopped"; sj_path.write_text(json.dumps(sj, indent=2) + "\n")
            deadline = time.time() + 10
            while time.time() < deadline and target.read_text() == "outside\n":
                time.sleep(0.02)
        except Exception:
            pass
    target_ok = target.read_text() == "outside\n"
    left = pollers(d)
    ok = refused and target_ok and not left
    detail = "" if ok else (f"rc={proc.returncode} refused={refused} target_ok={target_ok} left={len(left)} "
                            f"target={target.read_text()[-120:]!r} err={(out+err)[-200:]!r}")
    check(what, ok, detail)

def contrary_case(job):
    idx, placement, kind = job
    base = box / f"conj-{idx}"
    base.mkdir()
    env = env_with(FAKE)
    base_b = base / "b"; base_b.mkdir()
    project_b, root_b, real_b, other_b = link_layout(env, base_b, placement, f"CONJ{idx}B")
    logical_b = None
    prep_disk_b = None
    if placement == "session":
        pre_b = manual_live(env, project_b, root_b, base_b)
        if not os.path.islink(str(root_b / "blender" / "live")):
            return f"other session through link in {placement} ({kind}) is not signalled", False, "link not taken"
    if kind == "python":
        b_args = ["--root-dir", str(root_b)] if root_b is not None else []
        started_b = python_cli(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", *b_args, project=project_b, cwd=base_b)
        d_b = started_b["_session_dir"]; sessions.append(d_b)
        pid_b = read_session(d_b)["poller"]["pid"]
        time.sleep(0.15)
        proc_b = None
    else:
        pre_b2 = manual_live(env, project_b, root_b, base_b)
        d_b = pre_b2["_session_dir"]; sessions.append(d_b)
        logical_b = logical_of(d_b, placement, real_b, root_b)
        finish_b = base_b / "unmarked.finished"
        proc_b = subprocess.Popen([sys.executable, "-c", unmarked_code(finish_b), "preview", "live", "monitor", "--session-dir", str(logical_b)],
                                  cwd=base_b, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        temps.append(proc_b)
        time.sleep(0.15)
        set_poller_record(d_b, proc_b.pid)
        pid_b = proc_b.pid
    base_a = base / "a"; base_a.mkdir()
    project_a, root_a, real_a, other_a = link_layout(env, base_a, "project", f"CONJ{idx}A")
    pre_a = manual_live(env, project_a, root_a, base_a)
    d_a = pre_a["_session_dir"]; sessions.append(d_a)
    set_poller_record(d_a, pid_b)
    refused = blood(env, "preview", "live", "stop", project=project_a, cwd=base_a)
    alive_b = alive(pid_b)
    still_one = (len(pollers(d_b)) == 1) if kind == "python" else alive_b
    warned = ("warning" not in refused) if LINUX else ("warning" in refused)
    refused_ok = refused["poller"]["terminated"] is False and warned and alive_b and still_one
    b_args = ["--root-dir", str(root_b)] if root_b is not None else []
    stop_b = blood(env, "preview", "live", "stop", *b_args, project=project_b, cwd=base_b)
    b_ok = stop_b["poller"]["terminated"] is True and "warning" not in stop_b and not alive(pid_b)
    if proc_b is not None and proc_b.poll() is None:
        proc_b.kill(); proc_b.wait()
    ok = refused_ok and b_ok
    detail = "" if ok else f"refused={refused.get('poller')} alive_b={alive_b} still_one={still_one} stop_b={stop_b.get('poller')}"
    return f"other session through link in {placement} ({kind}) is not signalled", ok, detail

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

    if sys.platform.startswith("linux"):
        # A session record without a marker whose pid now belongs to a foreign process with a readable command
        # line: an inherited pid number, not a busy one. start launches its own poller, stop neither warns nor
        # signals the foreign process.
        env = env_with(FAKE)
        blood(env, "scene", "new", "-n", "INHERITED", "-o", "inherited.json")
        in0 = blood(env, "preview", "live", "start", "--mode", "manual", "--root-dir", str(box / "rinh"), project=work / "inherited.json")
        dinh = in0["_session_dir"]; sessions.append(dinh)
        foreign = subprocess.Popen(["/bin/sleep", "120"]); temps.append(foreign)
        sj = read_session(dinh)
        sj["status"] = "active"; sj["live_mode"] = "poll"
        sj["poller"] = {"pid": foreign.pid, "running": False, "spawned_at": "2026-01-01T00:00:00Z",
                        "command": ["/bin/sleep", "120"], "log_path": str(pathlib.Path(dinh) / "poller.log")}
        (pathlib.Path(dinh) / "session.json").write_text(json.dumps(sj, indent=2) + "\n")
        st_inh0 = blood(env, "preview", "live", "status", "--root-dir", str(box / "rinh"), project=work / "inherited.json")
        stop_inh = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rinh"), project=work / "inherited.json")
        foreign_ok = (alive(foreign.pid) and stop_inh["poller"]["terminated"] is False
                      and "warning" not in stop_inh and st_inh0["poller"]["running"] is False)
        sj["status"] = "active"; sj["live_mode"] = "poll"
        (pathlib.Path(dinh) / "session.json").write_text(json.dumps(sj, indent=2) + "\n")
        started_inh = blood(env, "preview", "live", "start", "--mode", "poll", "--source-poll-ms", "250", "--root-dir", str(box / "rinh"), project=work / "inherited.json")
        time.sleep(0.3)
        st_inh = blood(env, "preview", "live", "status", "--root-dir", str(box / "rinh"), project=work / "inherited.json")
        stop_inh2 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rinh"), project=work / "inherited.json")
        time.sleep(0.2)
        check("inherited pid with a readable foreign command line (Linux): start launches its own poller, stop doesn't warn or signal the foreign process",
              foreign_ok and started_inh["poller"].get("launched") is True and st_inh["poller"]["running"] is True
              and stop_inh2["poller"]["terminated"] is True and "warning" not in stop_inh2
              and alive(foreign.pid) and not pollers(dinh))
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
        documented_macos = sys.platform == "darwin" and (name.startswith(" ") or name.endswith(" ") or macos_ambiguous(d))
        obj = json.loads(project.read_text()); obj["name"] = f"ODD{idx} changed"; project.write_text(json.dumps(obj))
        deadline = time.time() + 12
        while not marker.exists() and time.time() < deadline:
            time.sleep(0.02)
        rendered = marker.exists()
        stopped = blood(env, "preview", "live", "stop", *root_args, project=project)
        if documented_macos:
            stopped_ok = stopped["poller"]["terminated"] is False and "warning" in stopped
            end = time.time() + 8
            while alive(pid) and time.time() < end:
                time.sleep(0.05)
            gone = not alive(pid)
        else:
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
                warned = ("warning" not in refused) if LINUX else ("warning" in refused)
                contrary_ok = contrary_ok and refused["poller"]["terminated"] is False and warned and alive(proc.pid)
            prefix_proc.terminate(); suffix_proc.terminate(); prefix_proc.wait(); suffix_proc.wait()
        ok = rendered and stopped_ok and gone and stayed and contrary_ok
        detail = "" if ok else f"rendered={rendered} stopped={stopped.get('poller')} gone={gone} stayed={stayed} after={after.get('status')} contrary={contrary_ok}"
        return where, ok, detail

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        odd_results = list(pool.map(odd_case, odd_jobs))
    for where, ok, detail in odd_results:
        check(f"Python slow render stopped by Blood, and no similar folder signalled: {where}", ok, detail)

    # Session folders reached through a link in the project folder, in .cli-anything, in <root-dir>/blender and in the
    # session folder itself; stop/status/start addressed through the same link and spelled relative, with `..` and with
    # a trailing slash. A Python poller and an unmarked poller are both recognised, with a slow render, and stopping
    # leaves the session stopped and no process behind.
    sym_combos = [(pl, kd, vr) for pl in ("project", "cli", "root", "session")
                  for kd in ("python", "unmarked") for vr in ("plain", "relative", "dots", "trailing")]
    sym_jobs = [(i, pl, kd, vr) for i, (pl, kd, vr) in enumerate(sym_combos)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        sym_results = list(pool.map(symlink_case, sym_jobs))
    for where, ok, detail in sym_results:
        check(f"link session folder: {where}: running, stop terminates, stays stopped, nothing left", ok, detail)

    # The contrary: another session whose folder is reached through a link is never signalled.
    conj_combos = [(pl, kd) for pl in ("project", "cli", "root", "session") for kd in ("python", "unmarked")]
    conj_jobs = [(i, pl, kd) for i, (pl, kd) in enumerate(conj_combos)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        conj_results = list(pool.map(contrary_case, conj_jobs))
    for where, ok, detail in conj_results:
        check(f"contrary: {where}", ok, detail)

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
    warned1 = ("warning" not in stop_mine) if LINUX else ("warning" in stop_mine)
    check("similar text in another argument order is not signalled; stop warns only on macOS",
          stop_mine["poller"]["terminated"] is False and warned1 and alive(similar.pid) and alive(prefix.pid))
    sm["poller"] = {"pid": prefix.pid, "running": True, "command": ["python", "monitor", "--session-dir", dmine]}
    (pathlib.Path(dmine) / "session.json").write_text(json.dumps(sm, indent=2) + "\n")
    stop_mine2 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rmine"), project=work / "mine.json")
    warned2 = ("warning" not in stop_mine2) if LINUX else ("warning" in stop_mine2)
    check("a shorter command line for this folder is not signalled either",
          stop_mine2["poller"]["terminated"] is False and warned2 and alive(prefix.pid))
    # session record for dmine pointing at other session's live poller (its own command line names d_other, not dmine)
    sm["status"] = "active"; sm["poller"] = {"pid": other_pid, "running": True, "command": ["foreign"]}
    (pathlib.Path(dmine) / "session.json").write_text(json.dumps(sm, indent=2) + "\n")
    stop_mine3 = blood(env, "preview", "live", "stop", "--root-dir", str(box / "rmine"), project=work / "mine.json")
    warned3 = ("warning" not in stop_mine3) if LINUX else ("warning" in stop_mine3)
    check("another session's poller with its own folder is not signalled",
          stop_mine3["poller"]["terminated"] is False and warned3 and alive(other_pid) and len(pollers(d_other)) == 1)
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
    if sys.platform == "darwin":
        poller_log_swap_case()
    else:
        print("NOT RUN: poller.log swapped for a link while starting — the check uses a macOS DYLD interposer; Linux reopens /dev/fd/N", flush=True)
finally:
    cleanup_box()
sys.exit(bool(failed))
