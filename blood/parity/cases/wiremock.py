"""Every WireMock admin command against parity/fake_wiremock.py (the real server is tested apart)."""
import json, pathlib, re, sys, urllib.request
from _server import start
from _checks import answers_describe

PORT = start("fake_wiremock.py")
H = ["--host", "127.0.0.1", "--port", str(PORT)]
SERIAL = True
MASKS = [(r"\x1b]8;id=\d+;", "\x1b]8;id=<id>;")]

def sh(cmd): return ("sh", cmd)
def both(*a): return [H + list(a), ["--json"] + H + list(a)]
RESET = sh(f'curl -s -X POST http://127.0.0.1:{PORT}/__admin/reset > /dev/null')
def seed_stub(body_json):
    return sh(f"curl -s -X POST http://127.0.0.1:{PORT}/__admin/mappings -H 'Content-Type: application/json' -d {body_json!r} > /dev/null")
SEED = seed_stub('{"request":{"method":"GET","url":"/hola"},"response":{"status":200,"body":"hi \u00f1"},"name":"saludo","metadata":{"k":1}}')
HITS = sh(f'curl -s http://127.0.0.1:{PORT}/__hits > hits.txt')
def HIT(n): return sh(f'curl -s http://127.0.0.1:{PORT}/__hits > hits-{n}.txt')

BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-wiremock"
ADAPTER = pathlib.Path(__file__).resolve().parents[2] / "adapters" / "wiremock"
def check_link_mask():
    pat, repl = MASKS[0]
    text = "\x1b]8;id=987654;https://x.test/a\x07text id=42\x1b]8;;\x07"
    assert re.sub(pat, repl, text) == "\x1b]8;id=<id>;https://x.test/a\x07text id=42\x1b]8;;\x07"

def check_rich_license():
    lic = (ADAPTER / "LICENSE-rich").read_text(encoding="utf-8")
    assert "Copyright (c) 2020 Will McGugan" in lic and "Permission is hereby granted" in lic and "THE SOFTWARE IS PROVIDED" in lic
    for name in ("emojidata.blood", "unidata.blood", "richstyle.blood", "richtext.blood", "richtable.blood"):
        head = "\n".join((ADAPTER / name).read_text(encoding="utf-8").splitlines()[:4])
        assert "rich 15.0.0" in head and "MIT" in head and "LICENSE-rich" in head, name

CTRL = r"""import json, os, signal, subprocess, sys, time, urllib.request
mode, result, blood, port = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; from cli_anything.wiremock.wiremock_cli import cli; cli()"]
else:
    cmd = [blood]
args = ["--host", "127.0.0.1", "--port", port]
if mode == "sigint-json": args.append("--json")
args += ["stub", "list", "--limit", "999"]
def pre():
    signal.signal(signal.SIGINT, signal.SIG_IGN if mode == "ignored" else signal.SIG_DFL)
p = subprocess.Popen(cmd + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, preexec_fn=pre, env=os.environ)
deadline = time.time() + 8
while time.time() < deadline:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/__hits", timeout=1) as r:
            if json.load(r)["hits"]: break
    except Exception:
        pass
    time.sleep(0.03)
time.sleep(0.1)
os.killpg(p.pid, signal.SIGINT)
try:
    out, err = p.communicate(timeout=12)
    code = p.returncode
except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL)
    out, err = p.communicate()
    code = "timeout"
with open(result, "w", encoding="utf-8") as f:
    f.write(json.dumps({"code": code, "stdout": out.decode("utf-8", "replace"), "stderr": err.decode("utf-8", "replace")}, ensure_ascii=True, indent=2))
"""


CTRL_EXTRA = r'''import json, os, select, signal, subprocess, sys, time, urllib.request
mode, result, blood, port = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; from cli_anything.wiremock.wiremock_cli import cli; cli()"]
else:
    cmd = [blood]
base = ["--host", "127.0.0.1", "--port", port]
if mode == "status": args = base + ["status"]
elif mode == "shutdown": args = base + ["shutdown", "--yes"]
elif mode == "print-table": args = base + ["stub", "list", "--limit", "560"]
elif mode == "print-json": args = ["--json"] + base + ["stub", "list", "--limit", "560"]
else: raise SystemExit("bad mode")
def hits_count():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/__hits", timeout=1) as r:
            return len(json.load(r)["hits"])
    except Exception:
        return 0
p = subprocess.Popen(cmd + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     start_new_session=True, env=os.environ)
if mode in ("status", "shutdown"):
    deadline = time.time() + 5
    while time.time() < deadline and hits_count() == 0: time.sleep(0.02)
    time.sleep(0.1)
else:
    deadline = time.time() + 6
    while time.time() < deadline:
        r, _, _ = select.select([p.stdout], [], [], 0.05)
        if r or p.poll() is not None: break
    time.sleep(0.2)
if p.poll() is None: os.killpg(p.pid, signal.SIGINT)
try:
    out, err = p.communicate(timeout=12)
    code = p.returncode
except subprocess.TimeoutExpired:
    os.killpg(p.pid, signal.SIGKILL)
    out, err = p.communicate()
    code = "timeout"
if mode in ("print-table", "print-json"):
    text = out.decode("utf-8", "replace")
    data = {"code": code, "stdout_start": text[:200], "stdout_printed": len(out) > 0, "stderr": err.decode("utf-8", "replace")}
else:
    data = {"code": code, "stdout": out.decode("utf-8", "replace"), "stderr": err.decode("utf-8", "replace")}
with open(result, "w", encoding="utf-8") as f:
    f.write(json.dumps(data, ensure_ascii=True, indent=1))
'''
RAWARG_RUN = r'''import json, os, subprocess, sys, urllib.request
mode, result, blood, port = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; from cli_anything.wiremock.wiremock_cli import cli; cli()"]
else:
    cmd = [blood]
base = ["--host", "127.0.0.1", "--port", port]
if mode == "delete":
    tail = [b"stub", b"delete", b"a\xe9"]
elif mode == "create":
    tail = [b"stub", b"create", b'{"name": "a\xe9"}']
elif mode == "delete-json":
    tail = [b"--json"] + [os.fsencode(x) for x in base] + [b"stub", b"delete", b"a\xe9"]
    base = []
else:
    raise SystemExit("bad mode")
args = [os.fsencode(x) for x in cmd] + [os.fsencode(x) for x in base] + tail
p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=os.environ, timeout=10)
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/__hits", timeout=2) as r:
        hits = len(json.load(r)["hits"])
except Exception:
    hits = -1
res = {"code": p.returncode, "stdout": p.stdout.decode("utf-8", "replace"), "stderr": p.stderr.decode("utf-8", "replace"), "hits": hits}
with open(result, "w", encoding="utf-8") as f:
    f.write(json.dumps(res, ensure_ascii=True, indent=1))
'''
CASES = [
    ("help", [["--help"], ["stub", "--help"], ["request", "--help"], ["scenario", "--help"], ["record", "--help"], ["settings", "--help"],
        ["stub", "list", "--help"], ["stub", "quick", "--help"], ["record", "start", "--help"], ["shutdown", "--help"], ["status", "--help"]]),
    ("usage", [[], ["nope"], ["stub"], ["request"], ["scenario"], ["record"], ["settings"], ["stub", "nope"], ["stub", "list", "extra"],
        ["stub", "get"], ["stub", "quick", "GET", "/x", "bad"], ["stub", "quick", "GET", "/x"], ["scenario", "set", "a"],
        ["--port", "x", "status"], ["--port", "1.5", "status"], ["--jsn", "status"], ["-x"], ["stub", "list", "--limit", "x"],
        ["stub", "list", "--limit", "1", "--offset", "2", "--limit", "3"], ["status", "--port", "1"]]),
    ("status", [RESET, H + ["status"], ["--json"] + H + ["status"],
        ["--host", "127.0.0.1", "--port", "1", "status"], ["--json", "--host", "127.0.0.1", "--port", "1", "status"],
        ["--host", "127.0.0.1", "--port", "1", "status", "--json"]]),
    ("stub list", [RESET, H + ["stub", "list"], ["--json"] + H + ["stub", "list"], SEED,
        H + ["stub", "list"], ["--json"] + H + ["stub", "list"],
        H + ["stub", "list", "--limit", "1"], H + ["stub", "list", "--limit", "0", "--offset", "5"],
        H + ["stub", "list", "--limit", "-1"], H + ["stub", "list", "--offset", "-1"],
        ["--host", "127.0.0.1", "--port", "1", "stub", "list"], ["--json", "--host", "127.0.0.1", "--port", "1", "stub", "list"]]),
    ("stub crud", [RESET,
        *both("stub", "create", '{"request":{"method":"POST","url":"/crear"},"response":{"status":201,"body":"creado ñ"},"name":"nuevo 🗺️"}'),
        *both("stub", "quick", "get", "/rapido", "200", "--body", "hola ñ"),
        *both("stub", "quick", "POST", "/sin-cuerpo", "204"),
        *both("stub", "quick", "put", "/tipo", "202", "--body", "x", "--content-type", "text/plain"),
        *both("stub", "list"),
        *both("stub", "get", "{id 1}"),
        *both("stub", "get", "no-existe"),
        *both("stub", "delete", "{id 1}"),
        *both("stub", "delete", "{id 1}"),
        *both("stub", "save"),
        *both("stub", "reset"),
        *both("stub", "list"),
        ["--json", *H, "stub", "delete", "{id 2}"],
    ]),
    ("stub files and odd input", [RESET,
        ("write", "stub.json", '{"request":{"method":"GET","url":"/archivo"},"response":{"status":200},"name":"de archivo"}'),
        ("write", "bad.json", "{"),
        ("write", "list.json", "[1, 2]"),
        ("write", "bin.json", b'{"a": "\xff"}'),
        *both("stub", "create", "@stub.json"),
        *both("stub", "create", "@no-existe.json"),
        *both("stub", "create", "@bad.json"),
        *both("stub", "create", "@bin.json"),
        *both("stub", "create", "{bad json"),
        *both("stub", "create", ""),
        *both("stub", "create", "[1,2]"),
        *both("stub", "create", '{"id": 123}'),
        *both("stub", "list"),
        *both("stub", "get", "con espacio"),
        *both("stub", "get", "ñ🗺️"),
        *both("stub", "create", '@list.json'),
    ]),
    ("stub import", [RESET,
        ("write", "imp.json", '{"mappings":[{"request":{"method":"GET","url":"/i1"},"response":{"status":200}},{"request":{"method":"GET","url":"/i2"},"response":{"status":404}}]}'),
        ("write", "imp_bad.json", "[]"), ("write", "imp_syntax.json", "{"),
        *both("stub", "import", "imp.json"),
        *both("stub", "list"),
        *both("stub", "import", "imp_bad.json"),
        *both("stub", "import", "imp_syntax.json"),
        *both("stub", "import", "missing.json"),
    ]),
    ("requests", [RESET, SEED,
        sh(f'curl -s -o /dev/null http://127.0.0.1:{PORT}/hola'),
        sh(f'curl -s -o /dev/null http://127.0.0.1:{PORT}/hola?x=1'),
        sh(f'curl -s -o /dev/null http://127.0.0.1:{PORT}/perdido'),
        H + ["stub", "quick", "delete", "/no", "200"],
        *both("request", "list"),
        *both("request", "list", "--limit", "1"),
        *both("request", "list", "--limit", "0"),
        *both("request", "list", "--limit", "-1"),
        *both("request", "find", '{"method":"GET","url":"/hola"}'),
        *both("request", "find", '{}'),
        *both("request", "find", '{"url":"/nada"}'),
        *both("request", "find", 'bad'),
        *both("request", "find", '123'),
        *both("request", "count", '{"url":"/hola"}'),
        *both("request", "count", '{}'),
        *both("request", "unmatched"),
        *both("request", "reset"),
        *both("request", "list"),
        *both("request", "unmatched"),
    ]),
    ("scenarios", [RESET,
        *both("scenario", "list"),
        *both("scenario", "set", "Tienda", "carrito"),
        *both("scenario", "list"),
        *both("scenario", "set", "a/b ñ?&#", "Started"),
        *both("scenario", "set", "no-existe", "x"),
        *both("scenario", "reset"),
        *both("scenario", "list"),
        ["--json", *H, "scenario", "list"],
    ]),
    ("recordings", [RESET,
        *both("record", "status"),
        *both("record", "start", "http://127.0.0.1:9/backend"),
        *both("record", "status"),
        *both("record", "start", "https://ejemplo.invalid/x", "--match-header", "X-Una", "--match-header", "X-Dos"),
        *both("record", "stop"),
        *both("record", "status"),
        *both("record", "snapshot"),
        ["--json", *H, "record", "status"],
    ]),
    ("settings", [RESET,
        H + ["settings", "get"], ["--json"] + H + ["settings", "get"],
        H + ["settings", "version"], ["--json"] + H + ["settings", "version"],
    ]),
    ("reset and shutdown", [RESET, SEED, H + ["reset"], ["--json"] + H + ["reset"], H + ["stub", "list"],
        H + ["shutdown", "--yes"], ["--json"] + H + ["shutdown", "--yes"],
        ("stdin", "y\n"), H + ["shutdown"],
        ("stdin", "\n"), H + ["shutdown"],
        ("stdin", "no\n"), H + ["shutdown"],
        ("stdin", "yes\n"), H + ["shutdown"],
        ("stdin", "x\ny\n"), H + ["shutdown"],
        ("stdin", "x\n"), H + ["shutdown"],
        ("stdin", " \n"), H + ["shutdown"],
        ("stdin", None), H + ["shutdown", "--yes"],
        ["--host", "127.0.0.1", "--port", "1", "shutdown", "--yes"],
        ["--json", "--host", "127.0.0.1", "--port", "1", "shutdown", "--yes"],
    ]),
    ("environment and auth", [RESET,
        ("env", {"WIREMOCK_HOST": "127.0.0.1", "WIREMOCK_PORT": str(PORT), "WIREMOCK_SCHEME": "http", "WIREMOCK_USER": "u", "WIREMOCK_PASSWORD": "s3cr3t"}),
        ["stub", "list"], ["--json", "stub", "list"], HITS,
        H + ["stub", "list"], HITS,
        ("env", {"WIREMOCK_HOST": "", "WIREMOCK_PORT": str(PORT)}),
        ["stub", "list"], ["--json", "stub", "list"],
        H + ["--host", "127.0.0.1", "--port", str(PORT), "stub", "list"],
        ["--host", "", "--port", str(PORT), "stub", "list"],
        ["--host", "", "--port", str(PORT), "status"],
        ("env", {"WIREMOCK_HOST": "127.0.0.1", "WIREMOCK_PORT": "abc"}), ["stub", "list"],
        ("env", {"WIREMOCK_HOST": "127.0.0.1", "WIREMOCK_PORT": str(PORT), "WIREMOCK_JSON": "1"}), ["status"],
        ("env", {"WIREMOCK_HOST": "127.0.0.1", "WIREMOCK_PORT": str(PORT), "WIREMOCK_JSON": " "}), ["status"],
        ("env", {"WIREMOCK_HOST": "127.0.0.1", "WIREMOCK_PORT": str(PORT), "WIREMOCK_JSON": "maybe"}), ["status"],
    ]),
    ("nonsense and down", [RESET,
        *both("stub", "create", '{"__badjson": true}'),
        *both("stub", "create", '{"__close": true}'),
        *both("stub", "list", "--limit", "777"),
        *both("stub", "list", "--limit", "778"),
        *both("stub", "list", "--limit", "779"),
        ["--host", "127.0.0.1", "--port", "1", "stub", "get", "x"],
        ["--json", "--host", "127.0.0.1", "--port", "1", "stub", "get", "x"],
        ["--host", "127.0.0.1", "--port", "1", "request", "list"],
        ["--host", "127.0.0.1", "--port", "1", "settings", "get"],
        ["--host", "127.0.0.1", "--port", "1", "record", "stop"],
    ]),
    ("link id mask", [("call", check_link_mask)]),
    ("rich license", [("call", check_rich_license)]),
    ("--describe", [["--describe"]]),
]

def env_bytes(title, var, env):
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != 1 or len(bl) != 1 or pf != bf: return False
        if not hits_empty(bf) or not hits_empty(pf): return False
        (pa, pcode, pout, perr), (ba, bcode, bout, berr) = pl[0], bl[0]
        if pa != ba or pcode == 0 or bcode == 0 or pout != "" or bout != "": return False
        for text in (pout, perr, bout, berr, *pf.values(), *bf.values()):
            if "wms3cr3t" in text or "wmusuario" in text: return False
        return bool(perr) and berr == f"✗ Environment variable {var} is not valid UTF-8\n" and perr != berr
    return check

SHUTDOWN_RUN = r'''import fcntl, json, os, pty, select, signal, struct, subprocess, sys, termios, time
mode, outfile, blood, port = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; from cli_anything.wiremock.wiremock_cli import cli; cli()"]
else:
    cmd = [blood]
args = ["--host", "127.0.0.1", "--port", port, "shutdown"]
env = os.environ.copy()
env["COLUMNS"] = "80"
env["TERM"] = "dumb"
PROMPT = b"Shutdown the WireMock server? [y/N]: "

def pty_run(after_prompt, ctrlc=False):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    attrs = termios.tcgetattr(slave)
    attrs[3] &= ~termios.ECHO
    termios.tcsetattr(slave, termios.TCSANOW, attrs)
    def pre():
        os.setsid()
        fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    p = subprocess.Popen(cmd + args, stdin=slave, stdout=slave, stderr=slave, env=env,
                         preexec_fn=pre, close_fds=True, pass_fds=(slave,))
    os.close(slave)
    buf = b""
    def read_some(timeout):
        nonlocal buf
        r, _, _ = select.select([master], [], [], timeout)
        if not r: return b""
        try: chunk = os.read(master, 4096)
        except OSError: return b""
        buf += chunk
        return chunk
    def wait_for(needle, count=1, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            if buf.count(needle) >= count: return True
            if not read_some(0.05) and p.poll() is not None:
                read_some(0.05)
                return buf.count(needle) >= count
        return False
    prompt_seen = wait_for(PROMPT, 1, 5)
    for action, arg, count in after_prompt:
        if action == "send": os.write(master, arg)
        else: wait_for(arg, count, 5)
    if ctrlc: os.write(master, b"\x03")
    end = time.time() + 8
    while time.time() < end:
        read_some(0.05)
        if p.poll() is not None:
            while read_some(0.05): pass
            break
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        p.wait()
        code = "timeout"
    else:
        code = p.returncode
    os.close(master)
    return {"code": code, "out": buf.decode("utf-8", "replace"), "stderr": "", "prompt": prompt_seen}

if mode == "pty":
    res = pty_run([("send", b"y\n", 1)])
elif mode == "invalid":
    res = pty_run([("send", b"x\n", 1), ("wait", b"Error: invalid input", 1),
                   ("wait", PROMPT, 2), ("send", b"y\n", 1)])
elif mode == "ctrlc":
    res = pty_run([], ctrlc=True)
elif mode == "yespipe":
    yp = subprocess.Popen(["yes"], stdout=subprocess.PIPE)
    p = subprocess.Popen(cmd + args, stdin=yp.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    yp.stdout.close()
    try:
        out, err = p.communicate(timeout=8)
        code = p.returncode
    except subprocess.TimeoutExpired:
        p.kill(); out, err = p.communicate(); code = "timeout"
    try: yp.wait(timeout=2)
    except subprocess.TimeoutExpired:
        yp.kill(); yp.wait()
    res = {"code": code, "out": out.decode("utf-8", "replace"), "stderr": err.decode("utf-8", "replace")}
elif mode == "nonewline":
    p = subprocess.run(cmd + args, input=b"y", stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=8)
    res = {"code": p.returncode, "out": p.stdout.decode("utf-8", "replace"), "stderr": p.stderr.decode("utf-8", "replace")}
else:
    raise SystemExit("unknown mode " + mode)
with open(outfile, "w", encoding="utf-8") as f:
    f.write(json.dumps(res, ensure_ascii=True, indent=1))
'''

SHUTDOWN_INTERRUPT = r"""import fcntl, json, os, pty, select, signal, struct, subprocess, sys, termios, time, urllib.request
mode, outfile, blood, port = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
cmd = [sys.executable, "-c", "import sys; from cli_anything.wiremock.wiremock_cli import cli; cli()"] if os.environ.get("PYTHONPATH") else [blood]
base = ["--host", "127.0.0.1", "--port", port]; PROMPT = b"Shutdown the WireMock server? [y/N]: "; env = dict(os.environ, COLUMNS="80", TERM="dumb")
def dfl(): signal.signal(signal.SIGINT, signal.SIG_DFL)
urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/__admin/reset", data=b"{}", method="POST", headers={"Content-Type": "application/json"}), timeout=5).read()
def hits():
    try: return len(json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/__hits", timeout=2))["hits"])
    except Exception: return -1
def drained(fd, end):
    while time.time() < end:
        try: n = struct.unpack("i", fcntl.ioctl(fd, termios.FIONREAD, b"\0" * 4))[0]
        except Exception: return
        if n == 0: return
        select.select([], [], [], 0.01)
def pump(fd, buf, timeout):
    r, _, _ = select.select([fd], [], [], timeout)
    if not r: return b""
    try: c = os.read(fd, 4096)
    except OSError: return b""
    buf.append(c); return c
def prompts(p, buf, end):
    while time.time() < end and PROMPT not in b"".join(buf):
        if not pump(p.stdout.fileno(), buf, 0.05) and p.poll() is not None: break
def finish(p, before=b""):
    try: rest, err = p.communicate(timeout=8); code = p.returncode
    except subprocess.TimeoutExpired:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        rest, err = p.communicate(); code = "timeout"
    return code, (before + rest).decode("utf-8", "replace"), err.decode("utf-8", "replace")
def wait_read(pid, end):
    if not os.path.exists("/proc"): time.sleep(.2); return
    while time.time() < end:
        try:
            if open(f"/proc/{pid}/syscall").read().split(" ", 1)[0] == "0": return
        except OSError: pass
        select.select([], [], [], 0.01)
if mode in ("partial-pipe", "complete-after"):
    p = subprocess.Popen(cmd + base + ["shutdown"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, start_new_session=True, env=env, preexec_fn=dfl)
    buf = []; prompts(p, buf, time.time() + 8); before = b"".join(buf)
    p.stdin.write(b"y"); p.stdin.flush(); drained(p.stdin.fileno(), time.time() + 4); os.killpg(p.pid, signal.SIGINT)
    if mode == "complete-after":
        try: p.stdin.write(b"\n"); p.stdin.flush()
        except OSError: pass
    code, out, err = finish(p, before)
elif mode == "fifo-open":
    path = os.path.abspath("shutdown.fifo"); os.mkfifo(path)
    r = os.open(path, os.O_RDONLY | os.O_NONBLOCK); w = os.open(path, os.O_WRONLY); fcntl.fcntl(r, fcntl.F_SETFL, 0)
    p = subprocess.Popen(cmd + base + ["shutdown"], stdin=r, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, start_new_session=True, env=env, preexec_fn=dfl); os.close(r)
    buf = []; prompts(p, buf, time.time() + 8); before = b"".join(buf)
    os.write(w, b"y"); drained(w, time.time() + 4); os.killpg(p.pid, signal.SIGINT)
    code, out, err = finish(p, before); os.close(w); os.unlink(path)
else:
    master, slave = pty.openpty(); fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    attrs = termios.tcgetattr(slave); attrs[3] &= ~termios.ECHO; termios.tcsetattr(slave, termios.TCSANOW, attrs)
    def pre(): signal.signal(signal.SIGINT, signal.SIG_DFL); os.setsid(); fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    p = subprocess.Popen(cmd + base + ["shutdown"], stdin=slave, stdout=slave, stderr=slave, env=env, preexec_fn=pre, close_fds=True, pass_fds=(slave,))
    os.close(slave); buf = []
    def til(cond, end, t=0.05):
        while time.time() < end and not cond(): pump(master, buf, t)
    til(lambda: PROMPT in b"".join(buf), time.time() + 8)
    os.write(master, b"y\x04"); wait_read(p.pid, time.time() + 0.5)
    try: os.write(master, b"\x03")
    except OSError: pass
    til(lambda: p.poll() is not None, time.time() + 0.5, 0.02)
    if p.poll() is None:
        try: os.write(master, b"\x03"); pump(master, buf, 0.05); os.write(master, b"\x04")
        except OSError: pass
    til(lambda: p.poll() is not None, time.time() + 8)
    while pump(master, buf, 0.05): pass
    code = "timeout" if p.poll() is None else p.returncode
    if code == "timeout": os.killpg(p.pid, signal.SIGKILL); p.wait()
    os.close(master); out = b"".join(buf).decode("utf-8", "replace"); err = ""
with open(outfile, "w", encoding="utf-8") as f: f.write(json.dumps({"code": code, "out": out, "stderr": err, "hits": hits()}, ensure_ascii=True, indent=1))
"""
def hits_empty(files):
    for k, v in files.items():
        if k.endswith("/hits.txt"):
            try: return json.loads(v)["hits"] == []
            except Exception: return False
    return False

ENV_BYTES = [
    ("env bytes host", "WIREMOCK_HOST", {b"WIREMOCK_HOST": b"\xff", b"WIREMOCK_PORT": str(PORT).encode(), b"WIREMOCK_USER": b"wmusuario", b"WIREMOCK_PASSWORD": b"wms3cr3t"}),
    ("env bytes port", "WIREMOCK_PORT", {b"WIREMOCK_HOST": b"127.0.0.1", b"WIREMOCK_PORT": b"\xff", b"WIREMOCK_USER": b"wmusuario", b"WIREMOCK_PASSWORD": b"wms3cr3t"}),
    ("env bytes scheme", "WIREMOCK_SCHEME", {b"WIREMOCK_HOST": b"127.0.0.1", b"WIREMOCK_PORT": str(PORT).encode(), b"WIREMOCK_SCHEME": b"\xff", b"WIREMOCK_USER": b"wmusuario", b"WIREMOCK_PASSWORD": b"wms3cr3t"}),
    ("env bytes user", "WIREMOCK_USER", {b"WIREMOCK_HOST": b"127.0.0.1", b"WIREMOCK_PORT": str(PORT).encode(), b"WIREMOCK_USER": b"\xff", b"WIREMOCK_PASSWORD": b"wms3cr3t"}),
    ("env bytes password", "WIREMOCK_PASSWORD", {b"WIREMOCK_HOST": b"127.0.0.1", b"WIREMOCK_PORT": str(PORT).encode(), b"WIREMOCK_USER": b"wmusuario", b"WIREMOCK_PASSWORD": b"\xff"}),
    ("env bytes json", "WIREMOCK_JSON", {b"WIREMOCK_HOST": b"127.0.0.1", b"WIREMOCK_PORT": str(PORT).encode(), b"WIREMOCK_JSON": b"\xff", b"WIREMOCK_USER": b"wmusuario", b"WIREMOCK_PASSWORD": b"wms3cr3t"}),
]
for title, var, env in ENV_BYTES:
    CASES.append((title, [RESET, ("env", env), ["stub", "list"], HITS]))

CASES += [
    ("env bytes overridden by CLI", [RESET,
        ("env", {b"WIREMOCK_HOST": b"\xff", b"WIREMOCK_USER": b"\xff", b"WIREMOCK_PASSWORD": b"\xff", b"WIREMOCK_JSON": b"\xff"}),
        ["--host", "127.0.0.1", "--port", str(PORT), "--user", "wmusuario", "--password", "wms3cr3t", "--json", "stub", "list"],
        HITS]),
    ("ctrl-c mid request", [RESET, ("write", "ctrl.py", CTRL),
        ("call", lambda: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/__admin/reset", data=b"{}", timeout=5).read()),
        sh(f'"{sys.executable}" ctrl.py sigint out-sig.txt "{BLOOD}" {PORT}'),
        ("call", lambda: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/__admin/reset", data=b"{}", timeout=5).read()),
        sh(f'"{sys.executable}" ctrl.py sigint-json out-sig-json.txt "{BLOOD}" {PORT}'),
        ("call", lambda: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/__admin/reset", data=b"{}", timeout=5).read()),
        sh(f'"{sys.executable}" ctrl.py ignored out-ignored.txt "{BLOOD}" {PORT}')]),
]


CASES += [
    ("emoji after non-emoji code", [
        ("call", lambda: seed_rich(stubs=[
            {"id": "1", "name": "/v1/jobs:run:smile:", "request": {"method": "GET", "url": "/1"}, "response": {"status": 200}},
            {"id": "2", "name": "10:30:smile:x", "request": {"method": "GET", "url": "/2"}, "response": {"status": 200}},
            {"id": "3", "name": "::smile:", "request": {"method": "GET", "url": "/3"}, "response": {"status": 200}},
            {"id": "4", "name": ":smile: :nope: :smile:", "request": {"method": "GET", "url": "/4"}, "response": {"status": 200}},
        ])),
        ("env", {"COLUMNS": "200"}), H + ["stub", "list"],
    ]),
    ("ctrl-c status and shutdown", [
        RESET, ("write", "ctrl_extra.py", CTRL_EXTRA),
        ("call", lambda: _post("/__seed", {"slow_health": True})),
        sh(f'"{sys.executable}" ctrl_extra.py status res-status.json "{BLOOD}" {PORT}'),
        RESET,
        ("call", lambda: _post("/__seed", {"slow_shutdown": True})),
        sh(f'"{sys.executable}" ctrl_extra.py shutdown res-shutdown.json "{BLOOD}" {PORT}'),
    ]),
    ("ctrl-c while printing", [
        RESET, ("write", "ctrl_extra.py", CTRL_EXTRA),
        sh(f'"{sys.executable}" ctrl_extra.py print-table res-table.json "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" ctrl_extra.py print-json res-json.json "{BLOOD}" {PORT}'),
    ]),
]

CASES += [
    ("non-finite JSON refused", [
        RESET,
        *both("stub", "create", '{"a": NaN}'),
        *both("stub", "create", '{"a": [1, -Infinity]}'),
        *both("request", "find", '{"method": "GET", "x": Infinity}'),
        *both("request", "count", '{"x": NaN}'),
        ("write", "nan.json", '{"a": NaN}'),
        ("write", "imp_nan.json", '{"mappings": [{"x": NaN}]}'),
        *both("stub", "create", "@nan.json"),
        *both("stub", "import", "imp_nan.json"),
        HITS,
    ]),
    ("big integers", [
        RESET,
        *both("stub", "quick", "GET", "/big", "123456789012345678901234567890"),
        *both("stub", "list", "--limit", "123456789012345678901234567890"),
        *both("stub", "list", "--offset", "123456789012345678901234567890"),
        *both("request", "list", "--limit", "123456789012345678901234567890"),
        ["--host", "127.0.0.1", "--port", "123456789012345678901234567890", "status"],
        ["--json", "--host", "127.0.0.1", "--port", "123456789012345678901234567890", "status"],
        HITS,
    ]),
    ("non-UTF-8 arguments", [
        RESET, ("write", "rawarg.py", RAWARG_RUN),
        sh(f'"{sys.executable}" rawarg.py delete res-del.json "{BLOOD}" {PORT}'),
        RESET,
        sh(f'"{sys.executable}" rawarg.py create res-create.json "{BLOOD}" {PORT}'),
        RESET,
        sh(f'"{sys.executable}" rawarg.py delete-json res-json.json "{BLOOD}" {PORT}'),
    ]),
]

LATIN_CREATE = "crear-\udce9.json"; LATIN_IMPORT = "import-\udce9.json"
if sys.platform == "darwin":
    print("NOT RUN: non-UTF-8 file paths — macOS refuses to create file names that are not valid UTF-8", file=sys.stderr, flush=True)
else:
    CASES += [
        ("non-UTF-8 file paths", [RESET, ("write", LATIN_CREATE, '{"request":{"method":"GET","url":"/latin"},"response":{"status":200}}'), ("write", LATIN_IMPORT, '{"mappings":[{"request":{"method":"GET","url":"/latin2"},"response":{"status":201}}]}'),
            *both("stub", "import", LATIN_IMPORT), *both("stub", "create", "@" + LATIN_CREATE)]),
    ]

CASES += [
    ("shutdown prompt", [RESET, ("write", "shut_run.py", SHUTDOWN_RUN),
        sh(f'"{sys.executable}" shut_run.py pty res-pty.json "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" shut_run.py invalid res-invalid.json "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" shut_run.py ctrlc res-ctrlc.json "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" shut_run.py yespipe res-yespipe.json "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" shut_run.py nonewline res-nonewline.json "{BLOOD}" {PORT}'),
    ]),
]

CASES += [
    ("shutdown prompt interrupted", [("write", "shut_int.py", SHUTDOWN_INTERRUPT),
        sh(f'"{sys.executable}" shut_int.py partial-pipe res-partial.json "{BLOOD}" {PORT}'), sh(f'"{sys.executable}" shut_int.py complete-after res-after.json "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" shut_int.py fifo-open res-fifo.json "{BLOOD}" {PORT}'), sh(f'"{sys.executable}" shut_int.py pty-y-d-ctrlc res-ptyd.json "{BLOOD}" {PORT}')]),
]


CASES += [
    ("ids in paths", [
        ("call", lambda: seed_rich(stubs=[
            {"id": "a/b", "name": "slash", "request": {"method": "GET", "url": "/a"}, "response": {"status": 200}},
            {"id": "a?b=c", "name": "query", "request": {"method": "GET", "url": "/b"}, "response": {"status": 200}},
            {"id": "a#b", "name": "hash", "request": {"method": "GET", "url": "/c"}, "response": {"status": 200}},
            {"id": "a%b", "name": "percent", "request": {"method": "GET", "url": "/d"}, "response": {"status": 200}},
            {"id": "a.b", "name": "dot", "request": {"method": "GET", "url": "/e"}, "response": {"status": 200}},
            {"id": "../mappings", "name": "dotslash", "request": {"method": "GET", "url": "/f"}, "response": {"status": 200}},
            {"id": "%2e%2e/mappings", "name": "encoded", "request": {"method": "GET", "url": "/g"}, "response": {"status": 200}},
            {"id": ".", "name": "dotonly", "request": {"method": "GET", "url": "/h"}, "response": {"status": 200}},
            {"id": "..", "name": "dotdot", "request": {"method": "GET", "url": "/i"}, "response": {"status": 200}},
        ])),
        H + ["stub", "get", "a/b"], HIT(1),
        H + ["stub", "get", "a?b=c"], HIT(2),
        H + ["stub", "get", "a#b"], HIT(3),
        H + ["stub", "get", "a%b"], HIT(4),
        H + ["stub", "get", "a.b"], HIT(5),
        H + ["stub", "delete", "../mappings"], HIT(6),
        H + ["stub", "delete", "%2e%2e/mappings"], HIT(7),
        H + ["stub", "delete", "."], HIT(8),
        H + ["stub", "delete", ".."], HIT(9),
        H + ["scenario", "set", "a/b ñ?&#", "Started"], HIT(10),
        H + ["scenario", "set", "..", "Started"], HIT(11),
    ]),
]

RICH_STUBS = [
    {"id": "", "name": "", "request": {}, "response": {}},
    {"id": "22222222", "name": "[bold]negrita[/] [red]rojo[/red] [#ff8800]naranja[/] [on blue]azul[/] [bold red on blue]x[/]", "request": {"method": "GET", "url": "/m"}, "response": {"status": 200}},
    {"id": "33333333", "name": "ñandú 🗺️ 日本語 👨‍👩‍👧 🇦🇷 👍🏽 1️⃣ :smile: :red_circle: :nope:", "request": {"method": "DELETE", "url": "/ruta/" + "x" * 80}, "response": {"status": 204}},
    {"id": "44444444", "name": "linea1\nlinea2\n[b]linea3[/]", "request": {"method": "POST", "url": "/con espacio?x=1"}, "response": {"status": "201"}},
    {"id": "55555555", "name": "palabras " + "a" * 55 + " " + "b" * 55, "request": {"method": "PUT", "url": "/" + "z" * 70}, "response": {"status": 202}},
    {"id": "66666666", "name": "[bold]uno[/] dos [/] [[x]] [Bold] [notacolor]z \\[red]esc", "request": {"method": "PATCH", "url": "/odd"}, "response": {"status": 200}},
    {"id": "77777777", "name": "[link=https://example.test/a]link[/link] [bold][link=https://x.test/b]b[/][/]", "request": {"method": "GET", "url": "/link"}, "response": {"status": 200}},
]
RICH_REQUESTS = [
    {"id": "abcdef123456", "request": {"method": "GET", "url": "/hola"}, "responseDefinition": {"status": 200}, "wasMatched": True},
    {"id": "", "request": {"method": "DELETE" + "E" * 30, "url": "/ruta/" + "ñ" * 20 + "?q=" + "x" * 50}, "responseDefinition": {}, "wasMatched": False},
    {"id": "ñ🗺️", "request": {"method": "", "url": "linea1\nlinea2 [bold]m[/]"}, "responseDefinition": {"status": None}, "wasMatched": None},
]
RICH_UNMATCHED = [
    {"id": "u1", "request": {"method": "GET", "url": "/nada/" + "y" * 60}, "wasMatched": False},
    {"id": "u2", "request": {"method": "POST", "url": "[red]rojo[/] [b]negrita[/b] ñ"}, "wasMatched": False},
]
RICH_SCENARIOS = [
    {"id": "s1", "name": "Escenario con un nombre muy largo que se envuelve en varias lineas y tiene [bold]marcado[/] y ñ 🗺️ " * 2, "state": "Started", "possibleStates": ["a" * 40, "b", ""]},
    {"id": "s2", "name": "", "state": "", "possibleStates": []},
    {"id": "s3", "name": "[bold][red]nested[/][/] [x] [Bold] linea1\nlinea2 [[x]] :smile:", "state": "None-ish", "possibleStates": {"b": 1, "a": 2}},
]
def _post(path, obj):
    data = json.dumps(obj).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=data, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as f: return f.read()
def seed_rich(stubs=None, requests=None, unmatched=None, scenarios=None):
    _post("/__admin/reset", {})
    body = {}
    if stubs is not None: body["stubs"] = stubs
    if requests is not None: body["requests"] = requests
    if unmatched is not None: body["unmatched"] = unmatched
    if scenarios is not None: body["scenarios"] = scenarios
    _post("/__seed", body)

def rich_seed():
    seed_rich(RICH_STUBS, RICH_REQUESTS, RICH_UNMATCHED, RICH_SCENARIOS)

PTY_RUN = r'''import fcntl, json, os, pty, select, struct, subprocess, sys, termios
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
outfile = sys.argv[2]; blood = sys.argv[3]; port = sys.argv[4]
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; from cli_anything.wiremock.wiremock_cli import cli; cli()"]
else:
    cmd = [blood]
args = ["--host", "127.0.0.1", "--port", port] + cfg.get("args", ["stub", "list"])
env = os.environ.copy()
for k, v in cfg.get("env", {}).items():
    if v is None: env.pop(k, None)
    else: env[k] = v
mode = cfg.get("tty", "all")
cols = cfg.get("cols", 80)
master = slave = None
if mode in ("all", "stdout", "stdin"):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, cols, 0, 0))
kw = {}
if mode == "all":
    kw = {"stdin": slave, "stdout": slave, "stderr": slave}
elif mode == "stdout":
    kw = {"stdin": subprocess.DEVNULL, "stdout": slave, "stderr": subprocess.PIPE}
elif mode == "stdin":
    kw = {"stdin": slave, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
elif mode == "file":
    kw = {"stdin": subprocess.DEVNULL, "stdout": open(cfg["stdout_file"], "wb"), "stderr": subprocess.PIPE}
else:
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
p = subprocess.Popen(cmd + args, env=env, start_new_session=True, **kw)
if slave is not None: os.close(slave)
out = b""; err = b""
if master is not None:
    while True:
        r, _, _ = select.select([master], [], [], 0.2)
        if r:
            try: chunk = os.read(master, 4096)
            except OSError: break
            if not chunk: break
            out += chunk
        if p.poll() is not None:
            try:
                while True:
                    r, _, _ = select.select([master], [], [], 0.05)
                    if not r: break
                    chunk = os.read(master, 4096)
                    if not chunk: break
                    out += chunk
            except OSError: pass
            break
    p.wait(timeout=20)
    os.close(master)
    if isinstance(getattr(p, "stderr", None), object) and p.stderr is not None and mode != "all":
        err = p.stderr.read()
else:
    p.wait(timeout=20)
    if p.stdout is not None and mode != "file": out = p.stdout.read()
    if p.stderr is not None: err = p.stderr.read()
if mode == "file":
    kw["stdout"].close()
with open(outfile, "w", encoding="utf-8") as f:
    f.write(json.dumps({"code": p.returncode, "stdout": out.decode("utf-8", "replace"), "stderr": err.decode("utf-8", "replace")}, ensure_ascii=True, indent=1))
'''

PTY_CASES = [
    ("pty256", {"tty": "all", "cols": 55, "env": {"TERM": "xterm-256color", "COLUMNS": None}}, ["stub", "list"]),
    ("pty256_cols", {"tty": "all", "cols": 55, "env": {"TERM": "xterm-256color", "COLUMNS": "100"}}, ["stub", "list"]),
    ("ptydumb", {"tty": "all", "cols": 55, "env": {"TERM": "dumb", "COLUMNS": "40"}}, ["stub", "list"]),
    ("ptynocolor", {"tty": "all", "cols": 60, "env": {"TERM": "xterm-256color", "NO_COLOR": "1", "COLUMNS": None}}, ["stub", "list"]),
    ("ptytc", {"tty": "all", "cols": 120, "env": {"TERM": "xterm-256color", "COLORTERM": "truecolor", "COLUMNS": None}}, ["stub", "list"]),
    ("ptystd", {"tty": "all", "cols": 90, "env": {"TERM": "", "COLUMNS": None}}, ["stub", "list"]),
    ("ptystdout", {"tty": "stdout", "cols": 70, "env": {"TERM": "xterm-256color", "COLUMNS": None}}, ["stub", "list"]),
    ("ptystdin", {"tty": "stdin", "cols": 66, "env": {"TERM": "xterm-256color", "COLUMNS": None}}, ["stub", "list"]),
    ("ptycompat", {"tty": "all", "cols": 66, "env": {"TERM": "xterm-256color", "TTY_COMPATIBLE": "0", "COLUMNS": None}}, ["stub", "list"]),
    ("ptyempty", {"tty": "all", "cols": 60, "env": {"TERM": "xterm-256color", "COLORTERM": "24bit", "NO_COLOR": "", "COLUMNS": None}}, ["stub", "list"]),
    ("ptytitle", {"tty": "all", "cols": 60, "env": {"TERM": "xterm-256color", "COLUMNS": None}}, ["stub", "list", "--limit", "556"]),
    ("file40", {"tty": "file", "stdout_file": "out-file40.txt", "env": {"TERM": "xterm-256color", "COLUMNS": "40"}}, ["stub", "list"]),
    ("file80", {"tty": "file", "stdout_file": "out-file80.txt", "env": {"TERM": "xterm-256color", "COLUMNS": None}}, ["stub", "list"]),
]
for w in (40, 80, 200):
    CASES.append((f"rich tables at {w}", [
        ("call", rich_seed), ("env", {"COLUMNS": str(w)}),
        H + ["stub", "list"], H + ["request", "list"], H + ["request", "unmatched"],
        H + ["request", "find", '{"url":"/hola"}'], H + ["scenario", "list"],
        H + ["stub", "list", "--limit", "556"],
    ]))
CASES += [
    ("markup errors", [
        ("call", lambda: seed_rich(stubs=[{"id": "x", "name": "[/]", "request": {}, "response": {}}])), H + ["stub", "list"],
        ("call", lambda: seed_rich(stubs=[{"id": "x", "name": "[bold]x[/italic]", "request": {}, "response": {}}])), H + ["stub", "list"],
        ("call", lambda: seed_rich(stubs=[{"id": "x", "name": "[bold]a[red]b[/red]c[/]", "request": {}, "response": {}}])), H + ["stub", "list"],
        ("call", lambda: seed_rich()), H + ["stub", "list", "--limit", "557"],
    ]),
    ("column env odd", [
        ("call", rich_seed), ("env", {"COLUMNS": "040"}), H + ["stub", "list"],
        ("env", {"COLUMNS": ""}), H + ["stub", "list"],
        ("env", {"COLUMNS": "abc"}), H + ["stub", "list"],
        ("env", {"COLUMNS": "40", "FORCE_COLOR": "1", "TERM": "xterm-256color"}), H + ["stub", "list"],
    ]),
    ("rich tables through pty", [
        ("call", rich_seed), ("write", "pty_run.py", PTY_RUN),
        *[step for name, cfg, cmdargs in PTY_CASES for step in (
            ("write", f"cfg-{name}.json", json.dumps({**cfg, "args": cmdargs})),
            ("sh", f'"{sys.executable}" pty_run.py cfg-{name}.json res-{name}.json "{BLOOD}" {PORT}'),
        )],
    ]),
]

def ids_in_paths(python, blood):
    (pl, pf), (bl, bf) = python, blood
    expected = [
        "/__admin/mappings/a%2Fb", "/__admin/mappings/a%3Fb%3Dc", "/__admin/mappings/a%23b",
        "/__admin/mappings/a%25b", "/__admin/mappings/a.b", "/__admin/mappings/..%2Fmappings",
        "/__admin/mappings/%252e%252e%2Fmappings", "/__admin/mappings/%252E",
        "/__admin/mappings/%252E%252E", "/__admin/scenarios/a%2Fb%20%C3%B1%3F%26%23/state",
        "/__admin/scenarios/%252E%252E/state",
    ]
    if len(pl) != len(bl) or [e[1] for e in bl] != [0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 1]: return False
    def raw_paths(files, name):
        for k, v in files.items():
            if k.endswith("/" + name):
                return [h["raw_path"] for h in json.loads(v)["hits"]]
        return None
    if raw_paths(bf, "hits-11.txt") != expected: return False
    if raw_paths(pf, "hits-11.txt") == expected: return False
    return len(pf) == len(bf)

def non_utf8_arguments(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl != bl or len(pf) != len(bf): return False
    def load(files, name):
        for k, v in files.items():
            if k.endswith("/" + name): return json.loads(v)
        return None
    plain = {"code": 1, "stdout": "", "stderr": "✗ Argument is not valid UTF-8\n", "hits": 0}
    if load(bf, "res-del.json") != plain: return False
    if load(bf, "res-create.json") != plain: return False
    js = load(bf, "res-json.json")
    if js is None or js.get("code") != 1 or js.get("stderr") != "" or js.get("hits") != 0: return False
    try: envelope = json.loads(js.get("stdout", ""))
    except ValueError: return False
    if envelope != {"status": "error", "message": "Argument is not valid UTF-8"}: return False
    return load(pf, "res-del.json") is not None

ACCEPTED = {
    "ids in paths": ("ids are escaped as one path segment", ids_in_paths),
    "non-UTF-8 arguments": ("non-UTF-8 argument bytes are refused before any request", non_utf8_arguments),
    "--describe": ("Blood answers its own description; Python has no such option", answers_describe("cli-anything-wiremock", [
        "record snapshot", "record start", "record status", "record stop", "request count", "request find",
        "request list", "request reset", "request unmatched", "reset", "scenario list", "scenario reset",
        "scenario set", "settings get", "settings version", "shutdown", "status", "stub create", "stub delete",
        "stub get", "stub import", "stub list", "stub quick", "stub reset", "stub save"])),
    **{title: ("non-UTF-8 environment bytes are refused before any request; neither side sends a request or prints credentials", env_bytes(title, var, env)) for title, var, env in ENV_BYTES},
}

IO = {
    "plain": ["--host", "127.0.0.1", "--port", str(PORT), "stub", "list"],
    "json": ["--json", "--host", "127.0.0.1", "--port", str(PORT), "stub", "list"],
    "bad": ["nope"],
    "own": [
        {"name": "json error stdout /dev/full", "args": ["--json", "--host", "127.0.0.1", "--port", "1", "stub", "list"], "out": "full", "exit": 120},
        {"name": "json error stdout closed pipe", "args": ["--json", "--host", "127.0.0.1", "--port", "1", "stub", "list"], "out": "closed", "exit": 1},
        {"name": "plain error stderr /dev/full", "args": ["--host", "127.0.0.1", "--port", "1", "stub", "list"], "err": "full", "exit": 120},
        {"name": "plain error stderr closed pipe", "args": ["--host", "127.0.0.1", "--port", "1", "stub", "list"], "err": "closed", "exit": 120},
    ],
}
