#!/usr/bin/env python3
"""Checks that a failed write to stdout or stderr never exits 0, on the built adapters.
  tools/py.sh python tools/io_test.py NAME...
Reads each adapter's declaration from parity/cases/NAME.py, so adding an adapter doesn't edit this file:

  IO = {
      "plain": [...], "json": [...], "bad": [...],  # generic runs; all three or none (none when it doesn't write itself)
      "env": {...},                                 # optional extra environment for the generic runs
      "own": [{"name": ..., "args": [...], "env": {...}, "out": "pipe"|"full"|"closed", "err": "pipe"|"full"|"closed",
               "exit": N, "contains": ..., "nonempty": True, "output": "exact text"}],  # its own cases
  }
A declaration with an unknown key (also inside an "own" case), an empty list or command, a mode that isn't "pipe",
"full" or "closed", or that ends up running no checks fails, saying what is wrong.
Runs each built program (dist/<command name from the harness's setup.py>) with its stdout or stderr on /dev/full (ENOSPC: exit 120, like CPython) and on a pipe
whose reader is already closed (EPIPE: exit 1 on stdout, 120 on stderr, like the Python harnesses), plain and --json,
plus a usage error on stderr. "contains", "nonempty" and "output" (the whole text) on an own case are checks too. /dev/full doesn't exist on macOS: those checks are skipped there, the pipe checks run."""
import importlib.util, os, pathlib, shutil, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from py_iso import ensure; ensure()
from entry import program
from tmpdir import mkdtemp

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
    try:
        so, se = p.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        p.kill()
        so, se = p.communicate()
        raise
    return p.returncode, (so or b"").decode("utf8", "replace") + (se or b"").decode("utf8", "replace")

problems = []; checks = 0
def expect(name, what, got, want, text=""):
    global checks
    checks += 1
    if got != want: problems.append(f"✖ {name} {what}: exit {got}, expected {want}{(' (' + text.strip()[:120] + ')') if text else ''}")

TOP_KEYS = {"plain", "json", "bad", "env", "own"}
OWN_KEYS = {"name", "args", "env", "out", "err", "exit", "contains", "nonempty", "output"}
MODES = {"pipe", "full", "closed"}

def validate(name, io):
    """Why this IO can't be used, or None. A typo must fail, not quietly run fewer checks."""
    def bad(msg): return f"✖ {name}: IO in parity/cases/{name}.py {msg}"
    for k in io:
        if k not in TOP_KEYS: return bad(f"has an unknown key {k!r}; the keys are {', '.join(sorted(TOP_KEYS))}")
    generic = [k for k in ("plain", "json", "bad") if k in io]
    if generic and len(generic) != 3: return bad(f"declares {', '.join(generic)} but not all of \"plain\", \"json\" and \"bad\" (or none of them, with \"own\" cases)")
    for k in generic:
        if not isinstance(io[k], list) or not io[k] or not all(isinstance(x, str) for x in io[k]):
            return bad(f"\"{k}\" must be a non-empty list of arguments")
    if "env" in io and not isinstance(io["env"], dict): return bad('"env" must be a dict')
    if "own" in io and (not isinstance(io["own"], list) or not io["own"]): return bad('"own" must be a non-empty list of cases')
    own = io.get("own", [])
    if not all(isinstance(c, dict) for c in own): return bad('"own" must be a list of cases')
    for i, c in enumerate(own):
        for k in c:
            if k not in OWN_KEYS: return bad(f'own case {i} ({c.get("name", "?")!r}) has an unknown key {k!r}; the keys are {", ".join(sorted(OWN_KEYS))}')
        if not isinstance(c.get("name"), str) or not c["name"]: return bad(f'own case {i} needs a "name"')
        if not isinstance(c.get("args"), list) or not all(isinstance(x, str) for x in c["args"]): return bad(f'own case {i} needs "args" as a list of strings')
        for m in ("out", "err"):
            if m in c and c[m] not in MODES: return bad(f'own case {i} ({c["name"]!r}) has {m}={c[m]!r}; it must be "pipe", "full" or "closed"')
        if not isinstance(c.get("exit"), int) or isinstance(c.get("exit"), bool): return bad(f'own case {i} ({c["name"]!r}) needs "exit" as a number')
        if "contains" in c and not isinstance(c["contains"], str): return bad(f'own case {i} ({c["name"]!r}) needs "contains" as text')
        if "nonempty" in c and not isinstance(c["nonempty"], bool): return bad(f'own case {i} ({c["name"]!r}) needs "nonempty" as true or false')
        if "output" in c and not isinstance(c["output"], str): return bad(f'own case {i} ({c["name"]!r}) needs "output" as text')
        if "env" in c and not isinstance(c["env"], dict): return bad(f'own case {i} ({c["name"]!r}) needs "env" as a dict')
    if not generic and not own:
        return bad('needs "plain", "json" and "bad" commands, or "own" cases (each with "name", "args" and "exit")')
    return None

def expect_text(name, what, ok, why):
    global checks
    checks += 1
    if not ok: problems.append(f"✖ {name} {what}: {why}")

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
    err = validate(name, io)
    if err: return None, err
    return io, None

def generic(name, binary, io):
    box = pathlib.Path(mkdtemp("io_test-"))
    try:
        env_extra = io.get("env")
        for what, args in (("plain", io.get("plain")), ("--json", io.get("json"))):
            if not args: continue
            rc, out = run_in(binary, args, str(box), env_extra=env_extra)
            expect(name, f"{what} normal", rc, 0, out)
            if rc == 0: expect_text(name, f"{what} normal", bool(out.strip()), "wrote nothing")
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
        box = pathlib.Path(mkdtemp("io_test-"))
        try:
            rc, text = run_in(binary, c["args"], str(box), out=out_mode, err=err_mode, env_extra=c.get("env"))
            expect(name, c["name"], rc, c["exit"], text)
            if "contains" in c:
                expect_text(name, c["name"], c["contains"] in text, f"missing {c['contains']!r} in {text[:120]!r}")
            if "nonempty" in c:
                expect_text(name, c["name"], bool(text.strip()), "wrote nothing")
            if "output" in c:
                expect_text(name, c["name"], text == c["output"], f"got {text[:120]!r}, expected {c['output'][:120]!r}")
        finally:
            shutil.rmtree(box, ignore_errors=True)

names = sys.argv[1:]
if not names:
    print("no adapters given: io_test skipped"); sys.exit(0)
if not FULL.exists():
    print("/dev/full not available (macOS?): full-disk checks skipped, pipe checks only")
for name in names:
    binary = str(DIST / program(name))
    if not pathlib.Path(binary).is_file():
        problems.append(f"✖ {name}: no binary at {binary}"); continue
    io, err = load(name)
    if err: problems.append(err); continue
    before = checks
    generic(name, binary, io); own(name, binary, io)
    if checks == before: problems.append(f"✖ {name}: IO in parity/cases/{name}.py ran no checks")
if problems:
    print("\n".join(problems)); sys.exit(1)
print(f"io: {len(names)} adapters, {checks} checks, all write failures exit non-zero")
