import atexit, json, pathlib, shutil, sys, urllib.request
from _server import start
from _checks import interactive_not_ported
from tmpdir import mkdtemp

PORT = start("fake_slay_the_spire_ii.py")
BASE = f"http://127.0.0.1:{PORT}"
SERIAL = True

def reset():
    urllib.request.urlopen(BASE + "/__reset").read()

def at(prefix, *args):
    return ["--base-url", BASE + prefix, *map(str, args)]

COMMANDS = ["abandon-game", "action", "advance-dialogue", "cancel-selection", "choose-map", "claim-reward",
    "claim-treasure-relic", "combat-confirm-selection", "combat-select-card", "confirm-selection", "continue-game",
    "end-turn", "event", "pick-card-reward", "play-card", "proceed", "raw-state", "rest", "return-to-main-menu",
    "select-card", "select-relic", "shop-buy", "skip-card-reward", "skip-relic-selection", "start-game", "state",
    "use-potion"]

STATES = ["combat", "elite", "boss", "hand_select", "card_reward", "combat_rewards", "map", "event", "rest_site",
    "shop", "card_select", "relic_select", "treasure", "game_over", "menu", "menu_missing", "overlay", "overlay_missing",
    "unknown", "empty_type", "null_type", "zero_type", "int_type", "float_type", "bool_type", "list_type", "dict_type",
    "no_type", "raw_non_dict", "combat_defaults", "shop_bad_item"]

BYTES = ["invalidutf8", "partial", "trunc", "overlong", "mixed", "list", "string", "int", "float", "big", "bool", "null",
    "numbers", "nan", "badjson", "badjsonlong", "empty", "whitespace", "bom", "dup", "unicode", "escapes", "nested",
    "json_extra", "json_nan_msg"]

# --- Ctrl-C through pty-less processes: the signal goes to the process we started, after the server says it arrived.
BIN = pathlib.Path(mkdtemp("slay_the_spire_ii-ctrl-"))
atexit.register(shutil.rmtree, BIN, True)
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-slay_the_spire_ii"
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "slay_the_spire_ii" / "agent-harness"
RUN = BIN / "run-slay"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  PYTHONPATH="$PYTHONPATH:{HARNESS}" exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-sts2'; from cli_anything.slay_the_spire_ii.slay_the_spire_ii_cli import main; sys.exit(main())" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
CTRL = r'''import os, signal, subprocess, sys, time
from pathlib import Path
mode = sys.argv[1]
marker = Path("arrived").resolve()
try: marker.unlink()
except FileNotFoundError: pass
base = "http://127.0.0.1:__PORT__/delay" + ("5000" if mode == "abort" else "800") + "/" + str(marker)
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
def ignore_sigint():
    signal.signal(signal.SIGINT, signal.SIG_IGN)
pre = ignore_sigint if mode == "ignored" else default_sigint
proc = subprocess.Popen([__RUN__, "--base-url", base, "raw-state"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, preexec_fn=pre)
deadline = time.time() + 15
while not marker.exists() and time.time() < deadline: time.sleep(0.02)
if mode == "abort":
    t0 = time.time()
    os.kill(proc.pid, signal.SIGINT)
    try:
        out, err = proc.communicate(timeout=5)
        dt = time.time() - t0
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        dt = None
    Path("ctrl.txt").write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\nfast={dt is not None and dt < 2}\n")
else:
    os.kill(proc.pid, signal.SIGINT)
    out, err = proc.communicate(timeout=10)
    Path("ctrl.txt").write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\n")
'''.replace("__RUN__", repr(str(RUN))).replace("__PORT__", str(PORT))

PRINT = r'''import os, signal, subprocess, sys, time
from pathlib import Path
mode = sys.argv[1]
BIN = Path("out.bin")
try: BIN.unlink()
except FileNotFoundError: pass
if mode == "pipe":
    proc = subprocess.Popen([__RUN__, "--base-url", "__BASE__/big", "raw-state"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True)
    first = os.read(proc.stdout.fileno(), 1)
    if proc.poll() is None:
        os.kill(proc.pid, signal.SIGINT)
    try:
        out, err = proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
    printed = len(first) + len(out) > 0
else:
    with open(BIN, "wb") as f:
        proc = subprocess.Popen([__RUN__, "--base-url", "__BASE__/big/134217728", "raw-state"], stdout=f, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.time() + 30
        while proc.poll() is None and BIN.stat().st_size == 0 and time.time() < deadline:
            pass
        if proc.poll() is None:
            os.kill(proc.pid, signal.SIGINT)
        try:
            _, err = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            _, err = proc.communicate()
    printed = BIN.stat().st_size > 0
    BIN.unlink()
Path("print.txt").write_text(f"code={proc.returncode}\nprinted={printed}\nstderr={err.decode('utf-8', 'replace')!r}\n")
'''.replace("__RUN__", repr(str(RUN))).replace("__BASE__", BASE)

PTY = r'''import os, pty, select, signal, subprocess, sys
from pathlib import Path
RUN = __RUN__
BASE = "__BASE__"
WRITE_NR = {'x86_64': 1, 'aarch64': 64, 'armv7l': 4, 'i686': 4, 'ppc64le': 4, 's390x': 4}.get(os.uname().machine, 1)
def blocked_on_stdout(proc, master):
    tasks = f'/proc/{proc.pid}/task'
    if os.path.isdir(tasks):
        while proc.poll() is None:
            for name in os.listdir(tasks):
                try: parts = open(os.path.join(tasks, name, 'syscall')).read().split()
                except OSError: continue
                if len(parts) >= 2 and parts[0] == str(WRITE_NR) and int(parts[1], 0) == 1: return True
            os.sched_yield()
        return False
    poll = select.poll(); poll.register(master, select.POLLIN)
    while proc.poll() is None:
        if poll.poll(0): return True
        os.sched_yield()
    return False
codes = set(); errs = set(); hung = 0
for _ in range(20):
    master, slave = pty.openpty()
    proc = subprocess.Popen([RUN, '--base-url', BASE + '/big', 'raw-state'], stdout=slave, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    os.close(slave)
    if blocked_on_stdout(proc, master): os.kill(proc.pid, signal.SIGINT)
    try:
        _, err = proc.communicate(timeout=5)
        codes.add(proc.returncode); errs.add(err.decode('utf-8', 'replace'))
    except subprocess.TimeoutExpired:
        proc.kill(); proc.communicate(); hung += 1
    os.close(master)
Path('pty.txt').write_text(f'hung={hung}\ncodes={sorted(codes)}\nerrs={sorted(errs)}\n')
'''.replace("__RUN__", repr(str(RUN))).replace("__BASE__", BASE)

PHASE = r'''import json, os, signal, socket, struct, subprocess, sys, threading, time
from pathlib import Path
RUN = __RUN__
CANNOT = "Error: Cannot connect to the game bridge API. Is the game running with the bridge mod enabled?\n"
def norm(err):
    if "Traceback (most recent call last)" in err:
        return "CRASH " + err.strip().splitlines()[-1] + "\n"
    return err
def call(args, timeout=30):
    p = subprocess.run([RUN] + args, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    return {"code": p.returncode, "out": p.stdout.decode("utf-8", "replace"), "err": norm(p.stderr.decode("utf-8", "replace"))}
class Server:
    def __init__(self, handler, listen=16):
        self.s = socket.socket()
        self.s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.s.bind(("127.0.0.1", 0)); self.s.listen(listen)
        self.port = self.s.getsockname()[1]
        self.stop = False; self.conns = []
        threading.Thread(target=self.loop, args=(handler,), daemon=True).start()
    def loop(self, handler):
        while not self.stop:
            try: c, _ = self.s.accept()
            except OSError: break
            self.conns.append(c)
            threading.Thread(target=handler, args=(c,), daemon=True).start()
    def close(self):
        self.stop = True
        try: self.s.close()
        except OSError: pass
        for c in self.conns:
            try: c.close()
            except OSError: pass
def tls_reset():
    def h(c):
        try:
            c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            c.close()
        except OSError: pass
    srv = Server(h)
    try: return call(["--base-url", "https://127.0.0.1:" + str(srv.port), "end-turn"])
    finally: srv.close()
def tls_hang():
    def h(c): time.sleep(3)
    srv = Server(h)
    try: return call(["--base-url", "https://127.0.0.1:" + str(srv.port), "--timeout", "0.2", "end-turn"])
    finally: srv.close()
def connect_full():
    ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ls.bind(("127.0.0.1", 0)); ls.listen(0)
    port = ls.getsockname()[1]
    fillers = []
    try:
        for _ in range(20):
            c = socket.socket(); c.setblocking(False)
            try: c.connect(("127.0.0.1", port))
            except BlockingIOError: pass
            fillers.append(c)
        time.sleep(0.1)
        return call(["--base-url", "http://127.0.0.1:" + str(port), "--timeout", "0.2", "end-turn"])
    finally:
        for c in fillers:
            try: c.close()
            except OSError: pass
        ls.close()
def bigpost():
    ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ls.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    ls.bind(("127.0.0.1", 0)); ls.listen(4)
    port = ls.getsockname()[1]
    sep = bytes([13, 10, 13, 10])
    def srv():
        try:
            c, _ = ls.accept()
            c.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            data = b""
            while sep not in data:
                b = c.recv(4096)
                if not b: break
                data += b
            c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            c.close()
        except OSError: pass
    threading.Thread(target=srv, daemon=True).start()
    args = ["--base-url", "http://127.0.0.1:" + str(port), "action", "x"]
    for i in range(5): args += ["--kv", "k" + str(i) + "=" + chr(0x1f600) * 30000]
    try: return call(args)
    finally: ls.close()
results = {"tls_reset": tls_reset(), "tls_hang": tls_hang(), "connect_full": connect_full(), "bigpost": bigpost()}
Path("phase.json").write_text(json.dumps(results, ensure_ascii=False, sort_keys=True) + "\n")
'''.replace("__RUN__", repr(str(RUN)))

POSTDIFF = r'''import json, socket, subprocess, threading, time
from pathlib import Path
RUN = __RUN__
def norm(err):
    if "Traceback (most recent call last)" in err:
        return "CRASH " + err.strip().splitlines()[-1] + "\n"
    return err
def call(args, timeout=30):
    p = subprocess.run([RUN] + args, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    return {"code": p.returncode, "out": p.stdout.decode("utf-8", "replace"), "err": norm(p.stderr.decode("utf-8", "replace"))}
class One:
    def __init__(self, respond):
        self.s = socket.socket(); self.s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.s.bind(("127.0.0.1", 0)); self.s.listen(4)
        self.port = self.s.getsockname()[1]
        self.respond = respond; self.hits = 0; self.stop = False
        threading.Thread(target=self.loop, daemon=True).start()
    def loop(self):
        while not self.stop:
            try: c, _ = self.s.accept()
            except OSError: break
            threading.Thread(target=self.handle, args=(c,), daemon=True).start()
    def handle(self, c):
        sep = bytes([13, 10, 13, 10])
        data = b""
        c.settimeout(2)
        try:
            while sep not in data:
                b = c.recv(65536)
                if not b: return
                data += b
            head, rest = data.split(sep, 1)
            cl = 0
            for line in head.split(b"\r\n")[1:]:
                if line.lower().startswith(b"content-length:"):
                    cl = int(line.split(b":", 1)[1].strip())
            while len(rest) < cl:
                b = c.recv(65536)
                if not b: break
                rest += b
            self.hits += 1
            self.respond(c)
        except OSError:
            pass
        finally:
            try: c.close()
            except OSError: pass
    def close(self):
        self.stop = True
        try: self.s.close()
        except OSError: pass
def one(respond):
    srv = One(respond)
    try:
        r = call(["--base-url", "http://127.0.0.1:" + str(srv.port), "end-turn"])
        r["hits"] = srv.hits
        return r
    finally:
        srv.close()
def trunc_status(c):
    c.sendall(b"HTTP/1.1 2")
def trunc_headers(c):
    c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n")
def bad_chunk(c):
    c.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Type: application/json\r\n\r\nZZ\r\n")
def fake_gzip(c):
    body = json.dumps({"ok": True, "action": "end_turn"}).encode()
    c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Encoding: gzip\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
results = {"trunc_status": one(trunc_status), "trunc_headers": one(trunc_headers), "bad_chunk": one(bad_chunk), "fake_gzip": one(fake_gzip)}
Path("postdiff.json").write_text(json.dumps(results, ensure_ascii=False, sort_keys=True) + "\n")
'''.replace("__RUN__", repr(str(RUN)))

HITS = r'''import urllib.request
open("hits.txt", "w").write(urllib.request.urlopen("__BASE__/__hits").read().decode())
'''.replace("__BASE__", BASE)

BIG = "1" * 5000
BIG4301 = "1" * 4301

CASES = [
    ("help everywhere", [["--help"]] + [[c, "--help"] for c in COMMANDS]),
    ("usage errors", [
        ["nope"], ["--json", "state"], ["--jsn", "state"], ["--describe", "extra"],
        ["play-card"], ["play-card", "x"], ["play-card", "1", "--target"], ["play-card", "1", "--target", "a", "extra"],
        ["play-card", "-5"], ["use-potion"], ["use-potion", "x"], ["choose-map"], ["choose-map", "x"],
        ["claim-reward", "1.5"], ["start-game", "--ascension", "x"], ["start-game", "--ascension"],
        ["start-game", "extra"], ["action"], ["action", "x", "--kv"], ["action", "x", "--base-url", ""],
        ["--base-url"], ["--timeout"], ["--timeout", "abc", "raw-state"],
        ["--base-url", BASE, "--timeout", "abc", "raw-state"], ["raw-state", "extra"], ["state", "extra"],
        ["end-turn", "extra"], ["--base-url", BASE, "raw-state", "--json"],
    ]),
    ("interactive mode not ported", [[], ["repl"]]),
    ("--describe", [["--describe"]]),
    ("all action commands", [
        at("", "play-card", 2, "--target", "ñ-0"), at("", "play-card", 0, "--target", ""),
        at("", "play-card", "--", "-5"), at("", "use-potion", 1), at("", "use-potion", 0, "--target", "nibbit_0"),
        at("", "end-turn"), at("", "continue-game"), at("", "abandon-game"), at("", "return-to-main-menu"),
        at("", "choose-map", 3), at("", "claim-reward", 0), at("", "pick-card-reward", 1),
        at("", "skip-card-reward"), at("", "proceed"), at("", "event", 2), at("", "advance-dialogue"),
        at("", "rest", 1), at("", "shop-buy", 4), at("", "select-card", 0), at("", "confirm-selection"),
        at("", "cancel-selection"), at("", "combat-select-card", 1), at("", "combat-confirm-selection"),
        at("", "select-relic", 0), at("", "skip-relic-selection"), at("", "claim-treasure-relic", 2),
        at("", "start-game"), at("", "start-game", "--character", "REGENT", "--ascension", "12"),
        at("", "start-game", "--character", "", "--ascension", "-2"),
        at("", "start-game", "--character", "ñ😀 \u2028", "--ascension", "999"),
        at("", "action", "foo", "--kv", "n=007", "--kv", "neg=-3", "--kv", "t=true", "--kv", "f=FALSE",
           "--kv", "s=hola mundo", "--kv", "u=ñ😀", "--kv", "n=8"),
        at("", "action", "x", "--kv", "a=b=c", "--kv", "e=", "--kv", "=1", "--kv", "sp=True ", "--kv", "u=TrUe",
           "--kv", "p=+1", "--kv", "us=1_0", "--kv", "z=-00", "--kv", "dup=1", "--kv", "dup=2"),
        at("", "action", "unicode", "--kv", "a=ñ😀", "--kv", "b=١٢٣", "--kv", "c=１２３", "--kv", "d=-٥"),
        at("", "action", "math", "--kv", "a=" + "".join(chr(0x1d7d8 + d) for d in (1, 2, 3)),
           "--kv", "b=" + "".join(chr(0x1d7e2 + d) for d in (0, 5)),
           "--kv", "c=-" + "".join(chr(0x1d7ec + d) for d in (4, 0)),
           "--kv", "d=" + "".join(chr(0x1d7f6 + d) for d in (9,))),
        at("", "action", "bools", "--kv", "a=", "--kv", "b=false", "--kv", "c=FaLsE"),
        at("", "action", "", "--kv", "k=v"), at("/echo/prefix/deep", "play-card", 1),
    ]),
    ("states raw", [at(f"/state/{n}", "raw-state") for n in STATES]),
    ("states normalized", [at(f"/state/{n}", "state") for n in STATES]),
    ("server bodies", [at(f"/bytes/{n}", "raw-state") for n in BYTES] + [at("/bytes/unicode", "state")]),
    ("http errors", [at(f"/http/{c}", "raw-state") for c in (400, 401, 404, 418, 422, 500, 503, 204, 201, 300, 304)]
        + [at("/http/500", "play-card", "1"), at("/http/401", "state")]),
    ("redirects", [at(f"/http/{c}", "raw-state") for c in (301, 302, 303, 307, 308)]
        + [at(f"/http/{c}", "play-card", "1") for c in (301, 302, 303, 307, 308)]
        + [at("/redir-uri", "raw-state"), at("/redir-badscheme", "raw-state"), at("/redir-rel", "raw-state"),
           at("/loop", "raw-state"), at("/noloc", "raw-state")]),
    ("bad urls", [
        ["--base-url", "", "raw-state"], ["--base-url", "", "--timeout", "-1", "raw-state"],
        ["--base-url", "", "--timeout", "nan", "raw-state"], ["--base-url", "localhost:1", "raw-state"],
        ["--base-url", "localhost:1", "--timeout", "-1", "raw-state"], ["--base-url", "http://", "raw-state"],
        ["--base-url", "http://", "--timeout", "-1", "raw-state"], ["--base-url", "ftp://127.0.0.1:1/x", "raw-state"],
        ["--base-url", "http://127.0.0.1:1", "raw-state"], ["--base-url", "http://127.0.0.1:1///", "state"],
        ["--base-url", "http://127.0.0.1:1", "play-card", "1"], ["--base-url", "http://127.0.0.1:99999", "raw-state"],
        ["--base-url", "http://[::1]:1", "raw-state"], ["--base-url", " " + BASE, "raw-state"],
        ["--base-url", BASE + " ", "raw-state"], ["--base-url", BASE + "///", "raw-state"],
        ["--base-url", BASE + "/a b", "raw-state"], ["--base-url", BASE + "/a\tb", "raw-state"],
        ["--base-url", BASE + "/ñ", "raw-state"], ["--base-url", BASE + "/á?x=1", "raw-state"],
        ["--base-url", BASE + "/a%20b", "raw-state"], ["--base-url", BASE + "/x#frag", "raw-state"],
        ["--base-url", BASE + "?x=1", "raw-state"], ["--base-url", BASE + "/x?y=1", "raw-state"],
        ["--base-url", BASE + "/state/combat/", "state"], ["--base-url", "<URL:" + BASE + ">", "raw-state"],
        ["--base-url", "<" + BASE + ">", "raw-state"], ["--base-url", "URL:" + BASE, "raw-state"],
    ]),
    ("timeouts", [
        ["--base-url", BASE + "/delay800", "--timeout", "0.2", "raw-state"],
        ["--base-url", BASE + "/delay100", "--timeout", "0", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "-0.0", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "-1", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "nan", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "inf", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "-inf", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "1e400", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "9223372036.854774", "raw-state"],
        ["--base-url", BASE + "/delay0", "--timeout", "-9223372036.854776", "raw-state"],
        ["--base-url", BASE + "/a b", "--timeout", "-1", "raw-state"],
        ["--base-url", BASE + "/ñ", "--timeout", "-1", "raw-state"],
    ]),
    ("action and url error order", [
        ["--base-url", "", "action", "x", "--kv", "foo"],
        ["--base-url", BASE, "action", "x", "--kv", "foo", "--kv", "action=2"],
        ["--base-url", BASE, "action", "x", "--kv", "action=2"],
        ["--base-url", BASE, "action", "x", "--kv", "a=²"],
        ["--base-url", "", "action", "x", "--kv", "a=²"],
        ["--base-url", "", "action", "x", "--kv", "a=١٢٣"],
        ["--base-url", BASE, "action", "x", "--kv", "a=①"],
        ["--base-url", BASE, "action", "x", "--kv", "a=½"],
        ["--base-url", BASE, "action", "x", "--kv", "a=12²"],
    ]),
    ("big integers exact", [
        at("", "play-card", 1000000000000000000000000000000, "--target", "x"),
        at("", "use-potion", "--", -99999999999999999999),
        at("", "start-game", "--ascension", 9223372036854775808),
        at("", "start-game", "--ascension", -9223372036854775809),
        at("", "choose-map", 18446744073709551616),
        at("", "claim-reward", "--", -18446744073709551617),
        at("", "pick-card-reward", 100000000000000000000),
        at("", "event", 999999999999999999999),
        at("", "rest", "--", -100000000000000000000),
        at("", "shop-buy", 9223372036854775808),
        at("", "select-card", "--", -9223372036854775809),
        at("", "combat-select-card", 340282366920938463463374607431768211456),
        at("", "select-relic", "--", -340282366920938463463374607431768211456),
        at("", "claim-treasure-relic", 1234567890123456789012345678901234567890),
        at("", "choose-map", "0" * 4299 + "5"),
        at("", "start-game", "--ascension", "0" * 4300),
    ]),
    ("refused before request", [
        ("call", reset),
        at("", "action", "x", "--kv", "self=1"),
        at("", "action", "x", "--kv", "action=2"),
        at("", "action", "x", "--kv", "self=1", "--kv", "action=2"),
        at("", "action", "x", "--kv", "action=2", "--kv", "self=1"),
        at("", "action", "x", "--kv", "a=" + BIG),
        at("", "action", "x", "--kv", "a=-" + BIG),
        at("", "action", "x", "--kv", "a=" + "١" * 4301),
        at("", "action", "x", "--kv", "a=" + BIG4301),
        ["--base-url", BASE, "--timeout", "1e10", "end-turn"],
        ["--base-url", BASE, "--timeout", "-1e300", "end-turn"],
        ["--base-url", BASE, "--timeout", "9223372036.854776", "end-turn"],
        ["--base-url", BASE, "--timeout", "-9223372037", "end-turn"],
        ["--base-url", BASE, "play-card", BIG],
        ["--base-url", BASE, "start-game", "--ascension", BIG],
        ["--base-url", BASE, "choose-map", BIG4301],
        at("", "play-card", "0" * 4301),
        at("", "play-card", "0" * 4300 + "5"),
        at("", "play-card", "+" + "1" * 4301),
        at("", "use-potion", "--", "-" + "0" * 4301),
        at("", "start-game", "--ascension", "0" * 4301),
        at("", "start-game", "--ascension=" + "0" * 4301),
        at("", "--", "start-game", "--ascension", "0" * 4300 + "3"),
        at("", "--", "start-game", "--ascension=" + "0" * 4301),
        at("", "--", "choose-map", "--", "0" * 4300 + "7"),
        at("", "--", "use-potion", "--", "-" + "0" * 4301),
        at("", "--", "play-card", "--target", "x", "0" * 4301),
        at("", "--", "start-game", "--character", "X", "--ascension", "1" * 4301),
        at("", "choose-map", "1_" * 4300 + "1"),
        at("", "claim-reward", "٩" * 4301),
        at("", "pick-card-reward", " " + "1" * 4301),
        at("", "event", "0" * 4301),
        at("", "rest", "0" * 4301),
        at("", "shop-buy", "0" * 4301),
        at("", "select-card", "0" * 4301),
        at("", "combat-select-card", "0" * 4301),
        at("", "select-relic", "0" * 4301),
        at("", "claim-treasure-relic", "0" * 4301),
        at("", "action", "x", "--kv", "a=" + "0" * 4301),
        at("", "action", "x", "--kv", "a=-" + "0" * 4301),
        ("write", "hits.py", HITS),
        ("sh", f'"{sys.executable}" hits.py'),
    ]),
    ("post-send connection cut", [
        ("call", reset),
        at("/cut/eof", "raw-state"), at("/cut/eof", "end-turn"),
        at("/cut/reset", "raw-state"), at("/cut/reset", "end-turn"),
        ("write", "hits.py", HITS), ("sh", f'"{sys.executable}" hits.py'),
    ]),
    ("post-send bad status and truncated", [
        ("call", reset),
        at("/cut/nonhttp", "raw-state"), at("/cut/nonhttp", "end-turn"),
        at("/cut/trunc", "raw-state"), at("/cut/trunc", "end-turn"),
        ("write", "hits.py", HITS), ("sh", f'"{sys.executable}" hits.py'),
    ]),
    ("post-send 1xx", [
        ("call", reset),
        at("/cut/info", "raw-state"), at("/cut/info", "end-turn"),
        ("write", "hits.py", HITS), ("sh", f'"{sys.executable}" hits.py'),
    ]),
    ("post-send framing differences", [
        ("write", "postdiff.py", POSTDIFF), ("sh", f'"{sys.executable}" postdiff.py'),
    ]),
    ("connection cut phases", [
        ("write", "phase.py", PHASE), ("sh", f'"{sys.executable}" phase.py'),
    ]),
    ("ctrl-c while printing to a pipe", [
        ("write", "print.py", PRINT), ("sh", f'"{sys.executable}" print.py pipe'),
    ]),
    ("ctrl-c while printing to a file", [
        ("write", "print.py", PRINT), ("sh", f'"{sys.executable}" print.py file'),
    ]),
    ("ctrl-c while printing to an unread pty", [
        ("write", "unread_pty.py", PTY), ("sh", f'"{sys.executable}" unread_pty.py'),
    ]),
    ("empty url makes no request", [
        ("call", reset), ["--base-url", "", "raw-state"], ["--base-url", "", "state"],
        ["--base-url", "", "play-card", "1"], ("write", "hits.py", HITS),
        ("sh", f'"{sys.executable}" hits.py'),
    ]),
    ("ctrl-c aborts slow response", [
        ("write", "ctrl.py", CTRL), ("sh", f'"{sys.executable}" ctrl.py abort'),
    ]),
    ("ctrl-c already ignored at start does not abort", [
        ("write", "ctrl.py", CTRL), ("sh", f'"{sys.executable}" ctrl.py ignored'),
    ]),
]

def fold_usage(s):
    """Join the wrapped lines of a Usage: header, where the longer Blood name adds wraps at 80 columns."""
    lines = s.split("\n")
    out = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("Usage: "):
            parts = [lines[i].strip()]
            i += 1
            while i < len(lines) and lines[i].startswith(" ") and lines[i].strip():
                parts.append(lines[i].strip())
                i += 1
            out.append(" ".join(parts))
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out)

def only_program_name(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    seen = False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc: return False
        fixed_out = fold_usage(po.replace("cli-anything-sts2", "cli-anything-slay_the_spire_ii"))
        fixed_err = fold_usage(pe.replace("cli-anything-sts2", "cli-anything-slay_the_spire_ii"))
        if fixed_out != fold_usage(bo) or fixed_err != fold_usage(be): return False
        if "cli-anything-sts2" in po or "cli-anything-sts2" in pe: seen = True
    return seen

def refused_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or not any('"count": 0' in str(v) for v in pf.values()): return False
    return only_program_name(python, blood)

def post_send_bad_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or not any('"count": 4' in str(v) for v in pf.values()): return False
    if len(pl) != 4 or len(bl) != 4: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if "Cannot connect" in be: return False
        if "http.client.BadStatusLine: not http at all" in pe:
            if be != "CRASH http.client.BadStatusLine: bad reply at byte 0\n": return False
        elif "http.client.IncompleteRead: IncompleteRead(" in pe:
            if be != "CRASH http.client.IncompleteRead: unexpected EOF before response body completed\n": return False
        elif pe != be: return False
    return True

def describe_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf: return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    if pa != ["--describe"] or ba != ["--describe"]: return False
    if pc != 2 or po != "" or "No such option: --describe" not in pe or "Usage: cli-anything-sts2" not in pe: return False
    if bc != 0 or be != "" or not bo.endswith("\n"): return False
    try: answer = json.loads(bo)
    except ValueError: return False
    if answer.get("mechanism") != "--describe" or answer.get("distribution") != "cli-anything-slay_the_spire_ii": return False
    paths = [c.get("path") for c in answer.get("commands", [])]
    return paths == sorted(COMMANDS)

def phase_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl or bl: return False
    def get(files):
        vals = [v for k, v in files.items() if k.endswith("phase.json")]
        if len(vals) != 1: return None
        try: return json.loads(vals[0])
        except ValueError: return None
    p = get(pf); b = get(bf)
    if p is None or b is None: return False
    cannot = "Error: Cannot connect to the game bridge API. Is the game running with the bridge mod enabled?\n"
    expected_python = {k: {"code": 1, "out": "", "err": cannot} for k in ("tls_reset", "tls_hang", "connect_full", "bigpost")}
    if p != expected_python: return False
    reset = "CRASH ConnectionResetError: [Errno 104] Connection reset by peer\n"
    broken = "CRASH BrokenPipeError: [Errno 32] Broken pipe\n"
    expected_blood = {
        "tls_reset": {"code": 1, "out": "", "err": reset},
        "tls_hang": {"code": 1, "out": "", "err": "CRASH TimeoutError: timed out\n"},
        "connect_full": {"code": 1, "out": "", "err": "CRASH TimeoutError: timed out\n"},
        "bigpost": {"code": 1, "out": "", "err": reset},
    }
    if b.get("bigpost", {}).get("err") == broken:
        expected_blood["bigpost"]["err"] = broken
    if b.get("tls_reset", {}).get("err") == cannot:
        expected_blood["tls_reset"]["err"] = cannot
    if b != expected_blood: return False
    return all("Cannot connect" not in v["err"] for k, v in b.items() if k != "tls_reset")

def postdiff_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl or bl: return False
    def get(files):
        vals = [v for k, v in files.items() if k.endswith("postdiff.json")]
        if len(vals) != 1: return None
        try: return json.loads(vals[0])
        except ValueError: return None
    p = get(pf); b = get(bf)
    if p is None or b is None: return False
    disconnect = "CRASH http.client.RemoteDisconnected: Remote end closed connection without response\n"
    expected_python = {
        "trunc_status": {"code": 1, "out": "", "err": "CRASH http.client.BadStatusLine: HTTP/1.1 2\n", "hits": 1},
        "trunc_headers": {"code": 1, "out": "", "err": "Error: Expected JSON response, got: \n", "hits": 1},
        "bad_chunk": {"code": 1, "out": "", "err": "CRASH http.client.IncompleteRead: IncompleteRead(0 bytes read)\n", "hits": 1},
        "fake_gzip": {"code": 0, "out": "{\n  \"ok\": true,\n  \"action\": \"end_turn\"\n}\n", "err": "", "hits": 1},
    }
    expected_blood = {
        "trunc_status": {"code": 1, "out": "", "err": disconnect, "hits": 1},
        "trunc_headers": {"code": 1, "out": "", "err": disconnect, "hits": 1},
        "bad_chunk": {"code": 1, "out": "", "err": "CRASH http.client.BadStatusLine: bad chunked body at byte 0\n", "hits": 1},
        "fake_gzip": {"code": 1, "out": "", "err": "Error: game bridge request failed: response decoding failed\n", "hits": 1},
    }
    if p != expected_python or b != expected_blood: return False
    return not any("Cannot connect" in v["err"] for v in list(p.values()) + list(b.values()))

ACCEPTED = {
    "help everywhere": ("help names the Blood binary cli-anything-slay_the_spire_ii; Python hardcodes its console script cli-anything-sts2", only_program_name),
    "usage errors": ("usage lines name the Blood binary cli-anything-slay_the_spire_ii; Python hardcodes cli-anything-sts2", only_program_name),
    "--describe": ("--describe does not exist in Python; Blood prints its own description as JSON", describe_check),
    "interactive mode not ported": ("Python opens its REPL; Blood refuses", interactive_not_ported("cli-anything-slay_the_spire_ii")),
    "refused before request": ("the oversized-integer usage error names the Blood binary cli-anything-slay_the_spire_ii", refused_check),
    "post-send bad status and truncated": ("net does not keep the bad status line or the partial body length; Blood names Python's exception with its own neutral message", post_send_bad_check),
    "connection cut phases": ("a cut whose phase net does not name reports its own error in Blood (ConnectionResetError, BrokenPipeError or TimeoutError), never Cannot connect except a TLS reset, which may also be Cannot connect because nothing was sent; Python says Cannot connect during TLS, connect and a large body send", phase_check),
    "post-send framing differences": ("net reports a cut status line or headers as RemoteDisconnected, a bad chunk size as BadStatusLine and decodes a gzip response, where Python says BadStatusLine, empty JSON, IncompleteRead or prints the JSON; none says Cannot connect and each action arrived once", postdiff_check),
}

IO = {
    "plain": ["--help"], "json": ["--help"], "bad": ["nope"],
    "own": [
        {"name": "connection error stderr /dev/full", "args": ["--base-url", "http://127.0.0.1:1", "raw-state"], "err": "full", "exit": 120},
        {"name": "connection error stderr closed pipe", "args": ["--base-url", "http://127.0.0.1:1", "raw-state"], "err": "closed", "exit": 120},
    ],
}
