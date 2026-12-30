"""Every command against parity/fake_adguardhome.py. Control calls reset/mode the shared server, and the `sh`
steps copy its hit log into the work folder (hits*.txt) so parity compares what each version sent."""
import atexit, base64, json, os, pathlib, shlex, shutil, sys, urllib.parse, urllib.request
from _server import start
from _checks import interactive_not_ported, answers_describe
from tmpdir import mkdtemp

PORT = start("fake_adguardhome.py")
U = f"http://127.0.0.1:{PORT}"
SERIAL = True
H = ["--host", "127.0.0.1", "--port", str(PORT)]
A = H + ["--username", "admin", "--password", "s3cr3t"]
both = lambda *a: [list(a), ["--json", *a]]
aboth = lambda *a: [A + list(a), ["--json", *A + list(a)]]

def ctl(path, **q):
    url = U + path + ("?" + urllib.parse.urlencode(q) if q else "")
    return ("call", lambda: urllib.request.urlopen(url).read())

RESET = ctl("/_reset")
def mode(**q): return ctl("/_mode", **q)
ECHO = mode(respond="echo")
ECHO_POST = mode(respond="echo_post")
PLAIN = mode(respond="")
def fetch(name):
    code = "import urllib.request;open(" + repr(name) + ",'wb').write(urllib.request.urlopen(" + repr(U + "/_hits") + ").read())"
    return ("sh", shlex.quote(sys.executable) + " -c " + shlex.quote(code))

GROUPS = ["config", "server", "filter", "blocking", "blocking parental", "blocking safebrowsing", "blocking safesearch",
          "blocked-services", "clients", "stats", "log", "rewrite", "dhcp", "tls"]

def command_paths():
    text = (pathlib.Path(__file__).resolve().parents[2] / "adapters/adguardhome/spec.blood").read_text()
    raw = text.split('r####"')[1].split('"####')[0]
    return [n["path"] for n in json.loads(raw)["nodes"] if n["path"] and not n["group"]]

CMDS = command_paths()

ALL_COMMANDS = [
    ["config", "show"], ["config", "test"], ["config", "save", "--host", "127.0.0.1", "--port", str(PORT)],
    ["server", "status"], ["server", "version"], ["server", "restart"],
    ["filter", "list"], ["filter", "status"], ["filter", "toggle", "on"], ["filter", "toggle", "off"],
    ["filter", "add", "--url", "http://x/l.txt", "--name", "ñandú 🗺"], ["filter", "add", "--url", "u", "--name", "n", "--whitelist"],
    ["filter", "remove", "--url", "u"], ["filter", "remove", "--url", "u", "--whitelist"],
    ["filter", "enable", "--url", "u", "--name", "n"], ["filter", "disable", "--url", "u", "--name", "n", "--whitelist"],
    ["filter", "refresh"], ["filter", "refresh", "--whitelist"],
    ["blocking", "parental", "status"], ["blocking", "parental", "enable"], ["blocking", "parental", "disable"],
    ["blocking", "safebrowsing", "status"], ["blocking", "safebrowsing", "enable"], ["blocking", "safebrowsing", "disable"],
    ["blocking", "safesearch", "status"], ["blocking", "safesearch", "enable"], ["blocking", "safesearch", "disable"],
    ["blocked-services", "list"], ["blocked-services", "set", "youtube", "tiktok"], ["blocked-services", "set", "ñ 🗺", "x"],
    ["clients", "list"], ["clients", "add", "--name", "pc", "--ip", "192.168.1.5"], ["clients", "remove", "--name", "pc"],
    ["clients", "show", "--name", "pc"], ["clients", "show", "--name", "nadie"],
    ["stats", "show"], ["stats", "reset"], ["stats", "config"], ["stats", "config", "--interval", "7"],
    ["stats", "config", "--interval", "0"], ["stats", "config", "--interval", "-1"],
    ["log", "show"], ["log", "show", "--limit", "5", "--offset", "2"], ["log", "show", "--limit", "-1", "--offset", "-2"],
    ["log", "config"], ["log", "config", "--enabled"], ["log", "config", "--disabled"],
    ["log", "config", "--interval", "9"], ["log", "config", "--disabled", "--interval", "0"], ["log", "config", "--enabled", "--interval", "30"],
    ["log", "clear"],
    ["rewrite", "list"], ["rewrite", "add", "--domain", "x.local", "--answer", "1.2.3.4"], ["rewrite", "add", "--domain", "ñ.local", "--answer", "::1"],
    ["rewrite", "remove", "--domain", "x.local", "--answer", "1.2.3.4"],
    ["dhcp", "status"], ["dhcp", "leases"],
    ["dhcp", "add-static", "--mac", "aa:bb", "--ip", "192.168.1.9"], ["dhcp", "add-static", "--mac", "aa:bb", "--ip", "192.168.1.9", "--hostname", "pc ñ"],
    ["dhcp", "remove-static", "--mac", "aa:bb", "--ip", "192.168.1.9"], ["dhcp", "remove-static", "--mac", "aa:bb", "--ip", "1.2.3.4", "--hostname", "h"],
    ["tls", "status"],
]
NOT_SAVE = [a for a in ALL_COMMANDS if a[:2] != ["config", "save"]]

def key_flags(h=None, **kw):
    return kw

CONFIG_VALUES = {
    "int": {"host": "127.0.0.1", "port": PORT, "username": "u", "password": "p", "https": False},
    "strport": {"host": "127.0.0.1", "port": str(PORT), "username": "u", "password": "p", "https": True},
    "boolport": {"host": 5, "port": True, "username": 0, "password": "", "https": "yes"},
    "nulls": {"host": "h", "port": None, "username": None, "password": None, "https": None},
    "floatport": {"host": "h", "port": 3000.0, "username": "u", "password": "p", "https": 1},
    "p443": {"host": "127.0.0.1", "port": 443, "username": "u", "password": "p", "https": False},
    "s443": {"host": "127.0.0.1", "port": "443", "username": "u", "password": "p", "https": False},
    "p80": {"host": "127.0.0.1", "port": 80, "username": "u", "password": "p", "https": False},
}

def config_steps():
    st = []
    for name, obj in CONFIG_VALUES.items():
        st.append(("write", f"in-{name}.json", json.dumps(obj)))
        st += both("--config", f"in-{name}.json", "config", "show")
        st += both("--config", f"in-{name}.json", "config", "save")
        st += both("--config", f"out-{name}.json", "--host", "h2", "config", "save")
    return st

def mode_sh(modefile, path):
    code = ("import os;open(" + repr(modefile) + ",'a').write(" + repr(path) + " + ' ' + format(os.stat(" + repr(path) + ").st_mode & 0o777, 'o') + '\\n')")
    return ("sh", shlex.quote(sys.executable) + " -c " + shlex.quote(code))

CASES = [
    ("help everywhere", [["--help"]] + [g.split() + ["--help"] for g in GROUPS] + [c.split() + ["--help"] for c in CMDS]
        + [["--help", "server", "status"], ["-h"], ["server", "status", "-h"], ["blocking", "parental", "-h"]]),
    ("usage errors", [["nope"], ["config", "nope"], ["config"], ["server"], ["filter", "toggle"], ["filter", "toggle", "maybe"],
        ["filter", "add"], ["filter", "add", "--url", "u"], ["clients", "add", "--name", "n"], ["blocked-services", "set"],
        ["--port", "abc", "server", "status"], ["--port"], ["--host"], ["--jsn", "config", "show"], ["-x"],
        ["--config"], ["server", "status", "extra"], ["log", "show", "--limit", "x"], ["stats", "config", "--interval", "1.5"],
        ["--port", "1.5", "config", "show"], ["--port", "-1", "config", "show"], ["--port", "0", "config", "show"],
        ["--host", "", "config", "show"], ["--username", "", "config", "show"], ["filter", "toggle", "ON"],
        ["rewrite", "add", "--domain"], ["dhcp", "add-static", "--mac", "a"],
        ["--host", "--json", "config", "show"], ["--json", "--port", "x", "config", "show"],
        RESET, PLAIN,
        ("write", "u.json", "{}"), ("sh", "chmod 000 u.json"),
        ["--config", "u.json"] + H + ["server", "status"],
        ["--json", "--config", "u.json"] + H + ["server", "status"],
        ["--config", "u.json", "config", "show"],
        fetch("hits-unreadable.txt"),
        ("sh", "chmod 644 u.json")]),
    ("every command echoes the request", [RESET, ECHO] + [s for a in NOT_SAVE for s in both(*(H + a))]),
    ("fallbacks and realistic answers", [RESET, PLAIN] + [s for a in NOT_SAVE for s in both(*(H + a))]),
    ("sent bodies with realistic answers", [RESET, ECHO_POST] + [s for a in NOT_SAVE for s in both(*(H + a))]),
    ("config files and values", [RESET, PLAIN] + config_steps() + [
        ("write", "cfg.json", json.dumps({"host": "127.0.0.1", "port": PORT, "username": "u", "password": "p", "https": False})),
        *both("--config", "cfg.json", "config", "test"),
        # default path, overwrite, --config "" falls back to default
        *both("config", "save"),
        *both("config", "show"),
        *both("--host", "127.0.0.1", "--port", str(PORT), "--username", "u", "--password", "p", "--https", "config", "save"),
        *both("config", "show"),
        *both("--config", "", "config", "show"),
        # path spellings and nested folders
        *both("--config", "a//b/./c.json", "config", "save"),
        *both("--config", "d/", "config", "save"),
        *both("--config", "./e.json", "config", "save"),
        *both("--config", "..", "config", "save"),
        *both("--config", "deep/x/y/z.json", "config", "save"),
        # existing file with an extra key is replaced
        ("write", "old.json", '{"host": "old", "extra": 1}'),
        *both("--config", "old.json", "config", "save"),
        *both("--config", "old.json", "config", "show"),
        # errors: read-only, directory, parent is a file
        ("write", "ro.json", "{}"),
        ("sh", "chmod 444 ro.json"),
        *both("--config", "ro.json", "config", "save"),
        ("sh", "chmod 644 ro.json"),
        ("sh", "mkdir sub"),
        *both("--config", "sub", "config", "save"),
        ("write", "pf", "x"),
        *both("--config", "pf/x.json", "config", "save"),
        *both("--config", "pf/sub/x.json", "config", "save"),
        ("write", "f", "x"),
        *both("--config", "f/../c.json", "config", "save"),
        ("sh", "ln -s missing a"),
        *both("--config", "a/../c.json", "config", "save"),
        # link to a file, and permissions kept
        ("write", "real.json", '{"old": 1}'),
        ("sh", "ln -s real.json link.json"),
        *both("--config", "link.json", "config", "save"),
        *both("--config", "link.json", "config", "show"),
        ("write", "perm.json", "{}"),
        ("sh", "chmod 600 perm.json"),
        *both("--config", "perm.json", "config", "save"),
        mode_sh("modes.txt", "perm.json"),
        mode_sh("modes.txt", "link.json"),
        # an unreadable default config is ignored, like Python
        ('sh', 'chmod 000 "$HOME/.config/cli-anything-adguardhome.json"'),
        *both("config", "show"),
        ('sh', 'chmod 644 "$HOME/.config/cli-anything-adguardhome.json"'),
    ]),
    ("environment overrides", [RESET, PLAIN,
        ("write", "cfg.json", json.dumps({"host": "filehost", "port": 1, "username": "fu", "password": "fp", "https": True})),
        ("env", {"AGH_HOST": "127.0.0.1", "AGH_PORT": str(PORT), "AGH_USERNAME": "eu", "AGH_PASSWORD": "ep"}),
        *both("config", "show"),
        *both("config", "test"),
        *both("--host", "filehost", "--username", "cli", "--password", "", "config", "show"),
        ("env", {"AGH_HOST": "", "AGH_PORT": "", "AGH_USERNAME": "", "AGH_PASSWORD": ""}),
        *both("--config", "cfg.json", "config", "show"),
        *both("config", "show"),
        ("env", {"AGH_PORT": " 3000 "}),
        *both("config", "show"),
        ("env", {"AGH_PORT": "+3000"}),
        *both("config", "show"),
        ("env", {"AGH_PORT": "abc"}),
        *both("config", "show"),
        ("env", {"AGH_PORT": ""}),
        # config file broken typed values in load_config
        ("write", "badjson.json", "{"),
        ("write", "list.json", "[]"),
        ("write", "listhost.json", '["host"]'),
        ("write", "int.json", "5"),
        ("write", "str.json", '"host"'),
        ("write", "null.json", "null"),
        ("write", "badutf8.json", b"\xff\xfe"),
        *both("--config", "badjson.json", "config", "show"),
        *both("--config", "list.json", "config", "show"),
        *both("--config", "listhost.json", "config", "show"),
        *both("--config", "int.json", "config", "show"),
        *both("--config", "str.json", "config", "show"),
        *both("--config", "null.json", "config", "show"),
        *both("--config", "badutf8.json", "config", "show"),
        # https flag on a non-443 port sends https; connection fails (detail differs, see server down)
    ]),
    ("response shapes", [RESET] + [
        s for resp in ["text", "badjson", "empty", "null", "list", "num", "status204", "status401", "status500",
                       "unicode_escaped", "unicode_raw", "clients_bad", "clients_str"]
        for s in [mode(respond=resp),
                  *both(*(H + ["server", "status"])),
                  *both(*(H + ["--json", "config", "test"])),
                  *both(*(H + ["filter", "status"])),
                  *both(*(H + ["filter", "toggle", "on"])),
                  *both(*(H + ["log", "config", "--enabled"])),
                  *both(*(H + ["clients", "show", "--name", "pc"])),
                  *both(*(H + ["rewrite", "list"])),
                  *both(*(H + ["server", "restart"])),
                  *both(*(H + ["log", "show", "--limit", "5", "--offset", "2"]))]]),
    ("auth, hits, redirect and cookies", [RESET, PLAIN,
        mode(auth="u:p"),
        *both(*H, "--username", "u", "--password", "p", "config", "test"),
        fetch("hits-ok.txt"),
        *both(*H, "--username", "u", "--password", "wrong", "config", "test"),
        fetch("hits-wrong.txt"),
        *both(*(H + ["config", "test"])),
        fetch("hits-none.txt"),
        RESET, mode(respond="redirect"),
        *aboth("server", "status"),
        fetch("hits-redirect.txt"),
        RESET, mode(respond="cookie"),
        *aboth("filter", "toggle", "on"),
        fetch("hits-cookie.txt"),
        RESET, PLAIN,
        *both(*H, "--username", "u", "server", "status"),
        *both(*H, "--password", "p", "server", "status"),
        *both(*H, "--username", "u", "--password", "ÿ", "server", "status"),
        ("env", {"AGH_HOST": "127.0.0.1", "AGH_PORT": str(PORT), "AGH_USERNAME": "eu", "AGH_PASSWORD": "ep"}),
        *both(*(H + ["server", "status"])),
        fetch("hits-auth.txt"),
    ]),
    ("interactive", [[], ["repl"], ["--json"], ["--json", "repl"]]),
    ("--describe", [["--describe"]]),
]

# Ctrl-C while a request is in flight: the shared server delays its answer, the wrapper gets SIGINT like a terminal.
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-adguardhome"
BIN = pathlib.Path(mkdtemp("agh-ctrl-"))
atexit.register(shutil.rmtree, BIN, True)
RUN = BIN / "run-agh"
RUN.write_text("#!/bin/sh\nif [ -n \"$PYTHONPATH\" ]; then\n  exec " + shlex.quote(sys.executable) + " -c \"import sys; sys.argv[0]='cli-anything-adguardhome'; from cli_anything.adguardhome.adguardhome_cli import main; main()\" \"$@\"\nelse\n  exec " + shlex.quote(str(BLOOD)) + " \"$@\"\nfi\n")
RUN.chmod(0o755)
CTRL_SRC = r"""import json, os, signal, subprocess, sys, time, urllib.request
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_IGN if __MODE__ == "ignored" else signal.SIG_DFL)
def hits():
    return len(json.loads(urllib.request.urlopen(U + "/_hits", timeout=1).read()))
mode = sys.argv[2]
outname = sys.argv[1]
args = __ARGS__
U = __U__
try: base = hits()
except Exception: base = 0
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 10
seen = False
while time.time() < deadline:
    try:
        if hits() > base:
            seen = True; break
    except Exception: pass
    time.sleep(0.02)
time.sleep(0.2)
alive = proc.poll() is None
sent = False
t0 = time.time()
if seen and alive:
    try:
        os.killpg(proc.pid, signal.SIGINT)
        sent = True
    except ProcessLookupError:
        pass
try:
    out, err = proc.communicate(timeout=5)
    dt = time.time() - t0
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
    out += b"<TIMEOUT>"
    dt = None
bad = []
if not seen: bad.append("no hit")
if not alive: bad.append("exited before signal")
if not sent: bad.append("no signal")
if mode == "ignored":
    if proc.returncode != 0: bad.append("rc")
    if b"Aborted!" in err: bad.append("aborted")
    if dt is None: bad.append("timed out")
    fast = dt is not None
else:
    if proc.returncode != 1: bad.append("rc")
    if b"Aborted!" not in err: bad.append("no Aborted!")
    fast = dt is not None and dt < 2
    if not fast: bad.append("slow")
Path(outname).write_text(f"seen={seen}\nalive={alive}\nsent={sent}\nrc={proc.returncode}\nout={out!r}\nerr={err!r}\nfast_ok={fast}\nbad={','.join(bad)}\n")
"""
FULLPIPE_SRC = r"""import json, os, select, signal, subprocess, sys, time, urllib.request
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
def hits():
    return len(json.loads(urllib.request.urlopen(U + "/_hits", timeout=1).read()))
U = __U__
args = __ARGS__
try: base = hits()
except Exception: base = 0
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 10
seen = False
while time.time() < deadline:
    try:
        if hits() > base:
            seen = True; break
    except Exception: pass
    time.sleep(0.02)
first = b""
if seen:
    r, _, _ = select.select([proc.stdout], [], [], 5)
    if r: first = os.read(proc.stdout.fileno(), 1)
started = bool(first)
time.sleep(0.2)
alive = proc.poll() is None
sent = False
t0 = time.time()
if seen and started and alive:
    try:
        os.killpg(proc.pid, signal.SIGINT)
        sent = True
    except ProcessLookupError:
        pass
try:
    rest, err = proc.communicate(timeout=5)
    out = first + rest
    dt = time.time() - t0
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    rest, err = proc.communicate()
    out = first + rest
    err += b"<TIMEOUT>"
    dt = None
bad = []
if not seen: bad.append("no hit")
if not started: bad.append("no output")
if not alive: bad.append("exited before signal")
if not sent: bad.append("no signal")
if proc.returncode != 1: bad.append("rc")
if b"Aborted!" not in err: bad.append("no Aborted!")
fast = dt is not None and dt < 2
if not fast: bad.append("slow")
Path("fullpipe.txt").write_text(f"seen={seen}\nstarted={started}\nalive={alive}\nsent={sent}\nrc={proc.returncode}\nerr={err!r}\nfast_ok={fast}\nnonempty={bool(out)}\nbad={','.join(bad)}\n")
"""
args_main = repr(H + ["server", "status"])
ctrl_plain = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", args_main).replace("__U__", repr(U)).replace("__MODE__", '"plain"')
ctrl_json = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", repr(["--json", *H, "server", "status"])).replace("__U__", repr(U)).replace("__MODE__", '"json"')
ctrl_body = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", args_main).replace("__U__", repr(U)).replace("__MODE__", '"body"')
ctrl_ignored = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", args_main).replace("__U__", repr(U)).replace("__MODE__", '"ignored"')
fullpipe = FULLPIPE_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", repr(["--json", *H, "server", "status"])).replace("__U__", repr(U))
CASES.append(("ctrl-c aborts slow responses at once", [RESET, mode(respond="delay", seconds="4"),
    ("write", "ctrl-plain.py", ctrl_plain),
    ("write", "ctrl-json.py", ctrl_json),
    ("write", "ctrl-body.py", ctrl_body),
    ("sh", shlex.quote(sys.executable) + " ctrl-plain.py out-plain.txt plain"),
    ("sh", shlex.quote(sys.executable) + " ctrl-json.py out-json.txt json"),
    mode(respond="delay_body", seconds="4"),
    ("sh", shlex.quote(sys.executable) + " ctrl-body.py out-body.txt body")]))
CASES.append(("ctrl-c already ignored at start does not abort", [RESET, mode(respond="delay", seconds="1"),
    ("write", "ctrl-ignored.py", ctrl_ignored),
    ("sh", shlex.quote(sys.executable) + " ctrl-ignored.py out-ignored.txt ignored")]))
CASES.append(("ctrl-c with stdout blocked on a full pipe", [RESET, mode(respond="big"),
    ("write", "fullpipe.py", fullpipe),
    ("sh", shlex.quote(sys.executable) + " fullpipe.py")]))

FIFO_CTRL_SRC = r"""import json, os, signal, subprocess, sys, time
from pathlib import Path
RUN = __RUN__
mode = sys.argv[1]
work = Path.cwd()
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
def wait_blocked(p, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if p.poll() is not None: return False
        try:
            state = None
            for line in open(f"/proc/{p.pid}/status"):
                if line.startswith("State:"): state = line.split()[1]
            wchan = open(f"/proc/{p.pid}/wchan").read().strip()
            if state in ("S", "D") and wchan not in ("", "0"):
                return True
        except OSError:
            time.sleep(0.2)
            return p.poll() is None
        time.sleep(0.005)
    return False
def finish(p, ready, fd=None, name=None):
    alive = p.poll() is None
    sent = False
    if ready and alive:
        try:
            os.killpg(p.pid, signal.SIGINT)
            sent = True
        except ProcessLookupError:
            pass
    timed = False
    try:
        out, err = p.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
        timed = True
    if fd is not None:
        os.close(fd)
    bad = []
    if not ready: bad.append("not blocked")
    if not alive: bad.append("exited before signal")
    if not sent: bad.append("no signal")
    if timed: bad.append("timed out")
    if p.returncode != 1: bad.append("rc")
    if b"Aborted!" not in err: bad.append("no Aborted!")
    res = {"rc": p.returncode, "out": out.decode("utf8", "replace"), "err": err.decode("utf8", "replace"), "timed": timed, "synced": ready, "alive": alive, "sent": sent, "bad": ",".join(bad)}
    Path(name).write_text(json.dumps(res, indent=2, sort_keys=True))
if mode == "read":
    fifo = work / "cfg.fifo"
    os.mkfifo(fifo)
    p = subprocess.Popen([RUN, "--config", str(fifo), "config", "show"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
    fd = None
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
            break
        except OSError:
            if p.poll() is not None:
                break
            time.sleep(0.01)
    ready = fd is not None and wait_blocked(p)
    finish(p, ready, fd, "fifo-read.json")
else:
    fifo = work / "f.fifo"
    os.mkfifo(fifo)
    p = subprocess.Popen([RUN, "--config", "newdir/../f.fifo", "--host", "h", "config", "save"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
    newdir = work / "newdir"
    deadline = time.time() + 10
    while time.time() < deadline and not newdir.exists():
        if p.poll() is not None:
            break
        time.sleep(0.01)
    ready = newdir.exists() and wait_blocked(p)
    finish(p, ready, None, "fifo-write.json")
"""
CASES.append(("ctrl-c aborts while config waits on a FIFO", [
    ("write", "fifo_ctrl.py", FIFO_CTRL_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " fifo_ctrl.py read"),
    ("sh", shlex.quote(sys.executable) + " fifo_ctrl.py write"),
]))

BIG_CTRL_SRC = r"""import json, os, signal, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path
RUN = __RUN__
U = __U__
SIZE = __SIZE__
def ctl(path, **q):
    url = U + path + ("?" + urllib.parse.urlencode(q) if q else "")
    return urllib.request.urlopen(url, timeout=2).read()
def hits():
    return json.loads(ctl("/_hits"))
def reset():
    ctl("/_reset"); ctl("/_mode", respond="big_two_step", size=str(SIZE), hold="1")
def held():
    return json.loads(ctl("/_held"))["held"]
def release():
    try: ctl("/_release")
    except Exception: pass
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
def run_once(args, two):
    reset()
    p = subprocess.Popen([RUN, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
    deadline = time.time() + 10
    waiting = False
    while time.time() < deadline:
        if p.poll() is not None:
            break
        try:
            if held():
                waiting = True; break
        except Exception:
            pass
        time.sleep(0.002)
    if not waiting:
        release()
        try: p.kill()
        except OSError: pass
        out, err = p.communicate()
        return {"error": "no held GET", "rc": p.returncode, "out_empty": len(out) == 0, "aborted": b"Aborted!" in err, "posts": []}
    alive = p.poll() is None
    os.killpg(p.pid, signal.SIGINT)
    release()
    timed = False
    try:
        out, err = p.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
        timed = True
    hs = hits()
    return {"rc": p.returncode, "alive_at_signal": alive, "timed": timed, "out_empty": len(out) == 0,
            "aborted": b"Aborted!" in err, "posts": [h["method"] for h in hs if h["method"] == "POST"]}
name = sys.argv[1]
args = json.loads(sys.argv[2])
two = sys.argv[3] == "two"
r = run_once(args, two)
bad = []
if r.get("error"): bad.append("error=" + r["error"])
else:
    if not r.get("alive_at_signal"): bad.append("not alive at signal")
    if r.get("timed"): bad.append("timed out")
    if r.get("rc") != 1: bad.append(f"rc={r.get('rc')}")
    if not r.get("aborted"): bad.append("no Aborted!")
    if two and r.get("posts"): bad.append("POST after abort")
    if two and not r.get("out_empty"): bad.append("printed output after abort")
Path(sys.argv[4]).write_text(("\n".join([f"{name}: " + ", ".join(bad)]) if bad else "ok") + "\n")
"""
big_ctrl = BIG_CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__U__", repr(U)).replace("__SIZE__", "60000000")
CASES.append(("ctrl-c during large two-step aborts before the POST", [RESET,
    ("write", "big-ctrl.py", big_ctrl),
    ("sh", shlex.quote(sys.executable) + " big-ctrl.py 'filter toggle off' " + shlex.quote(json.dumps(H + ["filter", "toggle", "off"])) + " two big-toggle.txt"),
    ("sh", shlex.quote(sys.executable) + " big-ctrl.py 'log config --disabled' " + shlex.quote(json.dumps(H + ["log", "config", "--disabled"])) + " two big-log.txt"),
    ("sh", shlex.quote(sys.executable) + " big-ctrl.py 'filter list' " + shlex.quote(json.dumps(H + ["filter", "list"])) + " one big-list.txt")]))

RAW = chr(0xdcff)
raw_cfg = "c" + RAW + ".json"
raw_new = "n" + RAW + ".json"
raw_home = "h" + RAW
CASES.append(("non-UTF-8 --config names the same file", [RESET, PLAIN,
    ("write", raw_cfg, json.dumps({"host": "rawhost", "port": PORT, "username": "u", "password": "p"})),
    *both("--config", raw_cfg, "config", "show"),
    *both("--config", raw_cfg, "config", "save"),
    *both("--config=" + raw_cfg, "config", "show"),
    *both("--config", raw_new, "config", "save"),
]))
CASES.append(("non-UTF-8 HOME names the same folder", [RESET, PLAIN,
    ("env", {"HOME": raw_home}),
    ("write", raw_home + "/.config/cli-anything-adguardhome.json", json.dumps({"host": "fromrawhome", "port": PORT, "username": "u", "password": "p"})),
    *both("config", "show"),
    *both("config", "save"),
]))

# New config files are created 0600.
def config_mode(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl != bl: return False
    pm, bm = pf.get("<BOX>/home/.config/cli-anything-adguardhome.json"), bf.get("<BOX>/home/.config/cli-anything-adguardhome.json")
    if not pm or pm != bm: return False
    mk = "<WORK>/mode.txt"
    pfiles = {k: v for k, v in pf.items() if k != mk}; bfiles = {k: v for k, v in bf.items() if k != mk}
    if pfiles != bfiles: return False
    return pf.get(mk) == "644\n" and bf.get(mk) == "600\n"
CASES.append(("config save new file mode", [RESET,
    ("write", "run.sh", "#!/bin/sh\nif [ -n \"$PYTHONPATH\" ]; then\n  exec " + shlex.quote(sys.executable) + " -c \"import sys; sys.argv[0]='cli-anything-adguardhome'; from cli_anything.adguardhome.adguardhome_cli import main; main()\" \"$@\"\nelse\n  exec " + shlex.quote(str(BLOOD)) + " \"$@\"\nfi\n"),
    ("sh", "chmod +x run.sh; umask 022; ./run.sh config save >/dev/null"),
    ("sh", shlex.quote(sys.executable) + " -c 'import os; p=os.path.expanduser(\"~/.config/cli-anything-adguardhome.json\"); open(\"mode.txt\",\"w\").write(format(os.stat(p).st_mode & 0o777, \"o\")+\"\\n\")'")
]))

def server_down(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or [x[0] for x in pl] != [x[0] for x in bl]: return False
    if pf != bf: return False
    for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
        if pcode != 1 or bcode != 1: return False
        if "s3cr3t" in pout + perr + bout + berr: return False
        if "--json" in args:
            if perr != "" or berr != "": return False
            try:
                pj, bj = json.loads(pout), json.loads(bout)
            except ValueError: return False
            if set(pj) != {"error"} or set(bj) != {"error"}: return False
            pe, be = pj["error"], bj["error"]
        else:
            if pout != "" or bout != "": return False
            pe, be = perr, berr
            if not pe.endswith("\n") or not be.endswith("\n"): return False
            pe, be = pe[:-1], be[:-1]
        head = "Cannot connect to AdGuardHome at http://127.0.0.1:1/control.\nEnsure AdGuardHome is running and accessible.\n"
        tail = "\n(the container serves its web interface on port 3000 - keep that port in the setup wizard)\nError: "
        if not pe.startswith(head) or not be.startswith(head): return False
        if "Or Docker: docker run --name adguardhome -p 1:3000 adguard/adguardhome" not in pe or "Or Docker: docker run --name adguardhome -p 1:3000 adguard/adguardhome" not in be: return False
        if tail not in pe or tail not in be: return False
        perr_tail = pe.split(tail, 1)[1]; berr_tail = be.split(tail, 1)[1]
        if "HTTPConnectionPool(host='127.0.0.1', port=1)" not in perr_tail: return False
        if not berr_tail or "s3cr3t" in berr_tail: return False
    return True

CASES.append(("server down", [RESET,
    ["--host", "127.0.0.1", "--port", "1", "--password", "s3cr3t", "server", "status"],
    ["--json", "--host", "127.0.0.1", "--port", "1", "--password", "s3cr3t", "server", "status"],
    ["--host", "127.0.0.1", "--port", "1", "--password", "s3cr3t", "config", "test"],
    ["--json", "--host", "127.0.0.1", "--port", "1", "--password", "s3cr3t", "filter", "list"]]))

def connection_failure(py_marker, blood_detail):
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != len(bl) or [x[0] for x in pl] != [x[0] for x in bl]: return False
        if pf != bf: return False
        prefix = ("Cannot connect to AdGuardHome at http://127.0.0.1:" + str(PORT) + "/control.\n"
                  "Ensure AdGuardHome is running and accessible.\n"
                  "Install: curl -s -S -L https://raw.githubusercontent.com/AdguardTeam/AdGuardHome/master/scripts/install.sh | sh -s -- -v\n"
                  "Or Docker: docker run --name adguardhome -p " + str(PORT) + ":3000 adguard/adguardhome\n"
                  "(the container serves its web interface on port 3000 - keep that port in the setup wizard)\n"
                  "Error: ")
        for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
            if pcode != 1 or bcode != 1: return False
            if "s3cr3t" in pout + perr + bout + berr: return False
            if "--json" in args:
                if perr != "" or berr != "": return False
                try: pj, bj = json.loads(pout), json.loads(bout)
                except ValueError: return False
                if set(pj) != {"error"} or set(bj) != {"error"}: return False
                pe, be = pj["error"], bj["error"]
            else:
                if pout != "" or bout != "": return False
                pe, be = perr, berr
                if not pe.endswith("\n") or not be.endswith("\n"): return False
                pe, be = pe[:-1], be[:-1]
            if not pe.startswith(prefix) or not be.startswith(prefix): return False
            pd, bd = pe[len(prefix):], be[len(prefix):]
            if py_marker not in pd or bd != blood_detail: return False
        return True
    return check

CASES.append(("server closes without an answer", [RESET, mode(raw="close"),
    *aboth("server", "status"), *aboth("filter", "list")]))
CASES.append(("server answers something that is not HTTP", [RESET, mode(raw="garbage"),
    *aboth("server", "status")]))
CASES.append(("server resets the connection", [RESET, mode(raw="reset"),
    *aboth("server", "status")]))
CASES.append(("body times out at 10 s", [RESET, mode(raw="hang_body", seconds="12"),
    *aboth("server", "status")]))

def home_unset_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    def load(files):
        for k, v in files.items():
            if k.endswith("/home-unset.json"):
                return json.loads(v)
        return None
    pr, br = load(pf), load(bf)
    if pr is None or br is None: return False
    nl = chr(10)
    message = "HOME is not set and no home directory is available"
    show = "host: 127.0.0.1" + nl + "port: <PORT>" + nl + "username: eu" + nl + "password: ***" + nl
    if pr["show"] != {"rc": 0, "out": show, "err": "", "hits": 0}: return False
    if pr["showjson"]["rc"] != 0 or pr["status"]["hits"] != 1 or pr["statusjson"]["hits"] != 1 or pr["test"]["hits"] != 1: return False
    if pr["nohome_hits"] != 3: return False
    if pr["save"]["rc"] != 0 or pr["save"]["err"] != "" or not pr["save"]["out"].startswith("saved: <BOX>/fake-passwd-home/.config/cli-anything-adguardhome.json" + nl): return False
    if pr["savejson"]["rc"] != 0 or pr["savejson"]["err"] != "": return False
    if '"host": "h"' not in pr["fake_config_after"] or '"username": "eu"' not in pr["fake_config_after"]: return False
    if pr["fake_config_after"] == pr["fake_config_before"]: return False
    for key in ("show", "showjson", "status", "statusjson", "test", "save", "savejson"):
        if br[key]["rc"] != 1 or br[key]["hits"] != 0: return False
        if key.endswith("json"):
            if br[key]["err"] != "" or br[key]["out"] != json.dumps({"error": message}) + nl: return False
        else:
            if br[key]["out"] != "" or br[key]["err"] != message + nl: return False
    if br["nohome_hits"] != 0: return False
    if br["fake_config_after"] != br["fake_config_before"]: return False
    cfgshow_out = "host: 127.0.0.1" + nl + "port: <PORT>" + nl + "username: " + nl + "password: " + nl
    if br["cfgshow"] != {"rc": 0, "out": cfgshow_out, "err": "", "hits": 0}: return False
    if br["cfgstatus"]["rc"] != 0 or br["cfgstatusjson"]["rc"] != 0 or br["cfgstatus"]["hits"] != 1 or br["cfgstatusjson"]["hits"] != 1: return False
    if br["cfg_hits"] != 2 or pr["cfg_hits"] != 2: return False
    if br["work_files"] != pr["work_files"] or br["fake_files"] != pr["fake_files"]: return False
    return True

CASES.append(("invalid URLs keep Python's messages", [RESET, PLAIN,
    *both("--host", "127.0.0.1", "--port", "99999", "server", "status"),
    *both("--host", "bad host", "--port", str(PORT), "server", "status"),
    *both("--host", "127.0.0.1", "--port", "-5", "server", "status"),
    *both("--host", "", "--port", str(PORT), "server", "status"),
    ("write", "nan.json", '{"host": "127.0.0.1", "port": NaN}'),
    *both("--config", "nan.json", "server", "status"),
    ("write", "float.json", '{"host": "127.0.0.1", "port": 48101.0}'),
    *both("--config", "float.json", "server", "status"),
    ("write", "emptyhost.json", '{"host": "", "port": ' + str(PORT) + '}'),
    *both("--config", "emptyhost.json", "server", "status"),
    ("write", "spacehost.json", '{"host": "bad host", "port": ' + str(PORT) + '}'),
    *both("--config", "spacehost.json", "server", "status"),
    fetch("hits-invalid-urls.txt")]))

HTTPS_TIMEOUT_SRC = r'''import json, socket, subprocess, sys, threading, time
from pathlib import Path
ls = socket.socket()
ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
ls.bind(("127.0.0.1", 0))
ls.listen(5)
port = ls.getsockname()[1]
def serve():
    while True:
        try: c, a = ls.accept()
        except OSError: return
        threading.Thread(target=lambda c=c: (time.sleep(13), c.close()), daemon=True).start()
threading.Thread(target=serve, daemon=True).start()
p = subprocess.run([__RUN__, "--https", "--host", "127.0.0.1", "--port", str(port), "server", "status"], capture_output=True, timeout=20)
ls.close()
res = {"rc": p.returncode, "out": p.stdout.decode("utf8", "replace").replace(str(port), "<PORT>"), "err": p.stderr.decode("utf8", "replace").replace(str(port), "<PORT>")}
Path("https-timeout.json").write_text(json.dumps(res, indent=2, sort_keys=True))
'''
CASES.append(("https request timeout names HTTPSConnectionPool", [
    ("write", "https_timeout.py", HTTPS_TIMEOUT_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " https_timeout.py"),
]))

HTTP_TIMEOUT_SRC = r'''import json, socket, subprocess, sys, threading, time
from pathlib import Path
ls = socket.socket()
ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
ls.bind(("127.0.0.1", 0))
ls.listen(5)
port = ls.getsockname()[1]
def serve():
    while True:
        try: c, a = ls.accept()
        except OSError: return
        threading.Thread(target=lambda c=c: (time.sleep(13), c.close()), daemon=True).start()
threading.Thread(target=serve, daemon=True).start()
p = subprocess.run([__RUN__, "--host", "127.0.0.1", "--port", str(port), "server", "status"], capture_output=True, timeout=20)
ls.close()
res = {"rc": p.returncode, "out": p.stdout.decode("utf8", "replace").replace(str(port), "<PORT>"), "err": p.stderr.decode("utf8", "replace").replace(str(port), "<PORT>")}
Path("http-timeout.json").write_text(json.dumps(res, indent=2, sort_keys=True))
'''
CASES.append(("http request timeout waiting for headers", [
    ("write", "http_timeout.py", HTTP_TIMEOUT_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " http_timeout.py"),
]))

def http_headers_timeout(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl != bl or set(pf) != set(bf): return False
    for k in pf:
        if k.endswith("/http-timeout.json"): continue
        if pf[k] != bf[k]: return False
    def load(files):
        for k, v in files.items():
            if k.endswith("/http-timeout.json"):
                return json.loads(v)
        return None
    pr, br = load(pf), load(bf)
    if pr is None or br is None or set(pr) != {"rc", "out", "err"} or set(br) != {"rc", "out", "err"}: return False
    if pr["rc"] != 1 or pr["out"] != "" or br["rc"] != 1 or br["out"] != "": return False
    if pr["err"] != "HTTPConnectionPool(host='127.0.0.1', port=<PORT>): Read timed out. (read timeout=10)\n": return False
    prefix = ("Cannot connect to AdGuardHome at http://127.0.0.1:<PORT>/control.\n"
              "Ensure AdGuardHome is running and accessible.\n"
              "Install: curl -s -S -L https://raw.githubusercontent.com/AdguardTeam/AdGuardHome/master/scripts/install.sh | sh -s -- -v\n"
              "Or Docker: docker run --name adguardhome -p <PORT>:3000 adguard/adguardhome\n"
              "(the container serves its web interface on port 3000 - keep that port in the setup wizard)\n"
              "Error: ")
    detail = "HTTPConnectionPool(host='127.0.0.1', port=<PORT>): Read timed out. (read timeout=10)\n"
    return br["err"] == prefix + detail

def bytes_save_crash(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or [x[0] for x in pl] != [x[0] for x in bl]: return False
    if pf != bf: return False
    marker = "UnicodeEncodeError: 'utf-8' codec can't encode character '" + chr(92) + "udcff'"
    plain_saves = 0
    for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
        if args[-2:] == ["config", "save"] and "--json" not in args:
            plain_saves += 1
            if pcode != 1 or pout != "" or bcode != 0 or berr != "": return False
            if marker not in perr: return False
            if not bout.startswith("saved: "): return False
        elif (pcode, pout, perr) != (bcode, bout, berr):
            return False
    return plain_saves > 0

UNSET_HOME_SRC = r'''import http.server, json, os, pathlib, shutil, subprocess, sys, threading
from pathlib import Path
work = Path.cwd()
fake = Path(os.environ["TMPDIR"]) / "fake-passwd-home"
if fake.exists(): shutil.rmtree(fake)
(fake / ".config").mkdir(parents=True)
original = '{"host": "127.0.0.1", "port": 0}'
count = {"n": 0}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self):
        count["n"] += 1
        b = b'{"version": "v-test", "running": true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    do_GET = do_POST = out
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def norm(x): return x.replace(str(port), "<PORT>")
fake_cfg = fake / ".config" / "cli-anything-adguardhome.json"
fake_cfg.write_text(json.dumps({"host": "127.0.0.1", "port": port}))
res = {}
work_cfg = work / "cfg.json"
work_cfg.write_text(json.dumps({"host": "127.0.0.1", "port": port}))
def py_cmd(args):
    code = chr(10).join([
        "import os, pwd, sys",
        "fake = os.environ.pop('FAKE_PASSWD_HOME')",
        "import pwd as _pwd",
        "def getpwuid(uid):",
        "    return _pwd.struct_passwd(('u','x',uid,uid,'',fake,'/bin/sh'))",
        "pwd.getpwuid = getpwuid",
        "sys.argv = ['cli-anything-adguardhome'] + sys.argv[1:]",
        "from cli_anything.adguardhome.adguardhome_cli import main",
        "main()",
    ])
    return [sys.executable, "-c", code, *args]
def run(label, args, with_env):
    e = dict(os.environ)
    e.pop("HOME", None)
    if with_env:
        e.update({"AGH_HOST": "127.0.0.1", "AGH_PORT": str(port), "AGH_USERNAME": "eu", "AGH_PASSWORD": "ep"})
    if os.environ.get("PYTHONPATH"):
        e["FAKE_PASSWD_HOME"] = str(fake)
        cmd = py_cmd(args)
    else:
        cmd = [__RUN__, *args]
    before = count["n"]
    p = subprocess.run(cmd, cwd=work, env=e, capture_output=True)
    after = count["n"]
    res[label] = {"rc": p.returncode, "out": norm(p.stdout.decode("utf8", "replace")), "err": norm(p.stderr.decode("utf8", "replace")), "hits": after - before}
nohome = [("show", ["config", "show"]), ("showjson", ["--json", "config", "show"]),
          ("status", ["server", "status"]), ("statusjson", ["--json", "server", "status"]),
          ("test", ["config", "test"]), ("save", ["--host", "h", "config", "save"]),
          ("savejson", ["--json", "--host", "h", "config", "save"])]
for label, args in nohome:
    run(label, args, True)
res["nohome_hits"] = sum(res[k]["hits"] for k, _ in nohome)
withcfg = [("cfgshow", ["--config", "cfg.json", "config", "show"]),
           ("cfgstatus", ["--config", "cfg.json", "server", "status"]),
           ("cfgstatusjson", ["--json", "--config", "cfg.json", "server", "status"])]
for label, args in withcfg:
    run(label, args, False)
res["cfg_hits"] = sum(res[k]["hits"] for k, _ in withcfg)
res["fake_config_before"] = '{"host": "127.0.0.1", "port": <PORT>}'
res["fake_config_after"] = norm(fake_cfg.read_text())
res["work_files"] = sorted(str(x.relative_to(work)) for x in work.rglob("*"))
res["fake_files"] = sorted(str(x.relative_to(fake)) for x in fake.rglob("*"))
fake_cfg.write_text(original)
work_cfg.write_text(original)
Path("home-unset.json").write_text(json.dumps(res, indent=2, sort_keys=True))
'''
CASES.append(("HOME unset fails clearly on save", [
    ("write", "unset_home.py", UNSET_HOME_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " unset_home.py"),
]))

CASES.append(("config save follows the path the system resolves", [
    ("sh", "mkdir -p \"$HOME\"; printf homekeep > \"$HOME/x\"; mkdir -p real/sub; ln -s real/sub a; printf keep > c.json; printf old > real/c.json; ln -s target.json dangling.json"),
    *both("--config=~/x", "--host", "h", "config", "save"),
    *both("--config=~/x", "config", "show"),
    *both("--config", "a/../c.json", "--host", "h", "config", "save"),
    *both("--config", "a/../c.json", "config", "show"),
    *both("--config", "dangling.json", "--host", "h", "config", "save"),
    *both("--config", "dangling.json", "config", "show"),
]))

CASES.append(("--config inside a folder without search permission is refused", [RESET, PLAIN,
    ("sh", "mkdir locked; chmod 000 locked"),
    ["--config", "locked/agh.json", "config", "show"],
    ["--json", "--config", "locked/agh.json", "config", "show"],
    ["--config", "locked/agh.json", "server", "status"],
    ["--json", "--config", "locked/agh.json", "config", "save"],
    ["--config", "locked/a/x.json", "--host", "h", "config", "save"],
    fetch("hits-locked.txt"),
    ("sh", "chmod 755 locked"),
]))

CASES.append(("config save keeps hard links and refuses a self link", [
    ("write", "hard1.json", "{}"),
    ("sh", "ln hard1.json hard2.json"),
    *both("--host", "h", "--config", "hard1.json", "config", "save"),
    *both("--config", "hard1.json", "config", "show"),
    ("sh", "ln -s self.json self.json"),
    *both("--host", "h", "--config", "self.json", "config", "save"),
]))

META_SAVE_SRC = r"""import grp, json, os, subprocess
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
def save(args):
    p = subprocess.run([RUN, *args], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    return p.returncode
def meta(path):
    st = os.stat(path)
    return {"content": Path(path).read_text(), "uid": st.st_uid, "gid": st.st_gid, "mode": format(st.st_mode & 0o7777, "o"), "nlink": st.st_nlink}
res = {}
p = WORK / "cfg.json"
p.write_text('{"old": "meta"}')
os.chmod(p, 0o664)
res["common_rc"] = save(["--config", str(p), "--host", "new", "config", "save"])
res["common"] = meta(p)
h1 = WORK / "hard1.json"; h2 = WORK / "hard2.json"
h1.write_text('{"old": "hard"}')
os.link(h1, h2)
os.chmod(h1, 0o640)
res["hard_rc"] = save(["--config", str(h1), "--host", "new", "config", "save"])
res["hard1"] = meta(h1); res["hard2"] = meta(h2)
probe = WORK / "probe"
probe.write_text("x")
extra = None
try:
    for g in grp.getgrall():
        if g.gr_gid == os.getgid(): continue
        try:
            os.chown(probe, -1, g.gr_gid)
            extra = g.gr_gid
            break
        except OSError:
            pass
finally:
    probe.unlink()
res["extra_gid"] = extra if extra is not None else "skipped"
if extra is not None:
    gp = WORK / "group.json"
    gp.write_text('{"old": "group"}')
    os.chmod(gp, 0o664)
    os.chown(gp, -1, extra)
    res["group_rc"] = save(["--config", str(gp), "--host", "new", "config", "save"])
    res["group"] = meta(gp)
res["temps"] = sorted(x.name for x in WORK.iterdir() if "blood-tmp" in x.name)
Path("meta.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
CASES.append(("config save keeps owner, group, mode and links", [
    ("write", "meta-save.py", META_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " meta-save.py"),
]))

TRACE_SAVE_SRC = r"""import ctypes, json, os, signal, subprocess, sys, time
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
ARCH = os.uname().machine
if ARCH == "x86_64":
    NR = {"write": 1, "pwrite": 18, "writev": 20, "ftruncate": 77, "flock": 73, "fsync": 74, "fchmod": 91, "fchown": 93, "rename": 82, "renameat": 264, "renameat2": 316, "openat": 257}
elif ARCH in ("aarch64", "arm64"):
    NR = {"write": 64, "pwrite": 68, "writev": 66, "ftruncate": 46, "flock": 32, "fsync": 82, "fchmod": 52, "fchown": 55, "renameat": 38, "renameat2": 276, "openat": 56}
else:
    NR = {}
class SyscallInfo(ctypes.Structure):
    _fields_ = [("op", ctypes.c_uint8), ("pad", ctypes.c_uint8 * 3), ("arch", ctypes.c_uint32),
                ("ip", ctypes.c_uint64), ("sp", ctypes.c_uint64), ("nr", ctypes.c_uint64),
                ("args", ctypes.c_uint64 * 6), ("ret", ctypes.c_int64)]
libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
TRACEME, SYSCALL, SETOPTIONS, GETINFO = 0, 24, 0x4200, 0x420e
def read_cstr(pid, addr, n=512):
    try:
        fd = os.open("/proc/%d/mem" % pid, os.O_RDONLY)
        try: data = os.pread(fd, n, addr)
        finally: os.close(fd)
        return data.split(b"\0", 1)[0].decode("utf8", "replace")
    except OSError:
        return ""
def rel(p):
    try: return str(Path(p).resolve().relative_to(WORK.resolve()))
    except Exception: return p
def trace(args):
    def pre():
        if libc.ptrace(TRACEME, 0, None, None) != 0: os._exit(126)
    p = subprocess.Popen([RUN, *args], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre, start_new_session=True)
    os.waitpid(p.pid, 0)
    libc.ptrace(SETOPTIONS, p.pid, None, ctypes.c_void_p(1))
    events = []
    deadline = time.time() + 20
    names = {v: k for k, v in NR.items()}
    while time.time() < deadline:
        if libc.ptrace(SYSCALL, p.pid, None, None) != 0: break
        wpid, st = os.waitpid(p.pid, 0)
        if os.WIFEXITED(st) or os.WIFSIGNALED(st): break
        if os.WIFSTOPPED(st):
            info = SyscallInfo()
            n = libc.ptrace(GETINFO, p.pid, ctypes.c_void_p(ctypes.sizeof(info)), ctypes.byref(info))
            if n >= 0 and info.op == 1:
                name = names.get(int(info.nr))
                if name:
                    a = info.args
                    path = ""
                    if name in ("write", "pwrite", "writev", "ftruncate", "flock", "fsync", "fchmod", "fchown"):
                        try: path = os.readlink("/proc/%d/fd/%d" % (p.pid, int(a[0])))
                        except OSError: path = ""
                    elif name == "rename":
                        path = read_cstr(p.pid, int(a[0])) + " -> " + read_cstr(p.pid, int(a[1]))
                    elif name in ("renameat", "renameat2"):
                        path = read_cstr(p.pid, int(a[1])) + " -> " + read_cstr(p.pid, int(a[3]))
                    elif name == "openat":
                        path = read_cstr(p.pid, int(a[1]))
                        ev = {"i": len(events), "name": name, "path": rel(path), "mode": int(a[3]) & 0o7777, "flags": int(a[2])}
                        events.append(ev)
                        continue
                    ev = {"i": len(events), "name": name, "path": rel(path) if " -> " not in path else " -> ".join(rel(x.strip()) for x in path.split(" -> ", 1))}
                    if name == "fchown":
                        ev["uid"] = int(a[1]); ev["gid"] = int(a[2])
                    if name == "fchmod":
                        ev["mode"] = int(a[1]) & 0o7777
                    events.append(ev)
    try:
        out, err = p.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL); out, err = p.communicate()
    return p.returncode, events
cfg = WORK / "cfg.json"
cfg.write_text(json.dumps({"old": "x" * 500}))
os.chmod(cfg, 0o664)
st_before = os.stat(cfg)
rc, events = trace(["--config", str(cfg), "--host", "new", "config", "save"])
st_after = os.stat(cfg)
res = {"ran": True, "arch": ARCH, "rc": rc,
       "uid": st_before.st_uid, "gid": st_before.st_gid, "before_mode": format(st_before.st_mode & 0o7777, "o"),
       "after_mode": format(st_after.st_mode & 0o7777, "o"), "after_uid": st_after.st_uid, "after_gid": st_after.st_gid,
       "same_inode": st_before.st_ino == st_after.st_ino,
       "content_ok": json.loads(cfg.read_text()) == {"host": "new", "port": 3000, "username": "", "password": "", "https": False},
       "events": events}
Path("trace.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
def trace_save_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/trace.json"])
        br = json.loads(bf["<WORK>/trace.json"])
    except (KeyError, ValueError, TypeError):
        return False
    if not pr.get("ran") or not br.get("ran"): return False
    if br.get("rc") != 0 or not br.get("content_ok"): return False
    if not br.get("same_inode"): return False
    if br.get("after_uid") != br.get("uid") or br.get("after_gid") != br.get("gid"): return False
    if br.get("after_mode") != "664" or br.get("before_mode") != "664": return False
    ev = br.get("events", [])
    def on_cfg(e): return e.get("path") == "cfg.json"
    if any("blood-tmp" in e.get("path", "") for e in ev): return False
    if any(e["name"] in ("fchown", "fchmod", "rename", "renameat", "renameat2") for e in ev): return False
    opens = [e for e in ev if e["name"] == "openat" and on_cfg(e) and (e.get("flags", 0) & 3) != 0]
    if len(opens) != 1: return False
    if opens[0].get("flags", 0) & 0o1000: return False
    locks = [e for e in ev if e["name"] == "flock" and on_cfg(e)]
    writes = [e for e in ev if e["name"] in ("write", "pwrite", "writev") and on_cfg(e)]
    truncs = [e for e in ev if e["name"] == "ftruncate" and on_cfg(e)]
    syncs = [e for e in ev if e["name"] == "fsync" and on_cfg(e)]
    if len(locks) != 1 or len(writes) != 1 or len(truncs) != 1 or len(syncs) != 1: return False
    if not (locks[0]["i"] < writes[0]["i"] < truncs[0]["i"] < syncs[0]["i"]): return False
    pev = pr.get("events", [])
    popens = [e for e in pev if e["name"] == "openat" and on_cfg(e) and (e.get("flags", 0) & 3) != 0]
    if not popens or not all(e.get("flags", 0) & 0o1000 for e in popens): return False
    return True
if sys.platform.startswith("linux"):
    CASES.append(("config save rewrites the file in place under flock", [
        ("write", "trace-save.py", TRACE_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
        ("sh", shlex.quote(sys.executable) + " trace-save.py"),
    ]))

REWRITE_DISK_SRC = r"""import json, os, resource, signal, subprocess
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
OLD = {"old": True}
def save(args, pre=None):
    return subprocess.run([RUN, *args], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre, timeout=20)
def limit():
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
def meta(path):
    st = os.stat(path)
    return {"uid": st.st_uid, "gid": st.st_gid, "mode": format(st.st_mode & 0o7777, "o"), "nlink": st.st_nlink, "content": Path(path).read_text()}
def no_temps(d):
    return sorted(x.name for x in Path(d).iterdir() if "blood-tmp" in x.name)
res = {}
d = WORK / "hardfull"; d.mkdir()
a = d / "a.json"; b = d / "b.json"
a.write_text(json.dumps(OLD)); os.link(a, b); os.chmod(a, 0o664)
p = save(["--config", str(a), "--host", "new", "config", "save"], pre=limit)
res["hard_disk"] = {"rc": p.returncode, "before": meta(a), "after": meta(a), "b": meta(b), "temps": no_temps(d)}
d2 = WORK / "procfull"; d2.mkdir()
a2 = d2 / "cfg.json"
a2.write_text(json.dumps(OLD)); os.chmod(a2, 0o640)
before2 = meta(a2)
os.chmod(d2, 0o555)
try:
    p2 = save(["--config", str(a2), "--host", "new", "config", "save"], pre=limit)
    res["folder_disk"] = {"rc": p2.returncode, "before": before2, "after": meta(a2), "temps": no_temps(d2)}
finally:
    os.chmod(d2, 0o755)
Path("rewrite-disk.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
CASES.append(("config save in place keeps the original when the disk is full", [
    ("write", "rewrite-disk.py", REWRITE_DISK_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " rewrite-disk.py"),
]))
def rewrite_disk_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/rewrite-disk.json"])
        br = json.loads(bf["<WORK>/rewrite-disk.json"])
    except (KeyError, ValueError, TypeError):
        return False
    old = json.dumps({"old": True})
    for key in ("hard_disk", "folder_disk"):
        b = br.get(key)
        if not b: return False
        before, after = b["before"], b["after"]
        if b["rc"] == 0 or after["content"] != old: return False
        if (after["uid"], after["gid"], after["mode"], after["nlink"]) != (before["uid"], before["gid"], before["mode"], before["nlink"]): return False
        if b["temps"]: return False
        if key == "hard_disk" and b["b"] != b["after"]: return False
        p = pr.get(key)
        if not p or p["rc"] == 0: return False
        if p["after"]["content"] == old: return False
    return True
RLIMIT_SAVE_SRC = r"""import json, os, resource, signal, subprocess, sys
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
MODE = __MODE__
SUBCASES = __SUBCASES__
def old_of_len(n):
    pre = '{"old":"'; suf = '"}'
    return pre + "x" * (n - len(pre) - len(suf)) + suf
def body_of(host, pw):
    return {"host": host, "port": 3000, "username": "", "password": pw, "https": False}
d = WORK / "rlimit"; d.mkdir(exist_ok=True)
res = {}
for label, old_len, host, pw, limit in SUBCASES:
    p = d / (label + ".json")
    old_text = old_of_len(old_len)
    p.write_text(old_text)
    os.chmod(p, 0o640)
    def pre():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    r = subprocess.run([RUN, "--config", str(p), "--host", host, "--password", pw, "config", "save"],
                       cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       preexec_fn=pre, timeout=20)
    try:
        data = p.read_text()
    except Exception as e:
        data = None
    try:
        val = json.loads(data) if data is not None else None
        parsed = val is not None
    except ValueError:
        val = None; parsed = False
    expected_new = body_of(host, pw)
    res[label] = {"old_len": old_len, "new_len": len(json.dumps(expected_new, indent=2).encode()), "limit": limit,
                  "rc": r.returncode, "len": len(data.encode()) if data is not None else -1,
                  "old_kept": data == old_text, "is_old": val == {"old": "x" * (old_len - len('{"old":"') - 2)},
                  "is_new": val == expected_new, "parsed": parsed,
                  "mode": format(os.stat(p).st_mode & 0o7777, "o"),
                  "err": r.stderr.decode("utf8", "replace").strip().splitlines()[-1][:200] if r.stderr else ""}
Path("rlimit-save.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
GROW_SUBCASES = [
    ("small", 100, "h", "P" * 250, 215),
    ("big", 5000, "h", "P" * 6000, 5500),
]
SHRINK_SUBCASES = [
    ("shrink", 500, "h", "P" * 300, 200),
]
FIT_SUBCASES = [
    ("old2927", 2927, "h", "", 2048),
    ("old1009", 1009, "h", "", 1000),
]
CASES.append(("config save with RLIMIT_FSIZE between old and new length keeps the old config", [
    ("write", "rlimit-grow.py", RLIMIT_SAVE_SRC.replace("__RUN__", repr(str(RUN))).replace("__MODE__", repr("grow")).replace("__SUBCASES__", repr(GROW_SUBCASES))),
    ("sh", shlex.quote(sys.executable) + " rlimit-grow.py"),
]))
def rlimit_grow_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/rlimit-save.json"])
        br = json.loads(bf["<WORK>/rlimit-save.json"])
    except (KeyError, ValueError, TypeError):
        return False
    for label in ("small", "big"):
        b = br.get(label); p = pr.get(label)
        if not b or not p: return False
        if not (b["old_len"] < b["limit"] < b["new_len"]): return False
        if b["rc"] == 0 or not b["old_kept"] or not b["is_old"] or b["len"] != b["old_len"]: return False
        if b["mode"] != "640": return False
        if "File too large" not in b["err"] or "Input/output error" in b["err"]: return False
        if p["rc"] == 0 or p["old_kept"]: return False
        if "File too large" not in p["err"]: return False
    return True

CASES.append(("config save with RLIMIT_FSIZE below the old length keeps the old config when the new body does not fit", [
    ("write", "rlimit-shrink.py", RLIMIT_SAVE_SRC.replace("__RUN__", repr(str(RUN))).replace("__MODE__", repr("shrink")).replace("__SUBCASES__", repr(SHRINK_SUBCASES))),
    ("sh", shlex.quote(sys.executable) + " rlimit-shrink.py"),
]))
def rlimit_shrink_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/rlimit-save.json"])
        br = json.loads(bf["<WORK>/rlimit-save.json"])
    except (KeyError, ValueError, TypeError):
        return False
    b = br.get("shrink"); p = pr.get("shrink")
    if not b or not p: return False
    if not (b["limit"] < b["new_len"] < b["old_len"]): return False
    if b["rc"] == 0 or not b["old_kept"] or not b["is_old"] or b["len"] != b["old_len"]: return False
    if b["mode"] != "640": return False
    if "File too large" not in b["err"] or "Input/output error" in b["err"]: return False
    if p["rc"] == 0 or p["old_kept"]: return False
    if "File too large" not in p["err"]: return False
    return True

CASES.append(("config save with RLIMIT_FSIZE below the old length truncates to a body that fits", [
    ("write", "rlimit-fit.py", RLIMIT_SAVE_SRC.replace("__RUN__", repr(str(RUN))).replace("__MODE__", repr("fit")).replace("__SUBCASES__", repr(FIT_SUBCASES))),
    ("sh", shlex.quote(sys.executable) + " rlimit-fit.py"),
]))

RACE_SAVE_SRC = r"""import fcntl, json, os, subprocess, sys, time
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
OLD = {"old": True}
def body(host, pw):
    return {"host": host, "port": 3000, "username": "", "password": pw, "https": False}
A = body("hostA", "A" * 60000)
B = body("hostB", "B" * 1000)
iters = int(sys.argv[1]) if len(sys.argv) > 1 else 60
bad = []
d = WORK / "race"; d.mkdir()
a = d / "a.json"; b = d / "b.json"
for i in range(iters):
    for x in (a, b):
        if x.exists() or x.is_symlink(): x.unlink()
    a.write_text(json.dumps(OLD)); os.link(a, b); os.chmod(a, 0o660)
    st0 = os.stat(a)
    args = [["--config", str(a), "--host", "hostA", "--password", A["password"], "config", "save"],
            ["--config", str(a), "--host", "hostB", "--password", B["password"], "config", "save"]]
    ps = [subprocess.Popen([RUN, *ar], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for ar in args]
    out = [p.communicate(timeout=20) for p in ps]
    rcs = [p.returncode for p in ps]
    ca, cb = a.read_text(), b.read_text()
    why = []
    if rcs != [0, 0]: why.append("rc=" + repr(rcs))
    if ca != cb: why.append("links differ")
    try:
        val = json.loads(ca)
        if val not in (A, B): why.append("mixed config")
    except ValueError:
        why.append("invalid json")
    st = os.stat(a)
    if (st.st_uid, st.st_gid, st.st_mode & 0o7777, st.st_nlink) != (st0.st_uid, st0.st_gid, 0o660, 2): why.append("meta")
    extra = sorted(x.name for x in d.iterdir() if x.name not in ("a.json", "b.json"))
    if extra: why.append("extra=" + ",".join(extra))
    if why: bad.append({"i": i, "why": why})
ld = WORK / "lockprobe"; ld.mkdir()
l1 = ld / "a.json"; l2 = ld / "b.json"
l1.write_text(json.dumps(OLD)); os.link(l1, l2); os.chmod(l1, 0o664)
holder = open(l1, "r+")
fcntl.flock(holder, fcntl.LOCK_EX)
lp = subprocess.Popen([RUN, "--config", str(l1), "--host", "hostL", "config", "save"], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
deadline = time.time() + 1.0
changed = False
while time.time() < deadline:
    if l1.read_text() != json.dumps(OLD):
        changed = True; break
    if lp.poll() is not None:
        changed = l1.read_text() != json.dumps(OLD); break
    time.sleep(0.01)
fcntl.flock(holder, fcntl.LOCK_UN)
holder.close()
lp.communicate(timeout=10)
res = {"iters": iters, "bad": len(bad), "first": bad[:3], "uid": st0.st_uid, "gid": st0.st_gid,
       "changed_while_locked": changed, "lock_rc": lp.returncode}
Path("race.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
CASES.append(("config save from two processes on a hard link leaves one whole config", [
    ("write", "race-save.py", RACE_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " race-save.py 60"),
]))
def race_save_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/race.json"])
        br = json.loads(bf["<WORK>/race.json"])
    except (KeyError, ValueError, TypeError):
        return False
    if br.get("iters") != 60 or br.get("bad") != 0: return False
    if br.get("changed_while_locked") is not False or br.get("lock_rc") != 0: return False
    if pr.get("iters") != 60: return False
    if pr.get("changed_while_locked") is not True: return False
    if pr.get("bad", 0) > 60: return False
    return True
LOCK_SAVE_SRC = r"""import fcntl, json, os, subprocess, sys, time
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
OLD = {"old": True}
d = WORK / "lock"; d.mkdir()
a = d / "a.json"; b = d / "b.json"
a.write_text(json.dumps(OLD)); os.link(a, b); os.chmod(a, 0o664)
st0 = os.stat(a)
holder = open(a, "r+")
fcntl.flock(holder, fcntl.LOCK_EX)
p = subprocess.Popen([RUN, "--config", str(a), "--host", "new", "config", "save"], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
time.sleep(0.5)
alive = p.poll() is None
mid = a.read_text()
fcntl.flock(holder, fcntl.LOCK_UN)
holder.close()
out, err = p.communicate(timeout=10)
st = os.stat(a)
res = {"alive_while_locked": alive, "mid": mid, "rc": p.returncode, "out": out.decode(), "err": err.decode(),
       "after": a.read_text(), "b": b.read_text(), "uid": st.st_uid, "gid": st.st_gid,
       "mode": format(st.st_mode & 0o7777, "o"), "nlink": st.st_nlink,
       "before_meta": [st0.st_uid, st0.st_gid, format(st0.st_mode & 0o7777, "o"), st0.st_nlink],
       "temps": sorted(x.name for x in d.iterdir() if x.name not in ("a.json", "b.json"))}
Path("lock.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
CASES.append(("config save waits for the flock on a hard link", [
    ("write", "lock-save.py", LOCK_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " lock-save.py"),
]))
def lock_save_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/lock.json"])
        br = json.loads(bf["<WORK>/lock.json"])
    except (KeyError, ValueError, TypeError):
        return False
    if not br.get("alive_while_locked"): return False
    if br.get("mid") != json.dumps({"old": True}): return False
    if br.get("rc") != 0 or br.get("after") != br.get("b"): return False
    if not br.get("after") or br.get("after") == json.dumps({"old": True}): return False
    if [br["uid"], br["gid"], br["mode"], br["nlink"]] != br.get("before_meta"): return False
    if br.get("temps"): return False
    if not pr or not pr.get("after") or pr.get("after") == json.dumps({"old": True}): return False
    return True

NEW_RACE_SAVE_SRC = r"""import json, os, subprocess, sys
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
A = {"host": "a", "port": 3000, "username": "", "password": "", "https": False}
B = {"host": "b" * 55, "port": 3000, "username": "", "password": "", "https": False}
iters = int(sys.argv[1]) if len(sys.argv) > 1 else 200
bad = []
modes = set()
d = WORK / "newrace"; d.mkdir()
a = d / "cfg.json"
for i in range(iters):
    if a.exists() or a.is_symlink(): a.unlink()
    args = [["--config", str(a), "--host", "a", "config", "save"],
            ["--config", str(a), "--host", "b" * 55, "config", "save"]]
    ps = [subprocess.Popen([RUN, *ar], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for ar in args]
    out = [p.communicate(timeout=20) for p in ps]
    rcs = [p.returncode for p in ps]
    why = []
    if rcs != [0, 0]: why.append("rc=" + repr(rcs))
    try:
        text = a.read_text()
        val = json.loads(text)
        if val not in (A, B): why.append("wrong json")
    except Exception as e:
        why.append("read:" + type(e).__name__)
    try:
        st = os.stat(a)
        modes.add(format(st.st_mode & 0o7777, "o"))
        if st.st_mode & 0o7777 != 0o600: why.append("mode")
    except OSError:
        why.append("stat")
    if why: bad.append({"i": i, "why": why})
if a.exists() or a.is_symlink(): a.unlink()
d.rmdir()
res = {"iters": iters, "bad": len(bad), "first": bad[:3], "modes": sorted(modes)}
Path("new-race.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
CASES.append(("config save from two processes creating the same file leaves one whole config", [
    ("write", "new-race-save.py", NEW_RACE_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " new-race-save.py 200"),
]))
def new_race_save_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/new-race.json"])
        br = json.loads(bf["<WORK>/new-race.json"])
    except (KeyError, ValueError, TypeError):
        return False
    if br.get("iters") != 200 or br.get("bad") != 0: return False
    if br.get("modes") != ["600"]: return False
    if pr.get("iters") != 200: return False
    if pr.get("bad", 0) > 200: return False
    if pr.get("modes") == ["600"]: return False
    return True

DELAY_CREATE_SRC = r"""import ctypes, json, os, signal, subprocess, sys, time
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
ARCH = os.uname().machine
if ARCH == "x86_64": NR_FLOCK = 73
elif ARCH in ("aarch64", "arm64"): NR_FLOCK = 32
else: NR_FLOCK = -1
class SyscallInfo(ctypes.Structure):
    _fields_ = [("op", ctypes.c_uint8), ("pad", ctypes.c_uint8 * 3), ("arch", ctypes.c_uint32),
                ("ip", ctypes.c_uint64), ("sp", ctypes.c_uint64), ("nr", ctypes.c_uint64),
                ("args", ctypes.c_uint64 * 6), ("ret", ctypes.c_int64)]
libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
TRACEME, SYSCALL, SETOPTIONS, GETINFO = 0, 24, 0x4200, 0x420e
A = {"host": "a", "port": 3000, "username": "", "password": "", "https": False}
B = {"host": "b" * 55, "port": 3000, "username": "", "password": "P" * 500, "https": False}
d = WORK / "delay"; d.mkdir()
cfg = d / "cfg.json"
args_a = ["--config", str(cfg), "--host", "a", "config", "save"]
args_b = ["--config", str(cfg), "--host", "b" * 55, "--password", "P" * 500, "config", "save"]
def pre():
    if libc.ptrace(TRACEME, 0, None, None) != 0: os._exit(126)
pa = subprocess.Popen([RUN, *args_a], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre, start_new_session=True)
os.waitpid(pa.pid, 0)
libc.ptrace(SETOPTIONS, pa.pid, None, ctypes.c_void_p(1))
stopped = False
reaped = None
deadline = time.time() + 20
while time.time() < deadline:
    if libc.ptrace(SYSCALL, pa.pid, None, None) != 0: break
    wpid, st = os.waitpid(pa.pid, 0)
    if os.WIFEXITED(st) or os.WIFSIGNALED(st): reaped = st; break
    if os.WIFSTOPPED(st):
        info = SyscallInfo()
        n = libc.ptrace(GETINFO, pa.pid, ctypes.c_void_p(ctypes.sizeof(info)), ctypes.byref(info))
        if n >= 0 and info.op == 1 and int(info.nr) == NR_FLOCK:
            stopped = True
            break
if stopped:
    pb = subprocess.run([RUN, *args_b], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    b_rc = pb.returncode
    deadline = time.time() + 20
    while time.time() < deadline:
        if libc.ptrace(SYSCALL, pa.pid, None, None) != 0: break
        wpid, st = os.waitpid(pa.pid, 0)
        if os.WIFEXITED(st) or os.WIFSIGNALED(st): reaped = st; break
else:
    pb = None
    b_rc = None
try:
    if reaped is not None:
        pa.returncode = os.waitstatus_to_exitcode(reaped)
    else:
        pa.wait(timeout=10)
except Exception:
    pass
try:
    out_a, err_a = pa.communicate(timeout=10)
except Exception:
    try: os.kill(pa.pid, signal.SIGKILL)
    except OSError: pass
    out_a, err_a = pa.communicate()
if not stopped:
    pb = subprocess.run([RUN, *args_b], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    b_rc = pb.returncode
try:
    text = cfg.read_text(); val = json.loads(text)
except Exception as e:
    val = None
try:
    mode = format(os.stat(cfg).st_mode & 0o7777, "o")
except OSError:
    mode = None
res = {"stopped": stopped, "a_rc": pa.returncode, "b_rc": b_rc, "is_a": val == A, "is_b": val == B,
       "valid": val is not None, "mode": mode, "a_err": err_a.decode("utf8", "replace")[:300]}
Path("delay-create.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
if sys.platform.startswith("linux"):
    CASES.append(("config save delays one creation between open and flock", [
        ("write", "delay-create.py", DELAY_CREATE_SRC.replace("__RUN__", repr(str(RUN)))),
        ("sh", shlex.quote(sys.executable) + " delay-create.py"),
    ]))
def delay_create_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/delay-create.json"])
        br = json.loads(bf["<WORK>/delay-create.json"])
    except (KeyError, ValueError, TypeError):
        return False
    if not br.get("stopped"): return False
    if br.get("a_rc") != 0 or br.get("b_rc") != 0: return False
    if not br.get("valid") or not br.get("is_a"): return False
    if br.get("mode") != "600": return False
    if pr.get("stopped") is not False: return False
    if pr.get("b_rc") != 0 or not pr.get("valid") or not pr.get("is_b"): return False
    return True

KILL_SWEEP_SRC = r"""import ctypes, json, os, signal, subprocess, sys, time
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
ARCH = os.uname().machine
if ARCH == "x86_64":
    NR = {"write": 1, "pwrite": 18, "writev": 20, "ftruncate": 77, "flock": 73, "fsync": 74, "fchmod": 91, "fchown": 93, "rename": 82, "renameat": 264, "renameat2": 316, "openat": 257}
elif ARCH in ("aarch64", "arm64"):
    NR = {"write": 64, "pwrite": 68, "writev": 66, "ftruncate": 46, "flock": 32, "fsync": 82, "fchmod": 52, "fchown": 55, "renameat": 38, "renameat2": 276, "openat": 56}
else:
    NR = {}
NAMES = {v: k for k, v in NR.items()}
class SyscallInfo(ctypes.Structure):
    _fields_ = [("op", ctypes.c_uint8), ("pad", ctypes.c_uint8 * 3), ("arch", ctypes.c_uint32),
                ("ip", ctypes.c_uint64), ("sp", ctypes.c_uint64), ("nr", ctypes.c_uint64),
                ("args", ctypes.c_uint64 * 6), ("ret", ctypes.c_int64)]
libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
TRACEME, CONT, SYSCALL, SETOPTIONS, GETINFO = 0, 7, 24, 0x4200, 0x420e
def read_cstr(pid, addr, n=512):
    try:
        fd = os.open("/proc/%d/mem" % pid, os.O_RDONLY)
        try: data = os.pread(fd, n, addr)
        finally: os.close(fd)
        return data.split(bytes([0]), 1)[0].decode("utf8", "replace")
    except OSError:
        return ""
def rel(p):
    if not os.path.isabs(p): p = os.path.join(str(WORK), p)
    try: return str(Path(p).resolve().relative_to(WORK.resolve()))
    except Exception: return p
def relevant_path(p):
    r = rel(p)
    return not r.startswith("/") and ("blood-tmp" in r or r.endswith((".json", ".fifo")))
def event_of(pid, info):
    name = NAMES.get(int(info.nr))
    if not name: return None
    a = info.args
    if name in ("write", "pwrite", "writev", "ftruncate", "flock", "fsync", "fchmod", "fchown"):
        try: path = os.readlink("/proc/%d/fd/%d" % (pid, int(a[0])))
        except OSError: return None
        if not relevant_path(path): return None
        return {"name": name, "path": rel(path)}
    if name == "openat":
        path = read_cstr(pid, int(a[1]))
        if not path or not relevant_path(path): return None
        return {"name": name, "path": rel(path), "flags": int(a[2]), "mode": int(a[3]) & 0o7777}
    if name in ("rename", "renameat", "renameat2"):
        if name == "rename": x, y = read_cstr(pid, int(a[0])), read_cstr(pid, int(a[1]))
        else: x, y = read_cstr(pid, int(a[1])), read_cstr(pid, int(a[3]))
        if not (x or y) or not (relevant_path(x) or relevant_path(y)): return None
        return {"name": name, "path": rel(x) + " -> " + rel(y)}
    return None
def run_trace(args, kill_at=None):
    def pre():
        if libc.ptrace(TRACEME, 0, None, None) != 0: os._exit(126)
    p = subprocess.Popen([RUN, *args], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre, start_new_session=True)
    os.waitpid(p.pid, 0)
    libc.ptrace(SETOPTIONS, p.pid, None, ctypes.c_void_p(1))
    events = []
    killed = False
    rel_n = 0
    prev_rel = -1
    deadline = time.time() + 20
    while time.time() < deadline:
        if libc.ptrace(SYSCALL, p.pid, None, None) != 0: break
        wpid, st = os.waitpid(p.pid, 0)
        if os.WIFEXITED(st) or os.WIFSIGNALED(st): break
        if os.WIFSTOPPED(st):
            info = SyscallInfo()
            n = libc.ptrace(GETINFO, p.pid, ctypes.c_void_p(ctypes.sizeof(info)), ctypes.byref(info))
            if n < 0: continue
            if info.op == 1:
                ev = event_of(p.pid, info)
                if ev is not None:
                    if kill_at is None: events.append(ev)
                    prev_rel = rel_n
                    rel_n += 1
                else:
                    prev_rel = -1
            elif info.op == 2:
                if kill_at is not None and prev_rel == kill_at:
                    os.kill(p.pid, signal.SIGKILL)
                    libc.ptrace(CONT, p.pid, None, None)
                    try: os.waitpid(p.pid, 0)
                    except ChildProcessError: pass
                    killed = True
                    break
                prev_rel = -1
    if not killed:
        try: os.kill(p.pid, signal.SIGKILL)
        except OSError: pass
        try: libc.ptrace(CONT, p.pid, None, None)
        except Exception: pass
        try: os.waitpid(p.pid, 0)
        except (ChildProcessError, OSError): pass
    try: p.stdout.read(); p.stderr.read()
    except Exception: pass
    p.stdout.close(); p.stderr.close()
    return killed, events
def meta(path):
    st = os.stat(path)
    return (st.st_uid, st.st_gid, format(st.st_mode & 0o7777, "o"), st.st_nlink)
def sweep(label, target, links, old_obj, d):
    res = []
    old_text = json.dumps(old_obj)
    expected = {"host": "new", "port": 3000, "username": "", "password": "", "https": False}
    target.write_text(old_text)
    for x in links: os.chmod(x, 0o664)
    for x in list(d.iterdir()):
        if x.name not in [y.name for y in links] + [target.name]: x.unlink()
    killed, events = run_trace(["--config", str(target), "--host", "new", "config", "save"])
    target.write_text(old_text); os.chmod(target, 0o664)
    for x in list(d.iterdir()):
        if "blood-tmp" in x.name: x.unlink()
    before = meta(target)
    link_names = [y.name for y in links]
    for idx in range(len(events)):
        target.write_text(old_text); os.chmod(target, 0o664)
        for x in list(d.iterdir()):
            if "blood-tmp" in x.name: x.unlink()
        k, _ = run_trace(["--config", str(target), "--host", "new", "config", "save"], kill_at=idx)
        content = target.read_text()
        why = []
        if not k: why.append("not killed")
        try:
            val = json.loads(content)
            if val not in (old_obj, expected): why.append("wrong json")
        except ValueError:
            why.append("invalid json")
        if meta(target) != before: why.append("meta")
        for l in links:
            if l.read_text() != content: why.append("link differs")
        extra = sorted(x.name for x in d.iterdir() if x.name not in link_names)
        if extra: why.append("extra=" + ",".join(extra))
        res.append({"i": idx, "name": events[idx]["name"], "path": events[idx]["path"], "why": ",".join(why)})
    return res
out = {}
d = WORK / "hsmall"; d.mkdir()
a = d / "hard1.json"; b = d / "hard2.json"
a.write_text(json.dumps({"old": True})); os.link(a, b)
out["hard_grow"] = sweep("hard_grow", a, [a, b], {"old": True}, d)
d = WORK / "hbig"; d.mkdir()
a = d / "hard1.json"; b = d / "hard2.json"
big = {"old": "x" * 500}
a.write_text(json.dumps(big)); os.link(a, b)
out["hard_shrink"] = sweep("hard_shrink", a, [a, b], big, d)
for tag, old_obj in (("folder_grow", {"old": True}), ("folder_shrink", {"old": "y" * 500})):
    d = WORK / tag; d.mkdir()
    a = d / "cfg.json"
    a.write_text(json.dumps(old_obj)); os.chmod(a, 0o640)
    os.chmod(d, 0o555)
    try:
        out[tag] = sweep(tag, a, [a], old_obj, d)
    finally:
        os.chmod(d, 0o755)
Path("kill-sweep.json").write_text(json.dumps(out, indent=2, sort_keys=True))
"""
if sys.platform.startswith("linux"):
    CASES.append(("config save in place never leaves half a config when killed at any step", [
        ("write", "kill-sweep.py", KILL_SWEEP_SRC.replace("__RUN__", repr(str(RUN)))),
        ("sh", shlex.quote(sys.executable) + " kill-sweep.py"),
    ]))
def kill_sweep_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/kill-sweep.json"])
        br = json.loads(bf["<WORK>/kill-sweep.json"])
    except (KeyError, ValueError, TypeError):
        return False
    for key in ("hard_grow", "hard_shrink", "folder_grow", "folder_shrink"):
        rows = br.get(key)
        if not rows or len(rows) < 3: return False
        if any(r.get("why") for r in rows): return False
        names = {r.get("name") for r in rows}
        if "write" not in names: return False
        if key.endswith("shrink") and "ftruncate" not in names: return False
        if not pr.get(key): return False
    return True

SIGTERM_SWEEP_SRC = r"""import ctypes, json, os, signal, subprocess, sys, time
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
ARCH = os.uname().machine
if ARCH == "x86_64":
    NR = {"write": 1, "pwrite": 18, "writev": 20, "ftruncate": 77, "flock": 73, "fsync": 74, "openat": 257}
elif ARCH in ("aarch64", "arm64"):
    NR = {"write": 64, "pwrite": 68, "writev": 66, "ftruncate": 46, "flock": 32, "fsync": 82, "openat": 56}
else:
    NR = {}
NAMES = {v: k for k, v in NR.items()}
class SyscallInfo(ctypes.Structure):
    _fields_ = [("op", ctypes.c_uint8), ("pad", ctypes.c_uint8 * 3), ("arch", ctypes.c_uint32),
                ("ip", ctypes.c_uint64), ("sp", ctypes.c_uint64), ("nr", ctypes.c_uint64),
                ("args", ctypes.c_uint64 * 6), ("ret", ctypes.c_int64)]
libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
TRACEME, DETACH, SYSCALL, SETOPTIONS, GETINFO = 0, 17, 24, 0x4200, 0x420e
def read_cstr(pid, addr, n=512):
    try:
        fd = os.open("/proc/%d/mem" % pid, os.O_RDONLY)
        try: data = os.pread(fd, n, addr)
        finally: os.close(fd)
        return data.split(bytes([0]), 1)[0].decode("utf8", "replace")
    except OSError:
        return ""
def rel(p):
    if not os.path.isabs(p): p = os.path.join(str(WORK), p)
    try: return str(Path(p).resolve().relative_to(WORK.resolve()))
    except Exception: return p
def relevant_path(p):
    r = rel(p)
    return not r.startswith("/") and r.endswith(".json")
def event_of(pid, info):
    name = NAMES.get(int(info.nr))
    if not name: return None
    a = info.args
    if name in ("write", "pwrite", "writev", "ftruncate", "flock", "fsync"):
        try: path = os.readlink("/proc/%d/fd/%d" % (pid, int(a[0])))
        except OSError: return None
        if not relevant_path(path): return None
        return {"name": name, "path": rel(path)}
    if name == "openat":
        path = read_cstr(pid, int(a[1]))
        if not path or not relevant_path(path): return None
        return {"name": name, "path": rel(path), "flags": int(a[2]), "mode": int(a[3]) & 0o7777}
    return None
def wait_dead(pid, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            wpid, st = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            return None, True
        if wpid == pid:
            if os.WIFSIGNALED(st): return -os.WTERMSIG(st), False
            if os.WIFEXITED(st): return os.WEXITSTATUS(st), False
        time.sleep(0.002)
    return None, True
def run_trace(args, sig=None, at=None):
    def pre():
        if libc.ptrace(TRACEME, 0, None, None) != 0: os._exit(126)
    p = subprocess.Popen([RUN, *args], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre, start_new_session=True)
    os.waitpid(p.pid, 0)
    libc.ptrace(SETOPTIONS, p.pid, None, ctypes.c_void_p(1))
    events = []
    fired = False
    rc = None
    rel_n = 0
    prev_rel = -1
    deadline = time.time() + 20
    while time.time() < deadline:
        if libc.ptrace(SYSCALL, p.pid, None, None) != 0: break
        wpid, st = os.waitpid(p.pid, 0)
        if os.WIFEXITED(st):
            rc = os.WEXITSTATUS(st); break
        if os.WIFSIGNALED(st):
            rc = -os.WTERMSIG(st); break
        if os.WIFSTOPPED(st):
            info = SyscallInfo()
            n = libc.ptrace(GETINFO, p.pid, ctypes.c_void_p(ctypes.sizeof(info)), ctypes.byref(info))
            if n < 0: continue
            if info.op == 1:
                ev = event_of(p.pid, info)
                if ev is not None:
                    if at is None: events.append(ev)
                    prev_rel = rel_n
                    rel_n += 1
                else:
                    prev_rel = -1
            elif info.op == 2:
                if at is not None and prev_rel == at:
                    libc.ptrace(DETACH, p.pid, None, ctypes.c_void_p(int(sig)))
                    rc, timed = wait_dead(p.pid, 10)
                    if timed:
                        try: os.kill(p.pid, signal.SIGKILL)
                        except OSError: pass
                        try: os.waitpid(p.pid, 0)
                        except (ChildProcessError, OSError): pass
                        rc = "timeout"
                    fired = True
                    break
                prev_rel = -1
    if not fired and rc is None:
        try: os.kill(p.pid, signal.SIGKILL)
        except OSError: pass
        try: libc.ptrace(SYSCALL, p.pid, None, None)
        except Exception: pass
        try: os.waitpid(p.pid, 0)
        except (ChildProcessError, OSError): pass
    for stream in (p.stdout, p.stderr):
        try: stream.close()
        except Exception: pass
    return fired, events, rc
def meta(path):
    st = os.stat(path)
    return (st.st_uid, st.st_gid, format(st.st_mode & 0o7777, "o"), st.st_nlink, st.st_ino)
def reset(target, old_text, mode, hard):
    target.write_text(old_text)
    os.chmod(target, mode)
    for h in hard:
        if h.read_text() != old_text: h.write_text(old_text)
        os.chmod(h, mode)
def sweep(label, args, target, old_text, mode, d, expected_names, hard=(), symlinks=()):
    old_obj = json.loads(old_text)
    expected = {"host": "new", "port": 3000, "username": "", "password": "", "https": False}
    reset(target, old_text, mode, hard)
    _, events, _ = run_trace(args)
    reset(target, old_text, mode, hard)
    before = meta(target)
    rows = []
    for idx in range(len(events)):
        reset(target, old_text, mode, hard)
        fired, _, rc = run_trace(args, sig=signal.SIGTERM, at=idx)
        content = target.read_text()
        why = []
        if not fired: why.append("not fired")
        if rc != -15: why.append("rc=" + repr(rc))
        try:
            val = json.loads(content)
            if val not in (old_obj, expected): why.append("wrong json")
        except ValueError:
            why.append("invalid json")
        if meta(target) != before: why.append("meta")
        for h in hard:
            if h.read_text() != content: why.append("link differs")
        for name, to in symlinks:
            link = d / name
            if not link.is_symlink() or os.readlink(link) != to: why.append("symlink changed")
        extra = sorted(x.name for x in d.iterdir() if x.name not in expected_names)
        if extra: why.append("extra=" + ",".join(extra))
        rows.append({"i": idx, "name": events[idx]["name"], "path": events[idx]["path"], "rc": rc, "why": ",".join(why)})
    return rows
out = {}
NEW = {"old": True}
BIG = {"old": "y" * 500}
d = WORK / "plain_grow"; d.mkdir()
t = d / "cfg.json"; t.write_text(json.dumps(NEW)); os.chmod(t, 0o664)
out["plain_grow"] = sweep("plain_grow", ["--config", str(t), "--host", "new", "config", "save"], t, json.dumps(NEW), 0o664, d, ["cfg.json"])
d = WORK / "plain_shrink"; d.mkdir()
t = d / "cfg.json"; t.write_text(json.dumps(BIG)); os.chmod(t, 0o664)
out["plain_shrink"] = sweep("plain_shrink", ["--config", str(t), "--host", "new", "config", "save"], t, json.dumps(BIG), 0o664, d, ["cfg.json"])
for tag, old_obj in (("direct", NEW), ("chain", BIG)):
    d = WORK / tag; d.mkdir()
    real = d / "real.json"; real.write_text(json.dumps(old_obj)); os.chmod(real, 0o664)
    if tag == "direct":
        os.symlink("real.json", d / "link.json")
        names = ["real.json", "link.json"]; links = [("link.json", "real.json")]
    else:
        os.symlink("real.json", d / "link2.json"); os.symlink("link2.json", d / "link1.json")
        names = ["real.json", "link1.json", "link2.json"]; links = [("link1.json", "link2.json"), ("link2.json", "real.json")]
    out[tag] = sweep(tag, ["--config", str(d / names[-1] if tag == "direct" else d / "link1.json"), "--host", "new", "config", "save"], real, json.dumps(old_obj), 0o664, d, names, symlinks=links)
d = WORK / "hard"; d.mkdir()
a = d / "hard1.json"; b = d / "hard2.json"
a.write_text(json.dumps(NEW)); os.link(a, b); os.chmod(a, 0o664)
out["hard"] = sweep("hard", ["--config", str(a), "--host", "new", "config", "save"], a, json.dumps(NEW), 0o664, d, ["hard1.json", "hard2.json"], hard=[b])
d = WORK / "folder"; d.mkdir()
a = d / "cfg.json"; a.write_text(json.dumps(NEW)); os.chmod(a, 0o640)
os.chmod(d, 0o555)
try:
    out["folder"] = sweep("folder", ["--config", str(a), "--host", "new", "config", "save"], a, json.dumps(NEW), 0o640, d, ["cfg.json"])
finally:
    os.chmod(d, 0o755)
blocked = {}
bd = WORK / "blocked"; bd.mkdir()
bt = bd / "cfg.json"
def pre_blocked():
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
    os.kill(os.getpid(), signal.SIGTERM)
bt.write_text(json.dumps(NEW)); os.chmod(bt, 0o664)
p = subprocess.run([RUN, "--config", str(bt), "--host", "new", "config", "save"], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre_blocked, timeout=10)
blocked = {"rc": p.returncode, "content_ok": json.loads(bt.read_text()) == {"host": "new", "port": 3000, "username": "", "password": "", "https": False}}
Path("sigterm-sweep.json").write_text(json.dumps({"sweeps": out, "blocked": blocked}, indent=2, sort_keys=True))
"""
if sys.platform.startswith("linux"):
    CASES.append(("config save dies by SIGTERM at every step leaving the old or new config", [
        ("write", "sigterm-sweep.py", SIGTERM_SWEEP_SRC.replace("__RUN__", repr(str(RUN)))),
        ("sh", shlex.quote(sys.executable) + " sigterm-sweep.py"),
    ]))
def sigterm_sweep_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/sigterm-sweep.json"])
        br = json.loads(bf["<WORK>/sigterm-sweep.json"])
    except (KeyError, ValueError, TypeError):
        return False
    for k in ("plain_grow", "plain_shrink", "direct", "chain", "hard", "folder"):
        rows = br.get("sweeps", {}).get(k)
        if not rows or len(rows) < 3: return False
        if any(r.get("why") for r in rows): return False
        names = {r.get("name") for r in rows}
        if "write" not in names: return False
        if k.endswith("shrink") and "ftruncate" not in names: return False
        if not pr.get("sweeps", {}).get(k): return False
    for side in (pr, br):
        if side.get("blocked", {}).get("rc") != 0 or not side.get("blocked", {}).get("content_ok"):
            return False
    return True

ATOMIC_SAVE_SRC = r"""import ctypes, json, os, resource, signal, subprocess, sys
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
EXPECTED = {"host": "new", "port": 3000, "username": "", "password": "", "https": False}

def save(args, pre=None, timeout=10):
    env = dict(os.environ)
    p = subprocess.run([RUN, *args], cwd=WORK, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre, timeout=timeout)
    return p.returncode, p.stdout, p.stderr

def valid_config(path):
    try:
        return json.loads(Path(path).read_text()) == EXPECTED
    except Exception:
        return False

def reset_dir(name):
    d = WORK / name
    if d.exists():
        for x in d.iterdir():
            if x.is_symlink() or x.is_file(): x.unlink()
        d.rmdir()
    d.mkdir()
    return d

res = {}
# Direct link
d = reset_dir("direct")
(d / "real.json").write_text('{"old": "direct"}')
os.symlink("real.json", d / "link.json")
before = os.stat(d / "real.json").st_ino
save(["--config", str(d / "link.json"), "--host", "new", "config", "save"])
after = os.stat(d / "real.json").st_ino
res["direct"] = {"link_stays": (d / "link.json").is_symlink() and os.readlink(d / "link.json") == "real.json",
                 "content_ok": valid_config(d / "real.json"), "inode_changed": before != after}

# Chain
d = reset_dir("chain")
(d / "real.json").write_text('{"old": "chain"}')
os.symlink("real.json", d / "link2.json")
os.symlink("link2.json", d / "link1.json")
before = os.stat(d / "real.json").st_ino
save(["--config", str(d / "link1.json"), "--host", "new", "config", "save"])
after = os.stat(d / "real.json").st_ino
res["chain"] = {"links_stay": (d / "link1.json").is_symlink() and os.readlink(d / "link1.json") == "link2.json"
                and (d / "link2.json").is_symlink() and os.readlink(d / "link2.json") == "real.json",
                "content_ok": valid_config(d / "real.json"), "inode_changed": before != after}

# Folder refuses new files
d = reset_dir("readonly_dir")
(d / "real.json").write_text('{"old": "ro"}')
os.chmod(d, 0o555)
try:
    rc, out, err = save(["--config", str(d / "real.json"), "--host", "new", "config", "save"])
    res["readonly_dir"] = {"content_ok": valid_config(d / "real.json")}
finally:
    os.chmod(d, 0o755)

# Disk full
d = reset_dir("disk_full")
(d / "real.json").write_text('{"old": "full"}')
os.symlink("real.json", d / "link.json")
def limit():
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
rc, out, err = save(["--config", str(d / "link.json"), "--host", "new", "config", "save"], pre=limit)
res["disk_full"] = {"original_kept": (d / "real.json").read_text() == '{"old": "full"}',
                    "rc_nonzero": rc != 0, "content_ok": valid_config(d / "real.json")}

# SIGKILL in the middle of writing
d = reset_dir("sigkill")
(d / "real.json").write_text('{"old": "kill"}')
os.symlink("real.json", d / "link.json")

class SyscallInfo(ctypes.Structure):
    _fields_ = [("op", ctypes.c_uint8), ("pad", ctypes.c_uint8 * 3), ("arch", ctypes.c_uint32),
                ("ip", ctypes.c_uint64), ("sp", ctypes.c_uint64), ("nr", ctypes.c_uint64),
                ("args", ctypes.c_uint64 * 6), ("ret", ctypes.c_int64)]

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
TRACEME, CONT, SYSCALL, SETOPTIONS, GETINFO = 0, 7, 24, 0x4200, 0x420e
def save_killed(args):
    def pre():
        if libc.ptrace(TRACEME, 0, None, None) != 0:
            os._exit(126)
    p = subprocess.Popen([RUN, *args], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, preexec_fn=pre, start_new_session=True)
    os.waitpid(p.pid, 0)
    libc.ptrace(SETOPTIONS, p.pid, None, ctypes.c_void_p(1))
    killed = False
    import time
    deadline = time.time() + 20
    while time.time() < deadline:
        if libc.ptrace(SYSCALL, p.pid, None, None) != 0:
            break
        wpid, st = os.waitpid(p.pid, 0)
        if os.WIFEXITED(st) or os.WIFSIGNALED(st):
            break
        if os.WIFSTOPPED(st):
            info = SyscallInfo()
            n = libc.ptrace(GETINFO, p.pid, ctypes.c_void_p(ctypes.sizeof(info)), ctypes.byref(info))
            if n >= 0 and info.op == 1 and info.nr in (1, 64):
                fd = int(info.args[0])
                try: link = os.readlink("/proc/%d/fd/%d" % (p.pid, fd))
                except OSError: link = ""
                if str(d) in link:
                    os.kill(p.pid, signal.SIGKILL)
                    libc.ptrace(CONT, p.pid, None, None)
                    killed = True
                    break
    if not killed:
        try: os.kill(p.pid, signal.SIGKILL)
        except OSError: pass
        libc.ptrace(CONT, p.pid, None, None)
    try: os.waitpid(p.pid, 0)
    except ChildProcessError: pass
    try: p.stdout.read(); p.stderr.read()
    except Exception: pass
    p.stdout.close(); p.stderr.close()
    return killed

killed = save_killed(["--config", str(d / "link.json"), "--host", "new", "config", "save"])
try: killed_parsed = json.loads((d / "real.json").read_text())
except ValueError: killed_parsed = None
old_or_new = killed_parsed in ({"old": "kill"}, EXPECTED)
for x in list(d.iterdir()):
    if x.name not in ("real.json", "link.json") and x.is_file(): x.unlink()
res["sigkill"] = {"old_or_new": old_or_new, "killed": killed}
Path("atomic.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
if sys.platform.startswith("linux"):
    CASES.append(("config save keeps the original when a save is interrupted or out of space", [
        ("write", "atomic-save.py", ATOMIC_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
        ("sh", shlex.quote(sys.executable) + " atomic-save.py"),
    ]))

def atomic_save_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/atomic.json"])
        br = json.loads(bf["<WORK>/atomic.json"])
    except (KeyError, ValueError, TypeError):
        return False
    d, c, f, k, ro = br["direct"], br["chain"], br["disk_full"], br["sigkill"], br["readonly_dir"]
    if not (d["link_stays"] and d["content_ok"] and not d["inode_changed"]): return False
    if not (c["links_stay"] and c["content_ok"] and not c["inode_changed"]): return False
    if not (f["original_kept"] and f["rc_nonzero"] and not f["content_ok"]): return False
    if not (k["old_or_new"] and k["killed"]): return False
    if not ro["content_ok"]: return False
    pd, pc, pfull, pk, pro = pr["direct"], pr["chain"], pr["disk_full"], pr["sigkill"], pr["readonly_dir"]
    if not (pd["link_stays"] and pd["content_ok"] and not pd["inode_changed"]): return False
    if not (pc["links_stay"] and pc["content_ok"] and not pc["inode_changed"]): return False
    if not (not pfull["original_kept"] and pfull["rc_nonzero"]): return False
    if not (not pk["old_or_new"] and pk["killed"]): return False
    if not pro["content_ok"]: return False
    return True

ACL_SAVE_SRC = r"""import json, os, struct, subprocess, sys
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
def save(args):
    p = subprocess.run([RUN, *args], cwd=WORK, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    return p.returncode
def acl(entries):
    b = struct.pack("<I", 2)
    for t, perm, i in entries: b += struct.pack("<HHI", t, perm, i)
    return b
def attrs(path):
    out = {}
    try: names = sorted(os.listxattr(path))
    except OSError as e: return {"error": str(e)}
    for n in names:
        try: out[n] = os.getxattr(path, n).hex()
        except OSError as e: out[n] = "error: " + str(e)
    return out
res = {}
d = WORK / "acl"; d.mkdir()
shared = d / "shared.json"
plain = d / "plain.json"
shared.write_text('{"old": "shared"}'); os.chmod(shared, 0o640)
plain.write_text('{"old": "plain"}'); os.chmod(plain, 0o640)
try:
    os.setxattr(shared, "system.posix_acl_access", acl([(1,6,0xffffffff),(2,6,65534),(4,4,0xffffffff),(16,6,0xffffffff),(32,0,0xffffffff)]))
    os.setxattr(shared, "user.note", b"keep me")
    os.setxattr(d, "system.posix_acl_default", acl([(1,7,0xffffffff),(2,4,65534),(4,4,0xffffffff),(16,4,0xffffffff),(32,0,0xffffffff)]))
except OSError as e:
    res["skipped"] = str(e)
else:
    before_shared = attrs(shared)
    before_plain = attrs(plain)
    st0 = os.stat(shared)
    res["shared_rc"] = save(["--config", str(shared), "--host", "new", "config", "save"])
    res["plain_rc"] = save(["--config", str(plain), "--host", "new", "config", "save"])
    st = os.stat(shared)
    res["shared_attrs_same"] = attrs(shared) == before_shared
    res["shared_attrs"] = attrs(shared)
    res["shared_acl_has_nobody"] = "system.posix_acl_access" in attrs(shared)
    res["plain_attrs_same"] = attrs(plain) == before_plain
    res["plain_attrs"] = attrs(plain)
    res["shared_mode"] = format(st.st_mode & 0o7777, "o")
    res["plain_mode"] = format(os.stat(plain).st_mode & 0o7777, "o")
    res["same_inode"] = st.st_ino == st0.st_ino
    expected = {"host": "new", "port": 3000, "username": "", "password": "", "https": False}
    res["content_ok"] = json.loads(shared.read_text()) == expected and json.loads(plain.read_text()) == expected
Path("acl-save.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
CASES.append(("config save keeps ACLs and attributes and ignores a default folder ACL", [
    ("write", "acl-save.py", ACL_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " acl-save.py"),
]))

FAULT_SAVE_SRC = r"""import json, os, re, shutil, signal, subprocess, sys
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
EXPECTED = {"host": "new", "port": 3000, "username": "", "password": "", "https": False}
if not sys.platform.startswith("linux") or not shutil.which("strace"):
    Path("fault-save.json").write_text(json.dumps({"skipped": "no strace on Linux"}))
    raise SystemExit(0)
def canon(path):
    p = Path(path)
    if not p.is_absolute(): p = WORK / p
    try: return str(p.resolve())
    except OSError: return str(p)
def trace(args, syscalls):
    p = subprocess.run(["strace", "-f", "-y", "-e", "trace=" + syscalls, RUN, *args], cwd=WORK, env=dict(os.environ),
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
    return p.stderr.decode("utf8", "replace").splitlines()
def find_when(lines, target):
    want = canon(target)
    counts = {}
    hits = []
    for line in lines:
        m = re.search(r'(?:^|\] )([a-z0-9_]+)\(', line)
        if not m: continue
        name = m.group(1)
        if name not in ("newfstatat", "stat", "write"): continue
        call = line[m.start(1):]
        counts[name] = counts.get(name, 0) + 1
        if name in ("newfstatat", "stat"):
            if name == "newfstatat":
                m2 = re.match(r'newfstatat\(AT_FDCWD(?:<[^>]*>)?, "([^"]*)"', call)
                if not m2: continue
                if "AT_SYMLINK_NOFOLLOW" in call.split(" = ", 1)[0]: continue
            else:
                m2 = re.match(r'stat\("([^"]*)"', call)
                if not m2: continue
            if canon(m2.group(1)) == want: hits.append((name, counts[name]))
        else:
            m2 = re.match(r'write\((\d+)(?:<([^>]*)>)?', call)
            if not m2: continue
            path = m2.group(2) or ""
            if path and canon(path) == want: hits.append((name, counts[name]))
    if not hits: return None
    return hits[-1] if any(h[0] != "write" for h in hits) else hits[0]
def inject(args, syscall, when):
    p = subprocess.run(["strace", "-f", "-y", "-e", "trace=" + syscall, "-e",
                        "inject=%s:error=EIO:when=%d" % (syscall, when), RUN, *args], cwd=WORK,
                       env=dict(os.environ), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
    return p.returncode
def scenario(name, syscall, old_text):
    d = WORK / name; d.mkdir()
    target = d / "hl.json"; other = d / "hl2.json"
    target.write_text(old_text); os.chmod(target, 0o664); os.link(target, other)
    st0 = os.stat(target)
    args = ["--config", str(target), "--host", "new", "config", "save"]
    traced = "newfstatat,stat" if syscall == "newfstatat" else syscall
    hit = find_when(trace(args, traced), target)
    target.write_text(old_text); os.chmod(target, 0o664)
    if hit is None:
        return {"skipped": "syscall not seen"}
    rc = inject(args, hit[0], hit[1])
    st = os.stat(target)
    text = target.read_text()
    try: new_ok = json.loads(text) == EXPECTED
    except ValueError: new_ok = False
    return {"rc": rc, "injected": hit[1], "syscall": hit[0], "before_len": len(old_text.encode()), "after_len": len(text.encode()),
            "content_same": text == old_text, "content_ok_new": new_ok,
            "same_inode": st.st_ino == st0.st_ino, "nlink": st.st_nlink,
            "mode": format(st.st_mode & 0o7777, "o"), "uid": st.st_uid, "gid": st.st_gid,
            "links_same": other.read_text() == text}
OLD = json.dumps({"old": "x" * 60})
res = {"stat": scenario("stat", "newfstatat", json.dumps({"old": True})),
       "write": scenario("write", "write", OLD),
       "empty": scenario("empty", "write", "")}
Path("fault-save.json").write_text(json.dumps(res, indent=2, sort_keys=True))
"""
if sys.platform.startswith("linux"):
    CASES.append(("config save keeps the file when a stat or the main write fails with EIO", [
        ("write", "fault-save.py", FAULT_SAVE_SRC.replace("__RUN__", repr(str(RUN)))),
        ("sh", shlex.quote(sys.executable) + " fault-save.py"),
    ]))
def fault_save_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf["<WORK>/fault-save.json"])
        br = json.loads(bf["<WORK>/fault-save.json"])
    except (KeyError, ValueError, TypeError):
        return False
    if br.get("skipped") or pr.get("skipped"):
        return br.get("skipped") == pr.get("skipped")
    for side in (pr, br):
        st, wr, em = side.get("stat"), side.get("write"), side.get("empty")
        if not st or st.get("skipped") or not wr or wr.get("skipped") or not em or em.get("skipped"): return False
        if st.get("rc") == 0 or not st.get("content_same") or not st.get("links_same"): return False
        if st.get("after_len") != st.get("before_len"): return False
        if not st.get("same_inode") or st.get("nlink") != 2 or st.get("mode") != "664": return False
        for w in (wr, em):
            if w.get("rc") == 0 or not w.get("links_same"): return False
            if not w.get("same_inode") or w.get("nlink") != 2 or w.get("mode") != "664": return False
    for key in ("write", "empty"):
        b = br[key]
        if not b.get("content_same") or b.get("after_len") != b.get("before_len"): return False
    if br["empty"].get("after_len") != 0: return False
    return True

def nonutf8_host(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or [x[0] for x in pl] != [x[0] for x in bl]: return False
    if pf.get("<WORK>/hits.txt") != "[]" or bf.get("<WORK>/hits.txt") != "[]": return False
    for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
        if pcode != 1 or bcode != 1: return False
        if "s3cr3t" in pout + perr + bout + berr: return False
        if "--json" in args:
            if perr != "" or berr != "": return False
            try:
                pj, bj = json.loads(pout), json.loads(bout)
            except ValueError: return False
            if set(pj) != {"error"} or set(bj) != {"error"}: return False
            if "is not a valid IDNA label" not in pj["error"]: return False
            if "invalid URL: invalid host name" not in bj["error"]: return False
        else:
            if pout != "" or bout != "": return False
            if "is not a valid IDNA label" not in perr: return False
            if "invalid URL: invalid host name" not in berr: return False
    return True

CASES.append(("non-UTF-8 host never falls back to the default server", [RESET, PLAIN,
    ("env", {"AGH_HOST": "localhost\udcff", "AGH_PORT": str(PORT), "AGH_USERNAME": "admin", "AGH_PASSWORD": "s3cr3t"}),
    ["config", "test"], ["--json", "config", "test"], ["server", "status"], ["--json", "server", "status"],
    fetch("hits.txt")]))

def nonutf8_port(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf or pf.get("<WORK>/hits.txt") != "[]": return False
    for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
        if pcode != 1 or bcode != 1 or pout != "" or bout != "": return False
        if "CRASH ValueError: invalid literal for int() with base 10: '30" not in perr: return False
        if "CRASH ValueError: invalid literal for int() with base 10: '30" not in berr: return False
        if perr == berr: return False
    return True

CASES.append(("non-UTF-8 port is not absent", [RESET, PLAIN,
    ("env", {"AGH_HOST": "127.0.0.1", "AGH_PORT": "30\udcff"}),
    ["config", "show"], ["--json", "--config", "nope.json", "config", "show"],
    fetch("hits.txt")]))

def nonlatin_password(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf or pf.get("<WORK>/hits.txt") != "[]": return False
    for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
        if pcode != 1 or bcode != 1: return False
        if "secr3t" in pout + perr + bout + berr: return False
        if "--json" in args:
            # Python crashes with a traceback; Blood reports the error in the JSON envelope.
            if pout != "" or berr != "": return False
            if "CRASH UnicodeEncodeError: 'latin-1' codec can't encode" not in perr: return False
            try: bj = json.loads(bout)
            except ValueError: return False
            if set(bj) != {"error"} or "basic auth username or password is not latin-1" not in bj["error"]: return False
        else:
            if pout != "" or bout != "": return False
            if "CRASH UnicodeEncodeError: 'latin-1' codec can't encode" not in perr: return False
            if "basic auth username or password is not latin-1" not in berr: return False
    return True

CASES.append(("non-Latin-1 password in the environment", [RESET, PLAIN,
    ("env", {"AGH_HOST": "127.0.0.1", "AGH_PORT": str(PORT), "AGH_USERNAME": "u", "AGH_PASSWORD": "secr3t\udcff"}),
    ["server", "status"], ["--json", "server", "status"],
    fetch("hits.txt")]))

HTTPS_CRED_SRC = r'''import json, socket, subprocess, sys, threading, time
from pathlib import Path
ls = socket.socket()
ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
ls.bind(("127.0.0.1", 0))
ls.listen(5)
port = ls.getsockname()[1]
def serve():
    while True:
        try: c, a = ls.accept()
        except OSError: return
        threading.Thread(target=lambda c=c: (time.sleep(13), c.close()), daemon=True).start()
threading.Thread(target=serve, daemon=True).start()
p = subprocess.run([__RUN__, "--https", "--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(port), "server", "status"], capture_output=True, timeout=20)
ls.close()
res = {"rc": p.returncode, "out": p.stdout.decode("utf8", "replace").replace(str(port), "<PORT>"), "err": p.stderr.decode("utf8", "replace").replace(str(port), "<PORT>")}
Path("https-cred.json").write_text(json.dumps(res, indent=2, sort_keys=True))
'''
CASES.append(("credentials in --host stay out of outputs and errors", [
    RESET, PLAIN,
    *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(PORT), "config", "show"),
    *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(PORT), "config", "test"),
    fetch("hits-cred.txt"),
    *both("--host", "aghuser:SECRETPW@bad host", "--port", str(PORT), "server", "status"),
    *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", "99999", "server", "status"),
    *both("--host", "aghuser:SECRETPW@", "--port", str(PORT), "server", "status"),
    mode(respond="status401"), *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(PORT), "server", "status"),
    mode(respond="status500"), *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(PORT), "server", "status"),
    RESET, *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", "1", "server", "status"),
    mode(raw="close"), *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(PORT), "server", "status"),
    mode(raw="garbage"), *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(PORT), "server", "status"),
    mode(raw="reset"), *both("--host", "aghuser:SECRETPW@127.0.0.1", "--port", str(PORT), "server", "status"),
    RESET, PLAIN,
    ("write", "https_cred.py", HTTPS_CRED_SRC.replace("__RUN__", repr(str(RUN)))),
    ("sh", shlex.quote(sys.executable) + " https_cred.py"),
]))

def credentials_hidden(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf: return False
    try:
        got = json.loads(pf.get("<WORK>/hits-cred.txt", "[]"))
    except ValueError:
        return False
    wanted = "Basic " + base64.b64encode(b"aghuser:SECRETPW").decode()
    if not got or any(h.get("auth") != wanted for h in got): return False
    if len(pl) != len(bl) or [x[0] for x in pl] != [x[0] for x in bl]: return False
    def strip(s): return s.replace("aghuser:SECRETPW@", "")
    def error_text(args, out, err):
        if "--json" in args:
            try: return json.loads(out)["error"]
            except (ValueError, KeyError, TypeError): return None
        return err[:-1] if err.endswith("\n") else None
    for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
        if "SECRETPW" in bout + berr or "aghuser" in bout + berr: return False
        if pcode != bcode: return False
        if (strip(pout), strip(perr)) == (bout, berr): continue
        if pcode != 1: return False
        pmsg = error_text(args, pout, perr); bmsg = error_text(args, bout, berr)
        if pmsg is None or bmsg is None: return False
        plain = strip(pmsg)
        if "Cannot connect to AdGuardHome at http://127.0.0.1:" in plain and plain.count("\nError: ") == 1:
            prefix, detail = plain.split("\nError: ", 1)
            bprefix, bdetail = bmsg.split("\nError: ", 1) if "\nError: " in bmsg else ("", "")
            if bprefix == prefix and bdetail != "" and detail != bdetail: continue
        return False
    return True

def usage_hint(python, blood):
    """Click suggests the shortest help option (-h here); Blood's kit always says --help in its usage hint."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    for (args, pcode, pout, perr), (_, bcode, bout, berr) in zip(pl, bl):
        if pcode != bcode or pout != bout: return False
        if perr == berr: continue
        if "-h' for help." not in perr or "--help' for help." not in berr: return False
        if perr.replace("-h' for help.", "--help' for help.") != berr: return False
        if "-h' for help." in berr: return False
    return True

ACCEPTED = {
    "usage errors": ("Click suggests '-h' as the help option; Blood's usage hint always says --help", usage_hint),
    "interactive": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-adguardhome")),
    "--describe": ("Blood answers its own description; Python has no such option", answers_describe("cli-anything-adguardhome", CMDS)),
    "config save new file mode": ("Blood creates new config files 0600", config_mode),
    "config save keeps the original when a save is interrupted or out of space": ("The port rewrites the config in place under flock without truncating, so a failed write keeps the original and a kill leaves the old or new JSON; Python truncates first and loses it", atomic_save_check),
    "server down": ("Python reports requests' connection-error detail; Blood reports net's detail", server_down),
    "server closes without an answer": ("Python reports requests' RemoteDisconnected detail; Blood reports net's detail inside the same message", connection_failure("RemoteDisconnected", "connection closed before the response ended")),
    "server answers something that is not HTTP": ("Python reports requests' BadStatusLine detail; Blood reports net's detail inside the same message", connection_failure("BadStatusLine", "malformed response: bad reply at byte 0")),
    "server resets the connection": ("Python reports requests' ConnectionResetError detail; Blood reports net's detail inside the same message", connection_failure("ConnectionResetError", "connection lost: Connection reset by peer")),
    "body times out at 10 s": ("Python reports requests' read timeout detail; Blood reports its read timeout detail inside the same message", connection_failure("Read timed out.", "HTTPConnectionPool(host='127.0.0.1', port=" + str(PORT) + "): Read timed out. (read timeout=10)")),
    "HOME unset fails clearly on save": ("Python uses the system user's home (faked in the case); Blood refuses before any request or file change, and works with --config", home_unset_check),
    "non-UTF-8 --config names the same file": ("Both touch the exact raw file; Python's plain save crashes printing the surrogate where Blood prints the lossy path; JSON matches", bytes_save_crash),
    "non-UTF-8 HOME names the same folder": ("Both touch the exact raw folder; Python's plain save crashes printing the surrogate where Blood prints the lossy path; JSON matches", bytes_save_crash),
    "non-UTF-8 host never falls back to the default server": ("Python writes the invalid byte escaped; Blood decodes it lossily; neither falls back to the default server", nonutf8_host),
    "non-UTF-8 port is not absent": ("Python writes the invalid byte escaped; Blood decodes it lossily", nonutf8_port),
    "non-Latin-1 password in the environment": ("Python crashes in requests' latin-1 header encoding; Blood reports net's error; the password never appears", nonlatin_password),
    "credentials in --host stay out of outputs and errors": ("Credentials embedded in --host are left out of the port's output and errors", credentials_hidden),
    "http request timeout waiting for headers": ("The port reports an http header timeout inside the Cannot connect message with the HTTPConnectionPool detail", http_headers_timeout),
    "config save rewrites the file in place under flock": ("The port rewrites the config in place under flock without truncating and fsyncs it; Python truncates first", trace_save_check),
    "config save keeps the file when a stat or the main write fails with EIO": ("The port reports an EIO on the path's stat or on the main write and restores the file to its old content and length; Python reports the stat error and retries its write", fault_save_check),
    "config save in place keeps the original when the disk is full": ("The port rewrites the config in place without truncating, so a failed write keeps the original; Python truncates first and loses it", rewrite_disk_check),
    "config save from two processes on a hard link leaves one whole config": ("The port serializes in-place saves with a lock and writes whole; Python can interleave writes on the shared inode", race_save_check),
    "config save waits for the flock on a hard link": ("The port locks an in-place save with flock; Python writes without waiting for another holder of the lock", lock_save_check),
    "config save from two processes creating the same file leaves one whole config": ("The port creates the config 0600 and serializes two creations with flock; Python creates it 0644 and can interleave writes", new_race_save_check),
    "config save delays one creation between open and flock": ("The port opens with O_RDWR|O_CREAT, locks with flock and only then measures; Python truncates and writes without a lock", delay_create_check),
    "config save with RLIMIT_FSIZE between old and new length keeps the old config": ("The port grows under the lock first and fails with the real error without touching the old config; Python truncates first and leaves a partial new config", rlimit_grow_check),
    "config save with RLIMIT_FSIZE below the old length keeps the old config when the new body does not fit": ("The port keeps the old bytes in memory and restores them when the write is short; Python truncates first and leaves a partial new config", rlimit_shrink_check),

    "config save in place never leaves half a config when killed at any step": ("The port grows with spaces, writes once and truncates last under a lock, so a kill at any syscall leaves the old or new JSON; Python truncates first", kill_sweep_check),

    "config save dies by SIGTERM at every step leaving the old or new config": ("The port rewrites the config in place and dies by SIGTERM with -15, so a cut leaves the old or new JSON with trailing spaces for a file of one page; Python truncates first", sigterm_sweep_check),
}

IO = {
    "plain": ["config", "show"],
    "json": ["--json", "config", "show"],
    "bad": ["nope"],
    "own": [
        {"name": "connection error stderr", "args": ["--host", "127.0.0.1", "--port", "1", "server", "status"], "exit": 1, "contains": "Cannot connect to AdGuardHome"},
        {"name": "connection error stderr /dev/full", "args": ["--host", "127.0.0.1", "--port", "1", "server", "status"], "err": "full", "exit": 120},
        {"name": "connection error stderr closed pipe", "args": ["--host", "127.0.0.1", "--port", "1", "server", "status"], "err": "closed", "exit": 120},
        {"name": "connection error stdout /dev/full", "args": ["--json", "--host", "127.0.0.1", "--port", "1", "server", "status"], "out": "full", "exit": 120},
        {"name": "connection error stdout closed pipe", "args": ["--json", "--host", "127.0.0.1", "--port", "1", "server", "status"], "out": "closed", "exit": 1},
    ],
}
