#!/usr/bin/env python3
"""Checks that a failed write to stdout or stderr never exits 0, on the built adapters.
  tools/py.sh python tools/io_test.py NAME...
Runs each dist/cli-anything-NAME with its stdout or stderr on /dev/full (ENOSPC: exit 120, like CPython) and on a pipe
whose reader is already closed (EPIPE: exit 1 on stdout, 120 on stderr, like the Python harnesses), plain and --json,
plus a usage error on stderr. /dev/full doesn't exist on macOS: those checks are skipped there, the pipe checks run.
The ollama checks start parity/fake_ollama.py and also stream its live output."""
import atexit, os, pathlib, shutil, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from py_iso import ensure; ensure()

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
FULL = pathlib.Path("/dev/full")
# Browser asks `npx @apireno/domshell --version`; parity/cases/browser.py's fake npx answers without npm or the net.
FAKE_NPX = pathlib.Path(tempfile.mkdtemp(prefix="io_test-npx-"))
atexit.register(shutil.rmtree, FAKE_NPX, True)
(FAKE_NPX / "npx").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{ROOT / "parity" / "fake_domshell.py"}" "$@"\n')
(FAKE_NPX / "npx").chmod(0o755)
BROWSER_ENV = {"PATH": f"{FAKE_NPX}:/usr/bin:/bin"}
CMDS = {
    "ollama": (["session", "status"], ["--json", "session", "status"], ["nope"]),
    "obsidian": (["session", "status"], ["--json", "session", "status"], ["nope"]),
    "drawio": (["export", "formats"], ["--json", "export", "formats"], ["nope"]),
    "browser": (["session", "status"], ["--json", "session", "status"], ["nope"]),
    "blender": (["render", "presets"], ["--json", "render", "presets"], ["nope"]),
    "openscreen": (["export", "presets"], ["--json", "export", "presets"], ["nope"]),
}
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

def check(adapter, binary, extra=None, env_extra=None):
    os.makedirs_dummy = None
    box = pathlib.Path(tempfile.mkdtemp(prefix="io_test-"))
    try:
        plain, js, bad = CMDS[adapter]
        if extra: plain, js = extra[0], extra[1]
        for what, args in (("plain", plain), ("--json", js)):
            rc, out = run_in(binary, args, str(box), env_extra=env_extra)
            expect(adapter, f"{what} normal", rc, 0, out)
            checks_bad = out is None
            if rc == 0 and not out.strip(): problems.append(f"✖ {adapter} {what} normal: wrote nothing")
            if FULL.exists():
                rc, out = run_in(binary, args, str(box), out="full", env_extra=env_extra)
                expect(adapter, f"{what} stdout /dev/full", rc, 120, out)
            rc, out = run_in(binary, args, str(box), out="closed", env_extra=env_extra)
            expect(adapter, f"{what} stdout closed pipe", rc, 1, out)
        # A usage error writes stderr (unless the adapter has no such command).
        if bad:
            if FULL.exists():
                rc, out = run_in(binary, bad, str(box), err="full", env_extra=env_extra)
                expect(adapter, "error stderr /dev/full", rc, 120, out)
            rc, out = run_in(binary, bad, str(box), err="closed", env_extra=env_extra)
            expect(adapter, "error stderr closed pipe", rc, 120, out)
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
    if name == "browser": check(name, binary, env_extra=BROWSER_ENV)
    elif name == "intelwatch":
        # Everything goes straight to npx, so the adapter's only write is the missing-npx error. With npx present it
        # forwards; the comparison of what it forwards is in parity/cases/intelwatch.py.
        box = pathlib.Path(tempfile.mkdtemp(prefix="io_test-intelwatch-"))
        fake = pathlib.Path(tempfile.mkdtemp(prefix="io_test-intelwatch-npx-"))
        (fake / "npx").write_text('#!/bin/sh\necho ok\n'); (fake / "npx").chmod(0o755)
        try:
            for what, args in (("plain", ["--query", "x"]), ("--json", ["--json", "--query", "x"])):
                rc, out = run_in(binary, args, str(box), env_extra={"PATH": f"{fake}:/usr/bin:/bin"})
                expect(name, f"{what} forwards", rc, 0, out)
                if out != "ok\n": problems.append(f"✖ {name} {what} forwards: got {out!r}")
            ep = {"PATH": "/nonexistent"}
            rc, out = run_in(binary, ["--query", "x"], str(box), env_extra=ep)
            expect(name, "missing npx normal", rc, 1, out)
            if "Error: 'npx' command not found" not in out: problems.append(f"✖ {name} missing npx normal: {out[:120]!r}")
            if FULL.exists():
                rc, out = run_in(binary, ["--query", "x"], str(box), err="full", env_extra=ep)
                expect(name, "missing npx stderr /dev/full", rc, 120, out)
                rc, out = run_in(binary, ["--query", "x"], str(box), out="full", env_extra=ep)
                expect(name, "missing npx stdout /dev/full", rc, 1, out)
            rc, out = run_in(binary, ["--query", "x"], str(box), err="closed", env_extra=ep)
            expect(name, "missing npx stderr closed pipe", rc, 120, out)
            rc, out = run_in(binary, ["--help=x"], str(box))
            expect(name, "usage error normal", rc, 2, out)
            if FULL.exists():
                rc, out = run_in(binary, ["--help=x"], str(box), err="full")
                expect(name, "usage error stderr /dev/full", rc, 120, out)
            rc, out = run_in(binary, ["--help=x"], str(box), err="closed")
            expect(name, "usage error stderr closed pipe", rc, 120, out)
        finally:
            shutil.rmtree(box, ignore_errors=True); shutil.rmtree(fake, ignore_errors=True)
    elif name != "pm2": check(name, binary)
    if name == "browser":
        # Without npx the harness writes its own error on stderr and hint on stdout before kit.start prints anything.
        box = pathlib.Path(tempfile.mkdtemp(prefix="io_test-browser-"))
        ep = {"PATH": "/nonexistent"}
        try:
            rc, out = run_in(binary, ["fs", "pwd"], str(box), env_extra=ep)
            expect(name, "dependency error normal", rc, 1, out)
            if FULL.exists():
                rc, out = run_in(binary, ["fs", "pwd"], str(box), out="full", env_extra=ep)
                expect(name, "dependency error stdout /dev/full", rc, 120, out)
                rc, out = run_in(binary, ["fs", "pwd"], str(box), err="full", env_extra=ep)
                expect(name, "dependency error stderr /dev/full", rc, 120, out)
            rc, out = run_in(binary, ["fs", "pwd"], str(box), out="closed", env_extra=ep)
            expect(name, "dependency error stdout closed pipe", rc, 1, out)
            rc, out = run_in(binary, ["fs", "pwd"], str(box), err="closed", env_extra=ep)
            expect(name, "dependency error stderr closed pipe", rc, 120, out)
        finally:
            shutil.rmtree(box, ignore_errors=True)
    if name == "pm2":
        # Every command goes through `pm2`, which here is a stand-in in PATH that answers jlist with an empty list.
        box = pathlib.Path(tempfile.mkdtemp(prefix="io_test-pm2-"))
        fake = pathlib.Path(tempfile.mkdtemp(prefix="io_test-pm2-bin-"))
        (fake / "pm2").write_text('#!/bin/sh\nif [ "$1" = jlist ]; then echo "[]"; else echo ok; fi\n'); (fake / "pm2").chmod(0o755)
        state = box / "pm2-state.json"; state.write_text("[]")
        ep = {"PATH": f"{fake}:/usr/bin:/bin", "FAKE_PM2_STATE": str(state)}
        try:
            for what, args in (("plain", ["process", "list"]), ("--json", ["--json", "process", "list"])):
                rc, out = run_in(binary, args, str(box), env_extra=ep)
                expect(name, f"{what} normal", rc, 0, out)
                if not out.strip(): problems.append(f"✖ {name} {what} normal: wrote nothing")
                if FULL.exists():
                    rc, out = run_in(binary, args, str(box), out="full", env_extra=ep)
                    expect(name, f"{what} stdout /dev/full", rc, 120, out)
                rc, out = run_in(binary, args, str(box), out="closed", env_extra=ep)
                expect(name, f"{what} stdout closed pipe", rc, 1, out)
            # Without pm2 the harness prints an uncaught RuntimeError traceback on stderr and exits 1.
            nop = {"PATH": "/nonexistent"}
            rc, out = run_in(binary, ["process", "list"], str(box), env_extra=nop)
            expect(name, "missing pm2 normal", rc, 1, out)
            if "RuntimeError: pm2 not found on this system" not in out: problems.append(f"✖ {name} missing pm2 normal: {out[:120]!r}")
            if FULL.exists():
                rc, out = run_in(binary, ["process", "list"], str(box), err="full", env_extra=nop)
                expect(name, "missing pm2 stderr /dev/full", rc, 120, out)
            rc, out = run_in(binary, ["process", "list"], str(box), err="closed", env_extra=nop)
            expect(name, "missing pm2 stderr closed pipe", rc, 120, out)
            # `process describe` of a missing process prints its line on stderr and exits 1 (`sys.exit(1)`).
            rc, out = run_in(binary, ["process", "describe", "x"], str(box), env_extra=ep)
            expect(name, "describe missing normal", rc, 1, out)
            if FULL.exists():
                rc, out = run_in(binary, ["process", "describe", "x"], str(box), err="full", env_extra=ep)
                expect(name, "describe missing stderr /dev/full", rc, 120, out)
            rc, out = run_in(binary, ["process", "describe", "x"], str(box), err="closed", env_extra=ep)
            expect(name, "describe missing stderr closed pipe", rc, 1, out)
            rc, out = run_in(binary, ["nope"], str(box), env_extra=ep)
            expect(name, "usage error normal", rc, 2, out)
            if FULL.exists():
                rc, out = run_in(binary, ["nope"], str(box), err="full", env_extra=ep)
                expect(name, "usage error stderr /dev/full", rc, 120, out)
            rc, out = run_in(binary, ["nope"], str(box), err="closed", env_extra=ep)
            expect(name, "usage error stderr closed pipe", rc, 120, out)
        finally:
            shutil.rmtree(box, ignore_errors=True); shutil.rmtree(fake, ignore_errors=True)
    if name == "ollama":
        sys.path.insert(0, str(ROOT / "parity" / "cases"))
        from _server import start
        port = start("fake_ollama.py"); host = f"http://127.0.0.1:{port}"
        box = pathlib.Path(tempfile.mkdtemp(prefix="io_test-ollama-"))
        try:
            for what, args in (("stream generate", ["--host", host, "generate", "text", "-m", "x", "-p", "hola"]),
                               ("stream pull", ["--host", host, "model", "pull", "pprog"])):
                if FULL.exists():
                    rc, out = run_in(binary, args, str(box), out="full")
                    expect(name, f"{what} stdout /dev/full", rc, 120, out)
                rc, out = run_in(binary, args, str(box), out="closed")
                expect(name, f"{what} stdout closed pipe", rc, 1, out)
        finally:
            shutil.rmtree(box, ignore_errors=True)
if problems:
    print("\n".join(problems)); sys.exit(1)
print(f"io: {len(names)} adapters, {checks} checks, all write failures exit non-zero")
