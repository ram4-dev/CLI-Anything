#!/usr/bin/env python3
"""Runs the Ctrl-C contract against the small probe in tools/kitcheck (KITCHECK_CTRLC_PROBE=1) and against the
same probe started with SIGINT ignored (tools/ctrlc_ignored.sh). A signal is sent only after the probe wrote a
marker or filled a pipe, never after a fixed wait. Every aborting test passes on the probe and fails on the
ignoring version; the already-ignored and ordinary output/exit-code tests pass on both.
Usage: tools/py.sh python tools/ctrlc_test.py [dist/kitcheck] [--verbose]
"""
import errno, fcntl, os, pathlib, pty, select, signal, struct, subprocess, sys, termios, tempfile, threading, time

ROOT = pathlib.Path(__file__).resolve().parents[1]
BIN = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ROOT / "dist" / "kitcheck"
IGNORED = ROOT / "tools" / "ctrlc_ignored.sh"
VERBOSE = "-v" in sys.argv or "--verbose" in sys.argv
PATTERN = b"0123456789" * 200000
HELP = b"h" * 300000 + b"\n"
USAGE = b"Usage: ctrlc-probe " + b"u" * 100000
VERSION = b"v" * 300000 + b"\n"
ABORTED = b"\nAborted!\n"
F_GETPIPE_SZ = getattr(fcntl, "F_GETPIPE_SZ", 1032)
F_SETPIPE_SZ = getattr(fcntl, "F_SETPIPE_SZ", 1031)
FIONREAD = getattr(termios, "FIONREAD", 0x541B)
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ctrlc-test-", dir=os.environ.get("TMPDIR") or None))
seq = 0

def new_path(name):
    global seq
    seq += 1
    return str(TMP / f"{seq}-{name}")

def env_for(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ("KITCHECK_CTRLC_PROBE",)}
    env.update({"KITCHECK_CTRLC_PROBE": "1", "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"})
    env.update(extra)
    return env

def argv_for(ignored, *args):
    cmd = [str(BIN), *args]
    return [str(IGNORED), *cmd] if ignored else cmd

def wait_file(path, proc=None, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if os.path.exists(path):
            return True
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.002)
    return False

def finish(proc, timeout=4):
    try:
        out, err = proc.communicate(timeout=timeout)
        return True, proc.returncode, out or b"", err or b""
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            out, err = proc.communicate(timeout=2)
        except Exception:
            out, err = b"", b""
        return False, None, out or b"", err or b""

def send_int(proc):
    proc.send_signal(signal.SIGINT)

def drain(fd):
    os.set_blocking(fd, False)
    out = b""
    while True:
        try:
            part = os.read(fd, 65536)
        except BlockingIOError:
            break
        except OSError as e:
            if e.errno == errno.EINTR:
                continue
            break
        if not part:
            break
        out += part
    return out

def pipe_size(fd):
    try:
        return fcntl.fcntl(fd, F_GETPIPE_SZ)
    except OSError:
        return 65536

def bytes_ready(fd):
    buf = array_u32()
    try:
        fcntl.ioctl(fd, FIONREAD, buf, True)
        return buf[0]
    except OSError:
        return 0

def array_u32():
    import array
    return array.array("i", [0])

def wait_bytes(fd, want, proc=None, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if bytes_ready(fd) >= want:
            return True
        if proc is not None and proc.poll() is not None:
            return bytes_ready(fd) >= want
        time.sleep(0.002)
    return False

def abort_run(cmd, marker, *, stdout=None, stderr=None, stdin=None, env=None, preexec=None, timeout=4, signal_when="marker", after_signal=None):
    """Start cmd, wait for marker (or pipe full), send SIGINT, expect Aborted exit 1."""
    p = subprocess.Popen(cmd, env=env, stdin=stdin or subprocess.DEVNULL, stdout=stdout or subprocess.PIPE,
                         stderr=stderr or subprocess.PIPE, preexec_fn=preexec)
    if signal_when == "marker":
        if marker is not None and not wait_file(marker, p):
            ok, rc, out, err = finish(p)
            return False, f"never reached marker (rc={rc})"
    if after_signal is not None:
        after_signal(p)
    else:
        send_int(p)
    ok, rc, out, err = finish(p, timeout)
    if not ok:
        return False, "did not abort (timeout)"
    if rc != 1:
        return False, f"exit {rc}, wanted 1 (out={out[:60]!r} err={err[:60]!r})"
    return True, (rc, out, err)

def wait_pty_blocked(master, proc, timeout=15):
    """Wait until the pty already has bytes and the probe sleeps in the kernel (blocked writing to it)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            return False
        n = bytes_ready(master)
        if n > 0:
            try:
                state = ""
                for line in open(f"/proc/{proc.pid}/status"):
                    if line.startswith("State:"):
                        state = line.split()[1]
                        break
                wchan = open(f"/proc/{proc.pid}/wchan").read().strip()
                if state in ("S", "D") and wchan not in ("", "0"):
                    return True
            except OSError:
                if n >= 1024:
                    return True
        time.sleep(0.002)
    return False

def pty_same_stream_check(ignored, slow):
    master, slave = pty.openpty()
    marker = new_path("pty-both.marker")
    p = subprocess.Popen(argv_for(ignored, "big"), env=env_for(CTRLC_MARKER=marker, CTRLC_SIZE="20000000"), stdout=slave, stderr=slave)
    os.close(slave)
    offset = 0
    try:
        if not wait_file(marker, p):
            finish(p); return False, "never reached marker"
        if not wait_pty_blocked(master, p):
            finish(p); return False, "terminal never filled"
        if slow:
            offset = len(os.read(master, 1024))
            if not wait_pty_blocked(master, p):
                finish(p); return False, "terminal never refilled"
        before = bytes_ready(master)
        send_int(p)
        ok, rc, _, _ = finish(p, 4)
        data = drain(master)
    finally:
        try: os.close(master)
        except OSError: pass
    if not ok:
        return False, "did not abort (timeout)"
    crlf_aborted = ABORTED.replace(b"\n", b"\r\n")
    if data.endswith(crlf_aborted):
        body = data[:-len(crlf_aborted)]
    elif data.endswith(ABORTED):
        body = data[:-len(ABORTED)]
    else:
        body = data
    want = PATTERN[offset:offset + len(body)]
    good = rc == 1 and len(data) <= 100000 and offset + len(body) <= len(PATTERN) and body == want
    return good, f"rc={rc} before={before} after={len(data)} offset={offset} err_tail={data[-20:]!r}"

def check_abort_pty_same(ignored):
    return pty_same_stream_check(ignored, False)

def check_abort_pty_same_slow(ignored):
    return pty_same_stream_check(ignored, True)

def check_aborted_once(ignored):
    marker = new_path("repeat.marker"); hit = new_path("repeat.hit")
    p = subprocess.Popen(argv_for(ignored, "check"), env=env_for(CTRLC_MARKER=marker, CTRLC_HIT=hit), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not wait_file(marker, p):
        finish(p); return False, "never reached marker"
    for _ in range(3):
        send_int(p)
    ok, rc, out, err = finish(p, 4)
    if not ok:
        return False, "did not abort (timeout)"
    good = rc == 1 and out == b"" and err == ABORTED and not os.path.exists(hit)
    return good, f"rc={rc} out={out!r} err={err!r}"

# ---- the checks: each returns (ok, detail); aborting ones must fail on the ignored probe ----

def check_normal(ignored):
    p = subprocess.Popen(argv_for(ignored, "normal"), env=env_for(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ok, rc, out, err = finish(p)
    return ok and rc == 0 and out == b"ok\n" and err == b"", f"rc={rc} out={out!r} err={err!r}"

def check_file_output(ignored):
    path = new_path("big.out")
    with open(path, "wb") as f:
        p = subprocess.Popen(argv_for(ignored, "big"), env=env_for(CTRLC_MARKER="", CTRLC_SIZE="2000000"), stdout=f, stderr=subprocess.PIPE)
        ok, rc, out, err = finish(p)
    data = pathlib.Path(path).read_bytes()
    return ok and rc == 0 and data == PATTERN and err == b"", f"rc={rc} len={len(data)} err={err!r}"

def check_dev_full_stdout(ignored):
    with open("/dev/full", "wb") as full:
        p = subprocess.Popen(argv_for(ignored, "big"), env=env_for(CTRLC_MARKER=""), stdout=full, stderr=subprocess.PIPE)
        ok, rc, out, err = finish(p)
    return ok and rc == 120 and err == b"", f"rc={rc} err={err!r}"

def check_dev_full_stderr_usage(ignored):
    with open("/dev/full", "wb") as full:
        p = subprocess.Popen(argv_for(ignored, "nope"), env=env_for(), stdout=subprocess.PIPE, stderr=full)
        ok, rc, out, err = finish(p)
    return ok and rc == 120 and out == b"", f"rc={rc} out={out[:60]!r}"

def check_closed_stdout_pipe(ignored):
    r, w = os.pipe()
    os.close(r)
    try:
        p = subprocess.Popen(argv_for(ignored, "big"), env=env_for(CTRLC_MARKER=""), stdout=w, stderr=subprocess.PIPE)
        os.close(w); w = None
        ok, rc, out, err = finish(p)
    finally:
        if w is not None:
            os.close(w)
    return ok and rc == 1 and err == b"", f"rc={rc} err={err!r}"

def check_closed_stderr_pipe_usage(ignored):
    r, w = os.pipe()
    os.close(r)
    try:
        p = subprocess.Popen(argv_for(ignored, "nope"), env=env_for(), stdout=subprocess.PIPE, stderr=w)
        os.close(w); w = None
        ok, rc, out, err = finish(p)
    finally:
        if w is not None:
            os.close(w)
    return ok and rc == 120 and out == b"", f"rc={rc} out={out[:60]!r}"

def check_stdin_line(ignored):
    marker = new_path("in.marker")
    p = subprocess.Popen(argv_for(ignored, "input"), env=env_for(CTRLC_MARKER=marker), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not wait_file(marker, p):
        finish(p); return False, "never reached marker"
    ok, rc, out, err = finish(p, 4) if False else (None, None, b"", b"")
    try:
        out, err = p.communicate(input=b"hola\n", timeout=4)
        ok = True; rc = p.returncode
    except subprocess.TimeoutExpired:
        p.kill(); out, err = p.communicate(); ok = False; rc = None
    return ok and rc == 0 and out == b"line:hola\n" and err == b"", f"rc={rc} out={out!r} err={err!r}"

def check_fifo_data(ignored):
    fifo = new_path("data.fifo"); os.mkfifo(fifo)
    marker = new_path("fifo.marker")
    p = subprocess.Popen(argv_for(ignored, "fifo"), env=env_for(CTRLC_MARKER=marker, CTRLC_PATH=fifo), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not wait_file(marker, p):
        finish(p); return False, "never reached marker"
    def writer():
        with open(fifo, "wb") as f:
            f.write(b"fifo data\n")
    t = threading.Thread(target=writer); t.start()
    ok, rc, out, err = finish(p)
    t.join(timeout=4)
    return ok and rc == 0 and out == b"fifo data\n" and err == b"", f"rc={rc} out={out!r} err={err!r}"

def check_abort_wait(ignored):
    marker = new_path("wait.marker"); hit = new_path("wait.hit")
    res = abort_run(argv_for(ignored, "wait"), marker, env=env_for(CTRLC_MARKER=marker, CTRLC_HIT=hit))
    if not res[0]: return res
    rc, out, err = res[1]
    return out == b"" and err == ABORTED and not os.path.exists(hit), f"rc={rc} out={out!r} err={err!r} hit={os.path.exists(hit)}"

def check_abort_check(ignored):
    marker = new_path("check.marker"); hit = new_path("check.hit")
    res = abort_run(argv_for(ignored, "check"), marker, env=env_for(CTRLC_MARKER=marker, CTRLC_HIT=hit))
    if not res[0]: return res
    rc, out, err = res[1]
    return out == b"" and err == ABORTED and not os.path.exists(hit), f"rc={rc} out={out!r} err={err!r} hit={os.path.exists(hit)}"

def check_abort_save(ignored):
    marker = new_path("save.marker"); path = new_path("saved.txt")
    res = abort_run(argv_for(ignored, "save"), marker, env=env_for(CTRLC_MARKER=marker, CTRLC_PATH=path))
    if not res[0]: return res
    rc, out, err = res[1]
    data = pathlib.Path(path).read_bytes() if os.path.exists(path) else b""
    return out == b"" and err == ABORTED and data == b"saved\n", f"rc={rc} out={out!r} err={err!r} data={data!r}"

def check_abort_stdin(ignored):
    marker = new_path("stdin.marker")
    p = subprocess.Popen(argv_for(ignored, "input"), env=env_for(CTRLC_MARKER=marker), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not wait_file(marker, p):
        finish(p); return False, "never reached marker"
    send_int(p)
    try:
        rc = p.wait(timeout=4)
        out = p.stdout.read(); err = p.stderr.read()
    except subprocess.TimeoutExpired:
        p.kill(); p.wait(); p.stdin.close(); p.stdout.close(); p.stderr.close()
        return False, "did not abort (timeout)"
    try: p.stdin.close()
    except Exception: pass
    p.stdout.close(); p.stderr.close()
    return rc == 1 and out == b"" and err == ABORTED, f"rc={rc} out={out!r} err={err!r}"

def check_abort_fifo(ignored):
    fifo = new_path("wait.fifo"); os.mkfifo(fifo)
    marker = new_path("fifo-abort.marker")
    res = abort_run(argv_for(ignored, "fifo"), marker, env=env_for(CTRLC_MARKER=marker, CTRLC_PATH=fifo))
    if not res[0]: return res
    rc, out, err = res[1]
    return out == b"" and err == ABORTED, f"rc={rc} out={out!r} err={err!r}"

def check_abort_stdout_pipe(ignored):
    marker = new_path("big.marker")
    r, w = os.pipe()
    size = 4096
    try:
        fcntl.fcntl(w, F_SETPIPE_SZ, size)
        size = pipe_size(w)
    except OSError:
        size = pipe_size(w)
    p = subprocess.Popen(argv_for(ignored, "big"), env=env_for(CTRLC_MARKER=marker, CTRLC_SIZE="2000000"), stdout=w, stderr=subprocess.PIPE)
    os.close(w)
    if not wait_file(marker, p) or not wait_bytes(r, 1, p):
        finish(p); os.close(r); return False, "no output reached the pipe"
    send_int(p)
    ok, rc, _, err = finish(p, 4)
    data = drain(r); os.close(r)
    if not ok: return False, "did not abort (timeout)"
    good = rc == 1 and err == ABORTED and 0 < len(data) <= len(PATTERN) and PATTERN.startswith(data)
    return good, f"rc={rc} bytes={len(data)} err={err[:40]!r} prefix={PATTERN.startswith(data[:len(data)])}"

def check_abort_unread_pty(ignored):
    master, slave = pty.openpty()
    marker = new_path("pty.marker")
    p = subprocess.Popen(argv_for(ignored, "big"), env=env_for(CTRLC_MARKER=marker, CTRLC_SIZE="2000000"), stdout=slave, stderr=subprocess.PIPE)
    os.close(slave)
    if not wait_file(marker, p):
        finish(p); os.close(master); return False, "never reached marker"
    end = time.monotonic() + 10
    ready = False
    while time.monotonic() < end:
        if bytes_ready(master) >= 2048:
            ready = True; break
        if p.poll() is not None: break
        time.sleep(0.002)
    if not ready:
        finish(p); data = drain(master); os.close(master); return False, f"terminal never filled ({len(data)} bytes)"
    send_int(p)
    ok, rc, _, err = finish(p, 4)
    data = drain(master); os.close(master)
    if not ok: return False, "did not abort (timeout)"
    good = rc == 1 and err == ABORTED and 0 < len(data) <= len(PATTERN) and PATTERN.startswith(data)
    return good, f"rc={rc} bytes={len(data)} err={err[:40]!r}"

def blocked_output_check(ignored, args, which, expected):
    r, w = os.pipe()
    try:
        fcntl.fcntl(w, F_SETPIPE_SZ, 4096)
        size = pipe_size(w)
    except OSError:
        size = pipe_size(w)
    kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    kw[which] = w
    p = subprocess.Popen(argv_for(ignored, *args), env=env_for(), **kw)
    os.close(w)
    if not wait_bytes(r, 1, p):
        finish(p); os.close(r); return False, "no output reached the pipe"
    send_int(p)
    ok, rc, out, err = finish(p, 4)
    data = drain(r); os.close(r)
    if not ok: return False, "did not abort (timeout)"
    if which == "stdout":
        good = rc == 1 and err == ABORTED and out == b"" and 0 < len(data) <= len(expected) and expected.startswith(data)
        return good, f"rc={rc} bytes={len(data)} err={err[:30]!r}"
    good = rc == 1 and out == b"" and data.endswith(ABORTED) and expected.startswith(data[:-len(ABORTED)])
    return good, f"rc={rc} bytes={len(data)} tail={data[-20:]!r}"

def check_abort_help(ignored):
    return blocked_output_check(ignored, ["--help"], "stdout", HELP)

def check_abort_version(ignored):
    return blocked_output_check(ignored, ["--version"], "stdout", VERSION)

def check_abort_usage(ignored):
    full = USAGE + b"\nTry 'ctrlc-probe --help' for help.\n\nError: No such command 'nope'.\n"
    return blocked_output_check(ignored, ["nope"], "stderr", full)

def check_ignored_start(ignored):
    # only meaningful for the ignoring version (the wrapper): SIGINT arrives mid-run and the program finishes.
    marker = new_path("ignored.marker"); go = new_path("ignored.go")
    p = subprocess.Popen([str(IGNORED), str(BIN), "hold"], env=env_for(CTRLC_MARKER=marker, CTRLC_GO=go), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not wait_file(marker, p):
        finish(p); return False, "never reached marker"
    send_int(p)
    pathlib.Path(go).write_text("go")
    ok, rc, out, err = finish(p, 4)
    return ok and rc == 0 and out == b"ok\n" and err == b"", f"rc={rc} out={out!r} err={err!r}"

def check_blocked_pending(ignored):
    marker = new_path("pending.marker")
    def preexec():
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
        os.kill(os.getpid(), signal.SIGINT)
    p = subprocess.Popen(argv_for(ignored, "check"), env=env_for(CTRLC_MARKER=marker, CTRLC_HIT=""), stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=preexec)
    ok, rc, out, err = finish(p, 4)
    if not ok:
        return False, "did not abort (timeout)"
    good = rc == 1 and out == b"" and err == ABORTED and not os.path.exists(marker)
    return good, f"rc={rc} out={out[:30]!r} err={err[:30]!r} marker={os.path.exists(marker)}"

def check_blocked_live(ignored):
    marker = new_path("blocked.marker"); hit = new_path("blocked.hit")
    def preexec():
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
    p = subprocess.Popen(argv_for(ignored, "check"), env=env_for(CTRLC_MARKER=marker, CTRLC_HIT=hit), stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=preexec)
    if not wait_file(marker, p):
        finish(p); return False, "never reached marker"
    send_int(p)
    ok, rc, out, err = finish(p, 4)
    if not ok:
        return False, "did not abort (timeout)"
    good = rc == 1 and out == b"" and err == ABORTED and not os.path.exists(hit)
    return good, f"rc={rc} out={out[:30]!r} err={err[:30]!r}"

CHECKS = [
    ("normal output", False, check_normal),
    ("file output exact and whole", False, check_file_output),
    ("stdout /dev/full exits 120", False, check_dev_full_stdout),
    ("stderr /dev/full on usage exits 120", False, check_dev_full_stderr_usage),
    ("stdout closed pipe exits 1", False, check_closed_stdout_pipe),
    ("stderr closed pipe on usage exits 120", False, check_closed_stderr_pipe_usage),
    ("stdin line works", False, check_stdin_line),
    ("FIFO data works", False, check_fifo_data),
    ("already ignored at start does not abort", False, check_ignored_start),
    ("ctrl-c cancels a wait and sends no next request", True, check_abort_wait),
    ("ctrl-c before a request stops it", True, check_abort_check),
    ("ctrl-c lets a save finish", True, check_abort_save),
    ("ctrl-c cuts stdin", True, check_abort_stdin),
    ("ctrl-c cuts a FIFO read", True, check_abort_fifo),
    ("ctrl-c on a full stdout pipe", True, check_abort_stdout_pipe),
    ("ctrl-c on an unread terminal", True, check_abort_unread_pty),
    ("ctrl-c with stdout and stderr on an unread pty", True, check_abort_pty_same),
    ("ctrl-c with stdout and stderr on a slow pty", True, check_abort_pty_same_slow),
    ("repeated ctrl-c prints Aborted once", True, check_aborted_once),
    ("ctrl-c while writing --help", True, check_abort_help),
    ("ctrl-c while writing --version", True, check_abort_version),
    ("ctrl-c while writing a usage error", True, check_abort_usage),
    ("blocked pending SIGINT aborts before the body", True, check_blocked_pending),
    ("blocked SIGINT is not ignored", True, check_blocked_live),
]

def main():
    failures = 0
    neg_failed = 0
    neg_passed_nonabort = 0
    for name, aborting, fn in CHECKS:
        ok, detail = fn(False)
        if not ok:
            failures += 1
            print(f"✖ normal: {name}: {detail}")
        elif VERBOSE:
            print(f"✔ normal: {name}")
        if aborting:
            nok, ndetail = fn(True)
            if nok:
                failures += 1
                print(f"✖ ignored version should fail: {name}")
            else:
                neg_failed += 1
                if VERBOSE:
                    print(f"✔ ignored version failed: {name} ({ndetail})")
        else:
            nok, ndetail = fn(True)
            if not nok:
                failures += 1
                print(f"✖ ignored version should pass: {name}: {ndetail}")
            else:
                neg_passed_nonabort += 1
                if VERBOSE:
                    print(f"✔ ignored version passed: {name}")
    if failures:
        print(f"FAILED: {failures} check(s)")
        return 1
    print(f"ok: {len(CHECKS)} Ctrl-C checks passed; the ignoring version failed {neg_failed} aborting checks and passed {neg_passed_nonabort} non-aborting checks")
    return 0

try:
    rc = main()
finally:
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
sys.exit(rc)
