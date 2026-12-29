#!/usr/bin/env python3
"""Compares Blender status/stop/start/push on broken, empty and wrong-shaped trajectories between Python and Blood.

Run with: tools/py.sh python parity/blender_trajectory_cross.py
"""
import atexit, json, os, pathlib, shutil, signal, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLOOD = ROOT / "dist" / "cli-anything-blender"
FAKE = ROOT / "parity" / "fake_blender"
HARNESS = ROOT.parent / "blender" / "agent-harness"
box = pathlib.Path(tempfile.mkdtemp(prefix="blender-traj-cross-"))
home = box / "home"; home.mkdir()
work = box / "work"; work.mkdir()
children = []
failed = []
_cleaned = False

def cleanup_box():
    global _cleaned
    if _cleaned: return
    _cleaned = True
    try:
        for c in children:
            if c.poll() is None:
                c.terminate()
                try: c.wait(timeout=2)
                except subprocess.TimeoutExpired: c.kill(); c.wait()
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

CONTENTS = [
    ("no file", None, None),
    ("empty file", b"", "JSONDecodeError"),
    ("open brace", b"{", "JSONDecodeError"),
    ("trailing comma", b'{"a": 1,}', "JSONDecodeError"),
    ("cut", b'{"version": "1.0", "scene": {"fps', "JSONDecodeError"),
    ("not json", b"not json", "JSONDecodeError"),
    ("bom", "\ufeff{}".encode(), "JSONDecodeError"),
    ("bad utf8", b"\xff{}", "UnicodeDecodeError"),
    ("steps 5", b'{"steps": 5}', "TypeError"),
    ("steps dict", b'{"steps": {"a": {}}}', "AttributeError"),
    ("steps str", b'{"steps": "ab"}', "AttributeError"),
    ("steps list of ints", b'{"steps": [1, 2]}', "AttributeError"),
    ("null", b"null", None),
    ("empty list", b"[]", None),
    ("zero", b"0", None),
    ("empty string json", b'""', None),
    ("true", b"true", "AttributeError"),
    ("string x", b'"x"', "AttributeError"),
    ("list one", b"[1]", "AttributeError"),
    ("number five", b"5", "AttributeError"),
    ("empty dict", b"{}", None),
    ("valid", b'{"protocol_version": "preview-trajectory/v1", "steps": []}', None),
]

def env_with():
    env = dict(os.environ)
    env.update(HOME=str(home), TMPDIR=str(box), LANG="en_US.UTF-8", PYTHONPATH=str(HARNESS), PATH=f"{FAKE}:/usr/bin:/bin")
    return env

ENV = env_with()

def run(cmd, *args, project=None):
    argv = list(cmd) + ["--json"] + (["--project", str(project)] if project else []) + list(args)
    p = subprocess.run(argv, cwd=work, env=ENV, capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout, p.stderr

def blood(*args, project=None):
    return run([BLOOD], *args, project=project)

def python_cli(*args, project=None):
    return run([sys.executable, "-m", "cli_anything.blender.blender_cli"], *args, project=project)

def error_of(rc, out, err):
    if rc == 0: return ("ok", "")
    try:
        d = json.loads(out)
        if isinstance(d, dict) and "type" in d: return (d["type"], d.get("error", ""))
    except Exception:
        pass
    lines = [l for l in (err + "\n" + out).splitlines() if l.strip()]
    last = lines[-1] if lines else ""
    kind, _, msg = last.partition(": ")
    return (kind.strip(), msg.strip())

def marker(pid):
    try:
        stat = pathlib.Path(f"/proc/{int(pid)}/stat").read_text()
        return stat.rsplit(")", 1)[1].split()[19]
    except Exception:
        pass
    p = subprocess.run(["/bin/ps", "-ww", "-p", str(int(pid)), "-o", "lstart="], capture_output=True, text=True, env={"TZ": "UTC0", "LC_ALL": "C", "LANG": "C"})
    return p.stdout.strip() if p.returncode == 0 else ""

def make_session(impl):
    root = box / f"root-{impl}"
    rc, out, err = (blood if impl == "blood" else python_cli)("scene", "new", "-n", "T", "-o", "s.json")
    # scene new is shared project; use one project file created once by caller
    raise SystemExit("unused")

def check(what, ok, detail=""):
    print(("✔" if ok else "✖"), what, detail)
    if not ok: failed.append(what)

try:
    (work / "s.json").write_text(json.dumps({"version": "1.0", "name": "T", "scene": {"frame_start": 1, "frame_end": 250, "frame_current": 1, "fps": 24},
        "render": {"engine": "EEVEE", "resolution_x": 320, "resolution_y": 240, "resolution_percentage": 50, "samples": 8, "use_denoising": True, "film_transparent": False, "output_format": "PNG", "output_path": "./render/"},
        "world": {"background_color": [0.05, 0.05, 0.05], "use_hdri": False, "hdri_path": None, "hdri_strength": 1.0},
        "objects": [], "materials": [], "cameras": [], "lights": [], "collections": [{"id": 0, "name": "Collection", "objects": [], "visible": True}],
        "metadata": {"created": "2026-01-01T00:00:00", "modified": "2026-01-01T00:00:00", "software": "blender-cli 1.0"}}))
    roots = {"python": box / "rp", "blood": box / "rb"}
    base = {}
    for impl, fn in (("python", python_cli), ("blood", blood)):
        rc, out, err = fn("preview", "live", "start", "--mode", "manual", "--root-dir", str(roots[impl]), project=work / "s.json")
        assert rc == 0, (impl, out, err)
        sess = pathlib.Path(json.loads(out)["_session_dir"])
        base[impl] = (sess, (sess / "session.json").read_text())
    base_session = {impl: json.loads(text) for impl, (_, text) in base.items()}

    def restore(impl, content):
        sess, _ = base[impl]
        session = json.loads(json.dumps(base_session[impl]))
        # give stop a real live process with a start marker
        command = [sys.executable, "-c", "import time; time.sleep(30)", "preview", "live", "monitor", "--session-dir", str(sess)]
        child = subprocess.Popen(command)
        children.append(child)
        session["poller"] = {"pid": child.pid, "running": True, "spawned_at": "2026-01-01T00:00:00Z", "command": command, "log_path": str(sess / "poller.log"), "process_start": marker(child.pid), "process_start_pid": child.pid}
        (sess / "session.json").write_text(json.dumps(session, indent=2) + "\n")
        tp = sess / "trajectory.json"
        if content is None:
            if tp.exists(): tp.unlink()
        else:
            tp.write_bytes(content)
        return sess, child

    deltas = []
    for name, content, py_error in CONTENTS:
        restored = {}
        for impl, fn in (("python", python_cli), ("blood", blood)):
            restored[impl] = restore(impl, content)
        # status then stop on the same live poller
        for cmd in ("status", "stop"):
            got = {}
            for impl, fn in (("python", python_cli), ("blood", blood)):
                rc, out, err = fn("preview", "live", cmd, "--root-dir", str(roots[impl]), project=work / "s.json")
                got[impl] = (rc, out, err, error_of(rc, out, err))
            p_rc, _, _, p_err = got["python"]
            b_rc, _, _, b_err = got["blood"]
            if cmd == "stop":
                if p_rc == 0:
                    check(f"{name} stop: both stop Python's poller", b_rc == 0 and "terminated" in got["blood"][1] and got["blood"][1].count('"terminated": true') == 1)
                else:
                    check(f"{name} stop: Blood stops when Python fails with {py_error}", b_rc == 0 and p_err[0] == py_error and got["blood"][1].count('"terminated": true') == 1, f"python={p_err[0]} expected={py_error}")
                if p_rc != 0: deltas.append((name, cmd, f"Python {p_err[0]}; Blood ok"))
            else:
                if p_rc == 0:
                    check(f"{name} status: matches Python success", b_rc == 0)
                else:
                    check(f"{name} status: Blood answers when Python fails with {py_error}", b_rc == 0 and p_err[0] == py_error, f"python={p_err[0]} expected={py_error}")
                    deltas.append((name, cmd, f"Python {p_err[0]}; Blood ok"))
        for impl in ("python", "blood"):
            child = restored[impl][1]
            if child.poll() is None:
                child.terminate()
                try: child.wait(timeout=2)
                except subprocess.TimeoutExpired: child.kill(); child.wait()

        # start and push on fresh manual sessions with the same trajectory
        expected_steps = 1
        if content:
            try:
                original = json.loads(content)
                if isinstance(original, dict) and isinstance(original.get("steps"), list):
                    expected_steps = len(original["steps"]) + 1
            except Exception:
                pass
        for cmd in ("start", "push"):
            got = {}
            for impl, fn in (("python", python_cli), ("blood", blood)):
                sess, _ = base[impl]
                (sess / "session.json").write_text(json.dumps(base_session[impl], indent=2) + "\n")
                tp = sess / "trajectory.json"
                if content is None:
                    if tp.exists(): tp.unlink()
                else:
                    tp.write_bytes(content)
                args = ["preview", "live", "start", "--mode", "manual", "--root-dir", str(roots[impl])] if cmd == "start" else ["preview", "live", "push", "--root-dir", str(roots[impl])]
                rc, out, err = fn(*args, project=work / "s.json")
                got[impl] = (rc, error_of(rc, out, err), tp.read_bytes() if tp.exists() else None)
            p_rc, p_err, p_bytes = got["python"]
            b_rc, b_err, b_bytes = got["blood"]
            changed_match = (p_bytes == content) == (b_bytes == content)
            if p_rc == 0 and b_rc == 0:
                ok = changed_match and p_bytes is not None and b_bytes is not None
                try:
                    pj, bj = json.loads(p_bytes), json.loads(b_bytes)
                    ok = ok and pj.get("step_count") == bj.get("step_count") == expected_steps
                except Exception:
                    ok = False
                check(f"{name} {cmd}: both succeed and write a trajectory", ok)
            elif p_rc != 0 and b_rc != 0:
                ok = p_err[0] == b_err[0] and changed_match
                check(f"{name} {cmd}: same error ({p_err[0]}) and file untouched", ok, f"blood={b_err}")
            else:
                # Only documented difference: Python start corrupts steps dict/str; Blood fails strictly.
                ok = cmd == "start" and name in ("steps dict", "steps str") and p_rc == 0 and b_rc != 0 and b_bytes == content
                check(f"{name} {cmd}: documented difference (Python ok, Blood {b_err[0]})", ok)
    print("Differences from Python:")
    for row in deltas:
        print(" -", " / ".join(row))
finally:
    cleanup_box()
sys.exit(bool(failed))
