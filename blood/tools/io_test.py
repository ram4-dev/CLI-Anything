#!/usr/bin/env python3
"""Checks that a failed write to stdout or stderr never exits 0, on the built adapters.
  tools/py.sh python tools/io_test.py NAME...
Reads each adapter's declaration from parity/cases/NAME.py, so adding an adapter doesn't edit this file:

  IO = {
      "plain": [...], "json": [...], "bad": [...],  # generic runs; omit them if it doesn't write on its own
      "env": {...},                                 # optional extra environment for the generic runs
      "own": [{"name": ..., "args": [...], "env": {...}, "out": "full"|"closed", "err": "full"|"closed",
               "exit": N, "contains": ..., "nonempty": True}],  # its own cases
  }
Runs each dist/cli-anything-NAME with its stdout or stderr on /dev/full (ENOSPC: exit 120, like CPython) and on a pipe
whose reader is already closed (EPIPE: exit 1 on stdout, 120 on stderr, like the Python harnesses), plain and --json,
plus a usage error on stderr. /dev/full doesn't exist on macOS: those checks are skipped there, the pipe checks run."""
import atexit, importlib.util, os, pathlib, shutil, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from py_iso import ensure; ensure()

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
CASES = ROOT / "parity" / "cases"
FULL = pathlib.Path("/dev/full")
ENV = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "LANG": "en_US.UTF-8"}

def run_in(binary, args, cwd, out="pipe", err="pipe", env_extra=None):
    env = {**ENV, "HOME": cwd, **(env_extra or {})}
    if out == "full" or err == "full":
        f = open(FULL, "wb")
        kw = {"stdout": f if out == "full" else subprocess.PIPE, "stderr": f if err == "full" else subprocess.PIPE}
        p = subprocess.run([binary, *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, timeout=120, **kw)
        f.close()
        return p.returncode, (p.stdout or b"").decode("utf8", "replace") if out != "full" else ""
    fds = {}
    def stream(which):
        if which == "closed":
            r, w = os.pipe(); os.close(r); fds[which] = w; return w
        return subprocess.PIPE
    kw = {"stdout": stream(out), "stderr": stream(err)}
    p = subprocess.Popen([binary, *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL, **kw)
    for w in fds.values(): os.close(w)
    so, se = p.communicate(timeout=120)
    return p.returncode, (so or b"").decode("utf8", "replace") + (se or b"").decode("utf8", "replace")

problems = []; checks = 0
def expect(name, what, got, want, text=""):
    global checks
    checks += 1
    if got != want: problems.append(f"✖ {name} {what}: exit {got}, expected {want}{(' (' + text.strip()[:120] + ')') if text else ''}")

def load(name):
    path = CASES / f"{name}.py"
    if not path.is_file():
        return None, f"✖ {name}: no parity/cases/{name}.py; add one that declares IO = {{...}} (see tools/io_test.py)"
    sys.path.insert(0, str(CASES))
    spec = importlib.util.spec_from_file_location(f"io_case_{name.replace('-', '_')}", path)
    m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m; spec.loader.exec_module(m)
    io = getattr(m, "IO", None)
    if not isinstance(io, dict):
        return None, f"✖ {name}: parity/cases/{name}.py has no IO = {{...}}; add it with \"plain\", \"json\" and \"bad\" commands (or only \"own\" cases if it doesn't write on its own), optional \"env\", and \"own\" runs"
    if not any(k in io for k in ("plain", "json")) and not io.get("own"):
        return None, f"✖ {name}: IO in parity/cases/{name}.py needs \"plain\" and \"json\" commands, or \"own\" cases (each with \"name\", \"args\", \"exit\")"
    return io, None

def generic(name, binary, io):
    box = pathlib.Path(tempfile.mkdtemp(prefix="io_test-"))
    try:
        env_extra = io.get("env")
        for what, args in (("plain", io.get("plain")), ("--json", io.get("json"))):
            if not args: continue
            rc, out = run_in(binary, args, str(box), env_extra=env_extra)
            expect(name, f"{what} normal", rc, 0, out)
            if rc == 0 and not out.strip(): problems.append(f"✖ {name} {what} normal: wrote nothing")
            if FULL.exists():
                rc, out = run_in(binary, args, str(box), out="full", env_extra=env_extra)
                expect(name, f"{what} stdout /dev/full", rc, 120, out)
            rc, out = run_in(binary, args, str(box), out="closed", env_extra=env_extra)
            expect(name, f"{what} stdout closed pipe", rc, 1, out)
        bad = io.get("bad")
        if bad:
            if FULL.exists():
                rc, out = run_in(binary, bad, str(box), err="full", env_extra=env_extra)
                expect(name, "error stderr /dev/full", rc, 120, out)
            rc, out = run_in(binary, bad, str(box), err="closed", env_extra=env_extra)
            expect(name, "error stderr closed pipe", rc, 120, out)
    finally:
        shutil.rmtree(box, ignore_errors=True)

def own(name, binary, io):
    for c in io.get("own") or []:
        out_mode, err_mode = c.get("out", "pipe"), c.get("err", "pipe")
        if not FULL.exists() and "full" in (out_mode, err_mode): continue
        box = pathlib.Path(tempfile.mkdtemp(prefix="io_test-"))
        try:
            rc, text = run_in(binary, c["args"], str(box), out=out_mode, err=err_mode, env_extra=c.get("env"))
            expect(name, c["name"], rc, c["exit"], text)
            if "contains" in c and c["contains"] not in text:
                problems.append(f"✖ {name} {c['name']}: missing {c['contains']!r} in {text[:120]!r}")
            if c.get("nonempty") and not text.strip():
                problems.append(f"✖ {name} {c['name']}: wrote nothing")
        finally:
            shutil.rmtree(box, ignore_errors=True)

names = sys.argv[1:]
if not names:
    print("no adapters given: io_test skipped"); sys.exit(0)
if not FULL.exists():
    print("/dev/full not available (macOS?): full-disk checks skipped, pipe checks only")
for name in names:
    binary = str(DIST / f"cli-anything-{name}")
    if not pathlib.Path(binary).is_file():
        problems.append(f"✖ {name}: no binary at {binary}"); continue
    io, err = load(name)
    if err: problems.append(err); continue
    generic(name, binary, io); own(name, binary, io)
if problems:
    print("\n".join(problems)); sys.exit(1)
print(f"io: {len(names)} adapters, {checks} checks, all write failures exit non-zero")
