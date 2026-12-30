"""Every command of novita against parity/fake_novita.py, plus config/session files, broken files, write
failures and the interactive mode that isn't ported."""
import atexit, http.server, json, pathlib, shutil, sys, threading
from tmpdir import mkdtemp
from _server import start
from _checks import answers_describe, interactive_not_ported

PORT = start("fake_novita.py")
BASE = f"http://127.0.0.1:{PORT}/openai/"
ENV = {"NOVITA_API_BASE": BASE}
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-novita"
BIN = pathlib.Path(mkdtemp("fake-novita-"))
atexit.register(shutil.rmtree, BIN, True)
RUN = BIN / "run-novita"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-novita'; from cli_anything.novita.novita_cli import main; sys.exit(main())" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
CTRL_SRC = r"""import os, signal, subprocess, sys, time, urllib.parse, urllib.request, uuid
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
outname = sys.argv[1]
token = uuid.uuid4().hex
args = [a.replace("__TOKEN__", token) for a in __ARGS__]
model = next(a for a in args if token in a)
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 5
started = False
while time.time() < deadline:
    try:
        url = __ACTIVE__ + "?model=" + urllib.parse.quote(model)
        with urllib.request.urlopen(url, timeout=1) as r:
            if r.read().strip() == b"1":
                started = True
                break
    except Exception:
        pass
    time.sleep(0.02)
time.sleep(0.3)
os.killpg(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=5)
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
    out += b"<TIMEOUT>"
out = out.replace(token.encode(), b'<TOKEN>')
err = err.replace(token.encode(), b'<TOKEN>')
Path(outname).write_text(f"started={started}\nrc={proc.returncode}\nout={out!r}\nerr={err!r}\n")
"""
ACTIVE_URL = BASE.rstrip("/") + "/active"
CTRL_CHAT = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ACTIVE__", repr(ACTIVE_URL)).replace("__ARGS__", "['--api-key', 'sk-test', 'chat', '-p', 'hola', '--model', 'slow:__TOKEN__']")
CTRL_STREAM = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ACTIVE__", repr(ACTIVE_URL)).replace("__ARGS__", "['--api-key', 'sk-test', 'stream', '-p', 'hola', '--model', 'slowstream:__TOKEN__']")
IGN_SRC = CTRL_SRC.replace("preexec_fn=default_sigint", "preexec_fn=ignore_sigint").replace("time.sleep(0.3)", "time.sleep(0.1)").replace("timeout=5", "timeout=10").replace("def default_sigint():\n    signal.signal(signal.SIGINT, signal.SIG_DFL)", "def ignore_sigint():\n    signal.signal(signal.SIGINT, signal.SIG_IGN)")
IGN_CHAT = IGN_SRC.replace("__RUN__", repr(str(RUN))).replace("__ACTIVE__", repr(ACTIVE_URL)).replace("__ARGS__", "['--api-key', 'sk-test', 'chat', '-p', 'hola', '--model', 'delay:__TOKEN__']")
IGN_STREAM = IGN_SRC.replace("__RUN__", repr(str(RUN))).replace("__ACTIVE__", repr(ACTIVE_URL)).replace("__ARGS__", "['--api-key', 'sk-test', 'stream', '-p', 'hola', '--model', 'delaystream:__TOKEN__']")
CTRL_ENV_SRC = CTRL_SRC.replace("preexec_fn=default_sigint)", "preexec_fn=default_sigint, env={**os.environ, 'NOVITA_API_KEY': __KEY__})")
CTRL_TEST = CTRL_ENV_SRC.replace("__RUN__", repr(str(RUN))).replace("__ACTIVE__", repr(ACTIVE_URL)).replace("__KEY__", "'sk-test'").replace("__ARGS__", "['test', '--model', 'slow:__TOKEN__']")
CTRL_MODELS = CTRL_ENV_SRC.replace("__RUN__", repr(str(RUN))).replace("__ACTIVE__", repr(ACTIVE_URL)).replace("__KEY__", "'slowmodels:' + token").replace("model = next(a for a in args if token in a)", "model = 'slowmodels:' + token").replace("__ARGS__", "['models']")
SAVE_CUT_SRC = r"""import json, os, signal, subprocess, sys, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
home = Path(os.environ["HOME"])
d = home / ".cli-anything-novita"
d.mkdir(parents=True, exist_ok=True)
session = d / "session.json"
body = {"messages": [{"role": "user", "content": "x" * __SIZE__}], "history": []}
session.write_text(json.dumps(body))
initial = session.stat().st_size
proc = subprocess.Popen([__RUN__, "--api-key", "sk-test", "chat", "-p", "hola", "--model", "plain"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 20
sent = False
while time.time() < deadline and proc.poll() is None:
    hit = any(name.startswith(".session.json.blood-tmp-") for name in os.listdir(d))
    try:
        if session.stat().st_size != initial:
            hit = True
    except OSError:
        hit = True
    if hit:
        os.killpg(proc.pid, signal.SIGINT)
        sent = True
        break
if not sent:
    raise SystemExit("could not catch the save window")
try:
    out, err = proc.communicate(timeout=15)
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
    out += b"<TIMEOUT>"
Path(__RESULT__).write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\n")
"""
SAVE_CUT = SAVE_CUT_SRC.replace("__RUN__", repr(str(RUN))).replace("__SIZE__", "12000000").replace("__RESULT__", repr("save-cut.txt"))
CONFIG_CUT_SRC = r"""import json, os, signal, subprocess, sys, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
home = Path(os.environ["HOME"])
d = home / ".config" / "cli-anything-novita"
d.mkdir(parents=True, exist_ok=True)
config = d / "config.json"
config.write_text(json.dumps({"pad": "y" * __SIZE__}))
initial = config.stat().st_size
proc = subprocess.Popen([__RUN__, "config", "set", "api_key", "sk-new"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 20
sent = False
while time.time() < deadline and proc.poll() is None:
    hit = any(name.startswith(".config.json.blood-tmp-") for name in os.listdir(d))
    try:
        if config.stat().st_size != initial:
            hit = True
    except OSError:
        hit = True
    if hit:
        os.killpg(proc.pid, signal.SIGINT)
        sent = True
        break
if not sent:
    raise SystemExit("could not catch the save window")
try:
    out, err = proc.communicate(timeout=15)
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
    out += b"<TIMEOUT>"
Path(__RESULT__).write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\n")
"""
CONFIG_CUT = CONFIG_CUT_SRC.replace("__RUN__", repr(str(RUN))).replace("__SIZE__", "12000000").replace("__RESULT__", repr("config-cut.txt"))
BIG_CUT_SRC = r"""import json, os, signal, shutil, subprocess, sys, tempfile, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
work = Path.cwd()
def cut(args, seed=None):
    home = Path(tempfile.mkdtemp(prefix="bigcut-", dir=str(work)))
    try:
        if seed is not None:
            d = home / ".cli-anything-novita"
            d.mkdir(parents=True, exist_ok=True)
            (d / "session.json").write_text(json.dumps(seed))
        env = {**os.environ, "HOME": str(home), "NOVITA_API_BASE": __BASE__}
        proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint, env=env)
        first = proc.stdout.read(1)
        time.sleep(0.5)
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGINT)
        killed = False
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            killed = True
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        err = proc.stderr.read()
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()
        return (first != b"", proc.returncode, killed, err.decode("utf-8", "replace"))
    finally:
        shutil.rmtree(home, ignore_errors=True)
chat = cut(["--api-key", "sk-test", "chat", "-p", "hola", "--model", "big:3000000"])
history = cut(["session", "history", "--limit", "0"], seed={"messages": [], "history": [{"command": "c", "result": {}, "timestamp": "t"} for _ in range(20000)]})
Path(__RESULT__).write_text(f"chat={chat}\nhistory={history}\n")
"""
BIG_CUT = BIG_CUT_SRC.replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE.rstrip("/"))).replace("__RESULT__", repr("big-cut.txt"))
def check_save_cut(python, blood):
    def files_of(seen):
        return seen[1]
    bf = files_of(blood)
    if any(".blood-tmp-" in name for name in bf):
        return False
    result = next((bf[name] for name in bf if name.endswith("/save-cut.txt")), "")
    if "rc=1" not in result or "Aborted!" not in result:
        return False
    key = next((name for name in bf if name.endswith("/home/.cli-anything-novita/session.json")), None)
    if key is None:
        return False
    try:
        data = json.loads(bf[key])
    except ValueError:
        return False
    msgs = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(msgs, list) or not any(m.get("content") == "hola" for m in msgs if isinstance(m, dict)):
        return False
    pf = files_of(python)
    pkey = next((name for name in pf if name.endswith("/home/.cli-anything-novita/session.json")), None)
    return pkey is None or pf.get(pkey) != bf.get(key)
def check_save_config(python, blood):
    bf = blood[1]
    if any(".blood-tmp-" in name for name in bf):
        return False
    result = next((bf[name] for name in bf if name.endswith("/config-cut.txt")), "")
    if "rc=1" not in result or "Aborted!" not in result:
        return False
    key = next((name for name in bf if name.endswith("/home/.config/cli-anything-novita/config.json")), None)
    if key is None:
        return False
    try:
        data = json.loads(bf[key])
    except ValueError:
        return False
    if not isinstance(data, dict) or data.get("api_key") != "sk-new":
        return False
    pf = python[1]
    pkey = next((name for name in pf if name.endswith("/home/.config/cli-anything-novita/config.json")), None)
    return pkey is None or pf.get(pkey) != bf.get(key)

def check_non_ascii_key(python, blood):
    pl, pf = python
    bl, bf = blood
    if len(pl) != 6 or len(bl) != 6:
        return False
    err = "Error: Novita API key must contain only ASCII characters\n"
    jerr = '{"error": "Novita API key must contain only ASCII characters", "type": "RuntimeError"}\n'
    for i in (0, 2, 4, 5):
        if pl[i][1] != 0 or pl[i][3] != "" or not pl[i][2]:
            return False
        if bl[i][1] != 1 or bl[i][2] != "" or bl[i][3] != err:
            return False
    if pl[1][1] != 0 or pl[1][3] != "" or not pl[1][2].startswith('{\n  "content":') or not pl[1][2].endswith("\n}\n"):
        return False
    if bl[1][1] != 1 or bl[1][2] != jerr or bl[1][3] != "":
        return False
    if pl[3] != bl[3]:
        return False
    if "Bearer clave-ñ" not in pl[0][2] or "clave-ñ" not in pl[2][2] or "config-ñandú" not in pl[4][2] or "env-ñ" not in pl[5][2]:
        return False
    for i in (0, 1, 2, 4, 5):
        joined = bl[i][2] + bl[i][3]
        if any(s in joined for s in ("clave-", "config-", "env-", "ñ", "ú")):
            return False
    pname = next((n for n in pf if n.endswith("/home/.cli-anything-novita/session.json")), None)
    bname = next((n for n in bf if n.endswith("/home/.cli-anything-novita/session.json")), None)
    if pname is None or bname is not None or "clave-" not in pf[pname]:
        return False
    if set(bf) != set(pf) - {pname}:
        return False
    return all(bf[n] == pf.get(n) for n in bf)

# A server that only records whether any request reached it, for the cases where the command must fail before sending.
RECORDED = []
class _Recorder(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _record(self):
        RECORDED.append((self.command, self.path))
        self.send_response(500)
        self.send_header("Content-Length", "0")
        self.end_headers()
    do_GET = _record
    do_POST = _record
_RECORDER = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
threading.Thread(target=_RECORDER.serve_forever, daemon=True).start()
RECORD_BASE = f"http://127.0.0.1:{_RECORDER.server_address[1]}/openai"
atexit.register(_RECORDER.server_close)

NON_ASCII = "clave-ñ"
def na_args(cmd, js, extra=()):
    args = ["--json"] if js else []
    if cmd in ("chat", "stream"):
        args += ["--api-key", NON_ASCII]
    return [*args, cmd, *extra]
def address_pairs():
    steps = []
    for base in ("nada", "ftp://127.0.0.1:1/openai", "http://127.0.0.1:1/openai"):
        steps.append(("env", {"NOVITA_API_BASE": base}))
        for cmd, extra in (("chat", ("-p", "x", "--model", "echo")),
                           ("stream", ("-p", "x", "--model", "echostream")),
                           ("test", ("--model", "echo")), ("models", ())):
            for js in (False, True):
                steps.append(na_args(cmd, js, extra))
    return steps

def check_non_ascii_before_other_errors(python, blood):
    pl, pf = python
    bl, bf = blood
    if len(pl) != 32 or len(bl) != 32 or pf != bf:
        return False
    err = "Error: Novita API key must contain only ASCII characters\n"
    jerr = '{"error": "Novita API key must contain only ASCII characters", "type": "RuntimeError"}\n'
    refusal = "Novita API key must contain only ASCII characters"
    counts = {"chat": 0, "stream": 0, "test": 0, "models": 0}
    jsons = 0
    for (pargs, prc, pout, perr), (bargs, brc, bout, berr) in zip(pl, bl):
        if pargs != bargs:
            return False
        js = "--json" in bargs
        if js: jsons += 1
        if js:
            if brc != 1 or bout != jerr or berr != "":
                return False
        else:
            if brc != 1 or bout != "" or berr != err:
                return False
        if prc != 1 or not (pout or perr) or refusal in pout or refusal in perr:
            return False
        cmd = next((c for c in counts if c in bargs), None)
        if cmd is None:
            return False
        counts[cmd] += 1
    if counts != {"chat": 10, "stream": 10, "test": 6, "models": 6} or jsons != 16:
        return False
    if RECORDED:
        return False
    return True

K = ["--api-key", "sk-test"]
J = ["--json", *K]

def chat(*a): return [*K, "chat", *a]
def chatj(*a): return [*J, "chat", *a]
def stream(*a): return [*K, "stream", *a]
def streamj(*a): return [*J, "stream", *a]
def test(*a): return [*K, "test", *a]
def testj(*a): return [*J, "test", *a]
def models(*a): return [*K, "models", *a]
def modelsj(*a): return [*J, "models", *a]
def cfg(*a): return ["config", *a]
def cfgj(*a): return ["--json", "config", *a]
def sess(*a): return ["session", *a]
def sessj(*a): return ["--json", "session", *a]

def home_file(path, body):
    return ("sh", f"mkdir -p ../home/$(dirname {path}) && cat > ../home/{path} <<'JSON'\n{body}\nJSON\n")

def mode_600(path):
    return ("sh", f'f=../home/{path}; m="$(stat -Lc %a "$f" 2>/dev/null || stat -Lf %Lp "$f")"; test "$m" = 600 || (echo "mode $m on {path}" >&2; exit 1)')

CASES = [
    ("help everywhere", [
        ["--help"], ["chat", "--help"], ["stream", "--help"], ["test", "--help"], ["models", "--help"],
        ["config", "--help"], ["config", "set", "--help"], ["config", "get", "--help"], ["config", "delete", "--help"], ["config", "path", "--help"],
        ["session", "--help"], ["session", "status", "--help"], ["session", "clear", "--help"], ["session", "history", "--help"],
        ["config"], ["session"],
    ]),
    ("usage errors", [
        ["nope"], ["--jsn", "models"], ["chat"], ["chat", "--prompt"], ["chat", "-p"],
        ["chat", "--temperature", "hot", "-p", "x"], ["chat", "--max-tokens", "1.5", "-p", "x"],
        ["config", "set", "bogus", "x"], ["config", "set", "API_KEY", "x"], ["config", "set", "api_key"], ["config", "get", "a", "b"], ["config", "path", "extra"],
        ["session", "history", "--limit", "x"], ["--api-key"], ["test", "extra"], ["models", "x"],
        ["-x"], ["--help=x"], ["chat", "-p", "x", "--json"], ["config", "path", "--jsn"],
        ["chat", "--api-key", "x", "-p", "y"], ["session", "history", "--limit"],
    ]),
    ("chat and session", [
        chat("-p", "hola ñ 🗺️"),
        sess("status"), sessj("status"), sess("history"), sessj("history"),
        chatj("-p", "segunda", "--model", "echo"),
        sess("status"),
        chat("-p", "tercera", "--model", "echo", "--temperature", "0.5", "--max-tokens", "10"),
        sess("clear"), sess("status"), sess("history"),
        chat("--model", "echo", "-p", ""),
        sess("status"),
    ]),
    ("chat models", [
        chat("-p", "x", "--model", "echo"),
        chatj("-p", "x", "--model", "echo"),
        ["--api-key", "sk-test", "--model", "echo", "chat", "-p", "root model"],
        ["--api-key", "sk-test", "--model", "echo", "chat", "-p", "sub wins", "--model", "echo2"],
        ["--api-key", "sk-test", "--model", "", "chat", "-p", "empty root"],
        chat("-p", "x", "--temperature", "0", "--max-tokens", "0", "--model", "echo"),
        chat("-p", "x", "--temperature", "-1.25", "--model", "echo"),
        chat("-p", "x", "--max-tokens", "-5", "--model", "echo"),
        chat("-p", "x", "--model", ""),
        chat("-p", "línea 1\nlínea 2 \"q\" 🗺️", "--model", "echo"),
        chat("-p", "x", "--model", "usage"),
        chatj("-p", "x", "--model", "usage"),
        chat("-p", "x", "--model", "usageempty"),
        chatj("-p", "x", "--model", "usageempty"),
        chat("-p", "x", "--model", "empty"),
        chatj("-p", "x", "--model", "empty"),
        chat("-p", "x", "--model", "nochoices"),
        chat("-p", "x", "--model", "nullcontent"),
        chatj("-p", "x", "--model", "nullcontent"),
        chat("-p", "x", "--model", "nomsg"),
        chat("-p", "x", "--model", "ansi"),
        chatj("-p", "x", "--model", "ansi"),
        chat("-p", "x", "--model", "rich"),
        chatj("-p", "x", "--model", "rich"),
    ]),
    ("temperature non-finite", [
        chat("-p", "x", "--model", "echo", "--temperature", "nan"),
        chatj("-p", "x", "--model", "echo", "--temperature", "nan"),
        chat("-p", "x", "--model", "echo", "--temperature", "inf"),
        chat("-p", "x", "--model", "echo", "--temperature", "-inf"),
        chat("-p", "x", "--model", "echo", "--temperature", "1e400"),
        stream("-p", "x", "--model", "echostream", "--temperature", "nan"),
        streamj("-p", "x", "--model", "echostream", "--temperature", "nan"),
        stream("-p", "x", "--model", "echostream", "--temperature", "inf"),
        stream("-p", "x", "--model", "echostream", "--temperature", "-inf"),
        stream("-p", "x", "--model", "echostream", "--temperature", "1e400"),
        sess("status"),
    ]),
    ("max tokens outside 64 bits", [
        chat("-p", "x", "--model", "echo", "--max-tokens", "9223372036854775808"),
        chat("-p", "x", "--model", "echo", "--max-tokens", "123456789012345678901234567890"),
        chatj("-p", "x", "--model", "echo", "--max-tokens", "-9223372036854775809"),
        stream("-p", "x", "--model", "echostream", "--max-tokens", "123456789012345678901234567890"),
        streamj("-p", "x", "--model", "echostream", "--max-tokens", "-123456789012345678901234567890"),
        sess("status"),
    ]),
    ("chat errors", [
        chat("-p", "x", "--model", "missing"),
        chatj("-p", "x", "--model", "missing"),
        chat("-p", "x", "--model", "badjson"),
        chatj("-p", "x", "--model", "badjson"),
        chat("-p", "x", "--model", "nondict"),
        chat("-p", "x", "--model", "server500"),
        chatj("-p", "x", "--model", "server500"),
        ["--api-key", "http401", "chat", "-p", "x"],
        ["--api-key", "http401", "--json", "chat", "-p", "x"],
        ["--api-key", "http500", "chat", "-p", "x", "--json"],
        ["chat", "-p", "x"],
        ["--json", "chat", "-p", "x"],
        ["--api-key", "", "chat", "-p", "x"],
        ("env", {"NOVITA_API_KEY": ""}), ["chat", "-p", "x"],
        ("env", {"NOVITA_API_KEY": "env-key"}), ["chat", "-p", "x", "--model", "echo"],
        ["--api-key", "cli-key", "chat", "-p", "x", "--model", "echo"],
        ("env", {"NOVITA_API_KEY": ""}), ["--api-key", "cli-key", "chat", "-p", "x", "--model", "echo"],
    ]),
    ("stream", [
        stream("-p", "hola"),
        streamj("-p", "hola"),
        stream("-p", "x", "--model", "echostream"),
        streamj("-p", "x", "--model", "echostream"),
        stream("-p", "x", "--model", "ssebad"),
        streamj("-p", "x", "--model", "ssebad"),
        stream("-p", "x", "--model", "ssedone"),
        stream("-p", "x", "--model", "ssecrlf"),
        stream("-p", "x", "--model", "ssenel"),
        stream("-p", "x", "--model", "sseansi"),
        streamj("-p", "x", "--model", "sseansi"),
        stream("-p", "x", "--model", "echostream", "--temperature", "0.25", "--max-tokens", "7"),
        stream("-p", "x", "--model", "echostream", "--temperature", "-2", "--max-tokens", "-1"),
        sess("status"),
    ]),
    ("stream errors", [
        stream("-p", "x", "--model", "ssemidempty"),
        stream("-p", "x", "--model", "sseempty"),
        stream("-p", "x", "--model", "ssenumber"),
        stream("-p", "x", "--model", "missing"),
        streamj("-p", "x", "--model", "missing"),
        ["--api-key", "http401", "stream", "-p", "x"],
        ["--api-key", "http401", "--json", "stream", "-p", "x"],
        ["--api-key", "http500", "stream", "-p", "x"],
        ["stream", "-p", "x"],
        ["--json", "stream", "-p", "x"],
        stream("-p", "x", "--model", "ssebad", "--temperature", "bad"),
    ]),
    ("models", [
        models(), modelsj(),
        ("env", {"NOVITA_API_KEY": "http401"}), models(), modelsj(),
        ("env", {"NOVITA_API_KEY": "http500"}), models(),
        ("env", {"NOVITA_API_KEY": "junk"}), models(),
        ("env", {"NOVITA_API_KEY": "nondict"}), models(),
        ("env", {"NOVITA_API_KEY": "nodata"}), models(),
        ("env", {"NOVITA_API_KEY": "dictdata"}), models(),
        ("env", {"NOVITA_API_KEY": "listitem"}), models(),
        ("env", {"NOVITA_API_KEY": ""}), ["models"], ["--json", "models"],
        ["--api-key", "http500", "models"],
    ]),
    ("test", [
        ["test"], test(), testj(),
        ["--api-key", "sk-test", "test", "--model", "echo"],
        ["--json", "--api-key", "sk-test", "test", "--model", "echo"],
        ["--api-key", "sk-test", "--model", "echo", "test", "--model", "echo2"],
        ("env", {"NOVITA_API_KEY": "sk-env"}), ["test", "--model", "echo"],
        ["test", "--model", "missing"],
        ["test", "--model", "server500"],
        ["--json", "test", "--model", "missing"],
    ]),
    ("non-ascii api key", [
        ("env", {"NOVITA_API_KEY": "clave-ñ"}), ["test", "--model", "echo"],
        ["--api-key", "clave-ñandú", "--json", "chat", "-p", "x", "--model", "echo"],
        ["--api-key", "clave-ú", "stream", "-p", "x", "--model", "echostream"],
        ("env", {"NOVITA_API_KEY": ""}),
        cfg("set", "api_key", "config-ñandú"),
        ["models"],
        ("env", {"NOVITA_API_KEY": "env-ñ"}), ["models"],
    ]),
    ("non-ascii key before other errors", [
        ("env", {"NOVITA_API_KEY": NON_ASCII, "NOVITA_API_BASE": RECORD_BASE}),
        na_args("chat", False, ("-p", "x", "--model", "echo", "--temperature", "nan")),
        na_args("chat", True, ("-p", "x", "--model", "echo", "--temperature", "nan")),
        na_args("stream", False, ("-p", "x", "--model", "echostream", "--temperature", "nan")),
        na_args("stream", True, ("-p", "x", "--model", "echostream", "--temperature", "nan")),
        home_file(".cli-anything-novita/session.json", '{"messages": [{"role": "user", "content": 1e400}], "history": []}'),
        na_args("chat", False, ("-p", "x", "--model", "echo")),
        na_args("chat", True, ("-p", "x", "--model", "echo")),
        na_args("stream", False, ("-p", "x", "--model", "echostream")),
        na_args("stream", True, ("-p", "x", "--model", "echostream")),
        home_file(".cli-anything-novita/session.json", '{"messages": [], "history": []}'),
        *address_pairs(),
    ]),
    ("config", [
        cfg("path"), cfgj("path"),
        cfg("get"), cfgj("get"), cfg("get", "api_key"), cfgj("get", "api_key"), cfg("get", ""),
        cfg("set", "api_key", "short"),
        cfg("set", "api_key", "sk-1234567890abcd"),
        cfg("get", "api_key"), cfgj("get", "api_key"), cfg("get"), cfgj("get"),
        cfg("set", "api_key", "ñandú12345"),
        cfg("get", "api_key"), cfgj("get", "api_key"),
        cfg("set", "api_key", "ñandú123456"),
        cfg("get", "api_key"), cfgj("get", "api_key"),
        cfg("set", "api_key", "ñandú12345"),
        cfg("set", "default_model", "deepseek/deepseek-v3.2"),
        cfg("get", "default_model"), cfg("get", "unknown"),
        cfg("delete", "default_model"), cfg("delete", "default_model"),
        cfg("get"), cfgj("get"),
        cfg("delete", "api_key"), cfg("get"), cfgj("get"),
        cfg("set", "api_key", "a"),
    ]),
    ("home trailing slash", [
        ("sh", f'HOME="$HOME/" "{RUN}" config path > slash-path.txt 2>&1; echo rc=$? >> slash-path.txt'),
        ("sh", f'HOME="$HOME/" "{RUN}" session status > slash-status.txt 2>&1; echo rc=$? >> slash-status.txt'),
        ("sh", f'HOME="$HOME/" "{RUN}" config set api_key x > slash-set.txt 2>&1; echo rc=$? >> slash-set.txt'),
    ]),
    ("config file permissions", [
        cfg("set", "api_key", "sk-new"),
        mode_600(".config/cli-anything-novita/config.json"),
        home_file(".config/cli-anything-novita/config.json", '{"api_key": "sk-old"}'),
        ("sh", "chmod 644 ../home/.config/cli-anything-novita/config.json"),
        cfg("set", "api_key", "sk-prev"),
        mode_600(".config/cli-anything-novita/config.json"),
        ("sh", "chmod 644 ../home/.config/cli-anything-novita/config.json && mv ../home/.config/cli-anything-novita/config.json ../home/.config/cli-anything-novita/real.json && ln -s real.json ../home/.config/cli-anything-novita/config.json"),
        cfg("set", "api_key", "sk-link"),
        ("sh", "test -L ../home/.config/cli-anything-novita/config.json"),
        mode_600(".config/cli-anything-novita/config.json"),
        mode_600(".config/cli-anything-novita/real.json"),
        cfg("get", "api_key"),
    ]),
    ("config self-symlink", [
        ("sh", "mkdir -p ../home/.config/cli-anything-novita && ln -s config.json ../home/.config/cli-anything-novita/config.json"),
        cfg("get"), cfg("set", "api_key", "x"), cfg("get", "api_key"), cfg("path"),
    ]),
    ("session self-symlink", [
        ("sh", "mkdir -p ../home/.cli-anything-novita && ln -s session.json ../home/.cli-anything-novita/session.json"),
        sess("status"), sess("clear"), sess("status"), chat("-p", "x", "--model", "echo"), sess("status"),
    ]),
    ("config broken files", [
        home_file(".config/cli-anything-novita/config.json", "{"),
        cfg("get"), cfg("set", "api_key", "x"), cfg("get"),
    ]),
    ("config non-object file", [
        home_file(".config/cli-anything-novita/config.json", "[1, 2]"),
        cfg("get"), cfgj("get"), cfg("get", "api_key"), cfg("delete", "api_key"),
    ]),
    ("config invalid utf8", [
        ("sh", "mkdir -p ../home/.config/cli-anything-novita && printf '\\377\\376' > ../home/.config/cli-anything-novita/config.json"),
        cfg("get"), cfg("set", "api_key", "x"),
    ]),
    ("config read-only and link", [
        cfg("set", "api_key", "sk-1234567890"),
        ("sh", "chmod 444 ../home/.config/cli-anything-novita/config.json"),
        cfg("set", "api_key", "otra"),
        cfg("get", "api_key"),
        ("sh", "chmod 644 ../home/.config/cli-anything-novita/config.json && mv ../home/.config/cli-anything-novita/config.json ../home/.config/cli-anything-novita/real.json && ln -s real.json ../home/.config/cli-anything-novita/config.json"),
        cfg("set", "default_model", "m"),
        cfg("get"), cfgj("path"),
    ]),
    ("session seeded history", [
        home_file(".cli-anything-novita/session.json", '{\n  "messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}],\n  "history": [{"command": "c1", "result": {"ok": true}, "timestamp": "2026-01-01 00:00:00"}, {"command": "c2", "result": {}, "timestamp": "2026-01-02 00:00:00"}, {"command": "c3", "result": {"x": [1, "ñ"]}, "timestamp": "2026-01-03 00:00:00"}]\n}'),
        sess("status"), sessj("status"),
        sess("history"), sessj("history"),
        sess("history", "--limit", "0"), sess("history", "--limit", "1"), sess("history", "--limit", "2"),
        sess("history", "--limit", "100"), sess("history", "--limit", "-1"), sess("history", "--limit", "-100"),
        sess("history", "--limit", "999999999999999999999999"), sess("history", "--limit", "-999999999999999999999999"),
        sessj("history", "--limit", "0"), sessj("history", "--limit", "-1"),
        sess("status"),
    ]),
    ("session broken files", [
        home_file(".cli-anything-novita/session.json", "{"),
        sess("status"), sess("history"), sess("history", "--json"),
        sess("clear"), sess("status"),
        ("sh", "printf '%s' '[]' > ../home/.cli-anything-novita/session.json"),
        sess("status"), sessj("status"),
    ]),
    ("session clear and read-only", [
        sess("clear"), sessj("clear"), sess("status"),
        chat("-p", "hola", "--model", "echo"),
        sess("status"),
        ("sh", "chmod 444 ../home/.cli-anything-novita/session.json"),
        chat("-p", "otra", "--model", "echo"),
        stream("-p", "otra", "--model", "ssedone"),
        sess("status"),
    ]),
    ("session clear broken files", [
        home_file(".cli-anything-novita/session.json", "[1]"),
        sess("clear"), sessj("clear"),
        ("sh", "printf '\377\376' > ../home/.cli-anything-novita/session.json"),
        sess("clear"), sessj("clear"),
        sess("status"),
    ]),
    ("session write-only file", [
        home_file(".cli-anything-novita/session.json", '{"messages": [{"role": "user", "content": "viejo"}], "history": []}'),
        ("sh", "chmod 200 ../home/.cli-anything-novita/session.json"),
        sess("status"), sess("history"),
        chat("-p", "x", "--model", "echo"),
        stream("-p", "x", "--model", "ssedone"),
        sess("clear"),
        sess("status"),
        ("sh", "chmod 600 ../home/.cli-anything-novita/session.json"),
        sess("status"),
    ]),
    ("session odd shapes", [
        home_file(".cli-anything-novita/session.json", '{"messages": {"a": 1}, "history": "abcd"}'),
        sess("status"),
        sess("history", "--limit", "2"),
        chat("-p", "x", "--model", "echo"),
        sess("status"),
    ]),
    ("config key precedence", [
        cfg("set", "api_key", "configkey"),
        chat("-p", "x", "--model", "echo"),
        ["test", "--model", "echo"],
        ["models"],
        ["--api-key", "other", "models"],
        ("env", {"NOVITA_API_KEY": "envkey"}), chat("-p", "x", "--model", "echo"),
        ("env", {"NOVITA_API_KEY": ""}), ["--api-key", "clikey", "chat", "-p", "x", "--model", "echo"],
        ["--api-key", "", "chat", "-p", "x", "--model", "echo"],
        ("env", {"NOVITA_API_KEY": "envkey"}), ["--api-key", "", "chat", "-p", "x", "--model", "echo"],
        ("env", {"NOVITA_API_KEY": ""}), ["--api-key", "other", "test", "--model", "echo"],
        cfg("delete", "api_key"),
        ["--api-key", "", "chat", "-p", "x"],
        ["test"], ["models"],
        ("env", {"NOVITA_API_KEY": "envkey"}), ["--api-key", "ignored", "models"],
    ]),
    ("config non-string key", [
        home_file(".config/cli-anything-novita/config.json", '{"api_key": 5, "default_model": "m"}'),
        cfg("get", "default_model"), cfg("get", "unknown"),
        cfg("get", "api_key"), cfg("get"), cfgj("get"),
        cfgj("set", "default_model", "nuevo"), cfg("get", "default_model"),
        cfg("set", "api_key", "x"), cfg("get", "api_key"), cfg("get"), cfgj("get"),
    ]),
    ("config null api key", [
        home_file(".config/cli-anything-novita/config.json", '{"api_key": null, "default_model": ""}'),
        cfg("get", "api_key"), cfgj("get", "api_key"), cfg("get", "default_model"),
        cfg("get"), cfgj("get"),
        cfg("set", "api_key", ""),
        cfg("get", "api_key"), cfg("get"), cfgj("get"),
    ]),
    ("config list api key", [
        home_file(".config/cli-anything-novita/config.json", '{"api_key": [1, 2]}'),
        cfg("get", "api_key"), cfgj("get", "api_key"), cfg("get"), cfgj("get"),
    ]),
    ("config long list api key", [
        home_file(".config/cli-anything-novita/config.json", '{"api_key": [1,2,3,4,5,6,7,8,9,10,11]}'),
        cfg("get", "api_key"), cfgj("get", "api_key"), cfg("get"), cfgj("get"),
    ]),
    ("config directory and permissions", [
        ("sh", "mkdir -p ../home/.config/cli-anything-novita/config.json"),
        cfg("get"), cfg("get", "api_key"), cfg("delete", "api_key"), cfg("path"),
        cfg("set", "api_key", "x"),
        ("sh", "rmdir ../home/.config/cli-anything-novita/config.json && chmod 555 ../home/.config/cli-anything-novita"),
        cfg("set", "api_key", "x"),
        ("sh", "chmod 755 ../home/.config/cli-anything-novita"),
        cfg("set", "api_key", "fine"), cfg("get", "api_key"),
    ]),
    ("session directory and odd shapes", [
        ("sh", "mkdir -p ../home/.cli-anything-novita/session.json"),
        sess("status"), sess("history"), sess("clear"),
        ("sh", "rmdir ../home/.cli-anything-novita/session.json"),
        home_file(".cli-anything-novita/session.json", '{"messages": "ab", "history": []}'),
        chat("-p", "x", "--model", "echo"),
        home_file(".cli-anything-novita/session.json", '{"messages": 5, "history": []}'),
        sess("status"),
        home_file(".cli-anything-novita/session.json", '{"messages": [], "history": {"a": 1}}'),
        sess("history"), sess("history", "--limit", "2"),
        home_file(".cli-anything-novita/session.json", '{"messages": [1], "history": []}'),
        chat("-p", "x", "--model", "echo"), sess("status"),
    ]),
    ("non-finite saved message", [
        home_file(".cli-anything-novita/session.json", '{"messages": [{"role": "user", "content": 1e400}], "history": []}'),
        chat("-p", "x", "--model", "echo"), chatj("-p", "x", "--model", "echo"),
        stream("-p", "x", "--model", "echostream"), streamj("-p", "x", "--model", "echostream"),
        sess("status"),
    ]),
    ("big numbers and floats", [
        chat("-p", "x", "--model", "bigint"),
        chatj("-p", "x", "--model", "bigint"),
        chat("-p", "x", "--model", "usage"),
    ]),
    ("base trailing slashes", [
        ("env", {"NOVITA_API_BASE": f"http://127.0.0.1:{PORT}/openai///"}), chat("-p", "x", "--model", "echo"),
        ("env", {"NOVITA_API_BASE": f"http://127.0.0.1:{PORT}/openai"}), chatj("-p", "x", "--model", "echo"),
        ("env", {"NOVITA_API_BASE": f"http://127.0.0.1:{PORT}/openai//"}), ["models"],
    ]),
    ("server absent", [
        ("env", {"NOVITA_API_BASE": "http://127.0.0.1:1/openai"}),
        chat("-p", "x"), chatj("-p", "x"),
        ("env", {"NOVITA_API_KEY": "sk"}), ["test"], ["--json", "test"],
        ("env", {"NOVITA_API_BASE": "ftp://127.0.0.1:1/openai"}), chat("-p", "x"), ["--json", "chat", "-p", "x"],
        ("env", {"NOVITA_API_BASE": ""}), chat("-p", "x"), ["--json", "chat", "-p", "x"],
    ]),
    ("ctrl-c aborts a chat and a stream", [
        ("write", "ctrl_chat.py", CTRL_CHAT),
        ("sh", f'"{sys.executable}" ctrl_chat.py chat.txt'),
        ("write", "ctrl_stream.py", CTRL_STREAM),
        ("sh", f'"{sys.executable}" ctrl_stream.py stream.txt'),
    ]),
    ("ctrl-c ignored at start does not abort", [
        ("write", "ign_chat.py", IGN_CHAT),
        ("sh", f'"{sys.executable}" ign_chat.py ignchat.txt'),
        ("write", "ign_stream.py", IGN_STREAM),
        ("sh", f'"{sys.executable}" ign_stream.py ignstream.txt'),
    ]),
    ("ctrl-c aborts test and models", [
        ("write", "ctrl_test.py", CTRL_TEST),
        ("sh", f'"{sys.executable}" ctrl_test.py ctrltest.txt'),
        ("write", "ctrl_models.py", CTRL_MODELS),
        ("sh", f'"{sys.executable}" ctrl_models.py ctrlmodels.txt'),
    ]),
    ("ctrl-c while saving a session", [
        ("write", "save_cut.py", SAVE_CUT),
        ("sh", f'"{sys.executable}" save_cut.py'),
    ]),
    ("ctrl-c while saving config", [
        ("write", "config_cut.py", CONFIG_CUT),
        ("sh", f'"{sys.executable}" config_cut.py'),
    ]),
    ("ctrl-c while printing big output", [
        ("write", "big_cut.py", BIG_CUT),
        ("sh", f'"{sys.executable}" big_cut.py'),
    ]),
    ("error order combinations", [
        ["chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ["--json", "chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ["stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["stream", "-p", "x", "--model", "echostream", "--temperature", "inf"],
        ["--json", "stream", "-p", "x", "--model", "echostream", "--temperature", "1e400"],
        ["stream", "-p", "x", "--model", "echostream", "--temperature", "nan", "--max-tokens", "123456789012345678901234567890"],
        ["--json", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan", "--max-tokens", "123456789012345678901234567890"],
        ["chat", "-p", "x", "--model", "echo", "--max-tokens", "-9223372036854775809"],
        ("env", {"NOVITA_API_BASE": "ftp://127.0.0.1:1/openai"}),
        ["chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ["--json", "chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ["stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ("env", {"NOVITA_API_BASE": BASE}),
        home_file(".config/cli-anything-novita/config.json", "{"),
        ["chat", "-p", "x", "--model", "echo"],
        ["--json", "stream", "-p", "x", "--model", "echostream"],
        ("sh", "mkdir -p ../home/.config/cli-anything-novita && printf '\\377\\376' > ../home/.config/cli-anything-novita/config.json"),
        ["chat", "-p", "x", "--model", "echo"],
        ["--json", "chat", "-p", "x", "--model", "echo"],
        ["stream", "-p", "x", "--model", "echostream"],
        ["--json", "stream", "-p", "x", "--model", "echostream"],
        home_file(".config/cli-anything-novita/config.json", "[1, 2]"),
        ["chat", "-p", "x", "--model", "echo"],
        ["--json", "stream", "-p", "x", "--model", "echostream"],
        ("sh", "printf '%s' '{}' > ../home/.config/cli-anything-novita/config.json"),
        ("sh", "mkdir -p ../home/.cli-anything-novita && printf '\\377\\376' > ../home/.cli-anything-novita/session.json"),
        ["chat", "-p", "x", "--model", "echo"],
        ["--json", "chat", "-p", "x", "--model", "echo"],
        ["stream", "-p", "x", "--model", "echostream"],
        ["--json", "stream", "-p", "x", "--model", "echostream"],
        home_file(".cli-anything-novita/session.json", "[1]"),
        ["chat", "-p", "x", "--model", "echo"],
        ["--json", "stream", "-p", "x", "--model", "echostream"],
        home_file(".cli-anything-novita/session.json", '{"messages": 5, "history": []}'),
        ["chat", "-p", "x", "--model", "echo"],
        ["--json", "stream", "-p", "x", "--model", "echostream"],
        home_file(".cli-anything-novita/session.json", "{"),
        ["chat", "-p", "x", "--model", "echo"],
        ["--json", "stream", "-p", "x", "--model", "echostream"],
        ("sh", "printf '\\377\\376' > ../home/.cli-anything-novita/session.json"),
        ["--api-key", "clave-ñ", "chat", "-p", "x", "--model", "echo"],
        ["--json", "--api-key", "clave-ñ", "stream", "-p", "x", "--model", "echostream"],
        home_file(".cli-anything-novita/session.json", "[1]"),
        ["--api-key", "clave-ñ", "chat", "-p", "x", "--model", "echo"],
        ["--json", "--api-key", "clave-ñ", "stream", "-p", "x", "--model", "echostream"],
        home_file(".cli-anything-novita/session.json", '{"messages": [{"role": "user", "content": 1e400}], "history": []}'),
        ["--api-key", "sk-test", "chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        home_file(".cli-anything-novita/session.json", '{"messages": [{"role": "user", "content": -1e400}], "history": []}'),
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        home_file(".cli-anything-novita/session.json", '{"messages": [], "history": []}'),
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan", "--max-tokens", "123456789012345678901234567890"],
        ["--json", "--api-key", "sk-test", "chat", "-p", "x", "--model", "echo", "--temperature", "nan", "--max-tokens", "-9223372036854775809"],
        ("env", {"NOVITA_API_BASE": "ftp://127.0.0.1:1/openai"}),
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--api-key", "sk-test", "chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ("env", {"NOVITA_API_BASE": "http://127.0.0.1:1/openai"}),
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ("env", {"NOVITA_API_BASE": ""}),
        ["--api-key", "sk-test", "chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "chat", "-p", "x", "--model", "echo", "--temperature", "nan"],
        ("env", {"NOVITA_API_BASE": BASE}),
        home_file(".cli-anything-novita/session.json", '{"messages": [{"role": "user", "content": 1e400}], "history": []}'),
        ("env", {"NOVITA_API_BASE": "ftp://127.0.0.1:1/openai"}),
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream"],
        ("env", {"NOVITA_API_BASE": "http://127.0.0.1:1/openai"}),
        ["--json", "--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream"],
        ("env", {"NOVITA_API_BASE": BASE}),
        ("env", {"NOVITA_API_BASE": "ftp://127.0.0.1:1/openai"}),
        ["test", "--model", "echo"],
        ["--json", "test", "--model", "echo"],
        ["models"],
        ["--json", "models"],
        ("env", {"NOVITA_API_BASE": BASE}),
        ("sh", "printf '\\377\\376' > ../home/.config/cli-anything-novita/config.json"),
        ["test", "--model", "echo"],
        ["--json", "models"],
        ("sh", "printf '%s' '{}' > ../home/.config/cli-anything-novita/config.json"),
    ]),
    ("error order with bad base in stream", [
        ("env", {"NOVITA_API_BASE": ""}),
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ("env", {"NOVITA_API_BASE": BASE}),
    ]),
    ("httpx base with nan in stream", [
        ("env", {"NOVITA_API_BASE": "httpx://127.0.0.1:1/openai"}),
        ["--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
        ["--json", "--api-key", "sk-test", "stream", "-p", "x", "--model", "echostream", "--temperature", "nan"],
    ]),
    ("--describe", [["--describe"]]),
    ("interactive mode", [[], ["repl"]]),
]

def check_error_order_url(python, blood):
    pl, pf = python
    bl, bf = blood
    if len(pl) != 2 or len(bl) != 2:
        return False
    if pl[0][1] != 1 or bl[0][1] != 1 or pl[1][1] != 1 or bl[1][1] != 1:
        return False
    if "Invalid URL" not in pl[0][3] or "No scheme supplied" not in pl[0][3]:
        return False
    if bl[0][2] != "" or bl[0][3] != "Error: Streaming Novita API error: invalid URL\n":
        return False
    if "No scheme supplied" not in pl[1][2] or '"type": "RuntimeError"' not in pl[1][2]:
        return False
    try:
        err = json.loads(bl[1][2])
    except ValueError:
        return False
    if bl[1][3] != "" or err != {"error": "Streaming Novita API error: invalid URL", "type": "RuntimeError"}:
        return False
    if any(n.endswith("session.json") for n in bf) or any(n.endswith("session.json") for n in pf):
        return False
    return True

ACCEPTED = {
    "--describe": ("Blood answers --describe with its own description", answers_describe("cli-anything-novita", [
        "chat", "config delete", "config get", "config path", "config set", "models",
        "session clear", "session history", "session status", "stream", "test",
    ])),
    "interactive mode": ("the interactive mode is not ported", interactive_not_ported("cli-anything-novita")),
    "non-ascii api key": ("Blood refuses non-ASCII API keys before any request", check_non_ascii_key),
    "non-ascii key before other errors": ("Blood refuses a non-ASCII API key before every other error, in every command", check_non_ascii_before_other_errors),
    "error order with bad base in stream": ("Blood reports the bad URL before JSON serialization; it differs only in the shared net wording", check_error_order_url),

    "ctrl-c while saving a session": ("Blood finishes the save and leaves no temporary file", check_save_cut),
    "ctrl-c while saving config": ("Blood finishes the save and leaves no temporary file", check_save_config),
}

IO = {
    "plain": ["config", "path"], "json": ["--json", "config", "path"], "bad": ["chat", "-p", "x"],
    "own": [
        {"name": "stream stdout /dev/full", "args": ["stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "full", "exit": 120},
        {"name": "stream stdout closed pipe", "args": ["stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "closed", "exit": 1},
        {"name": "stream json stdout /dev/full", "args": ["--json", "stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "full", "exit": 120},
        {"name": "stream json stdout closed pipe", "args": ["--json", "stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "closed", "exit": 1},
        {"name": "models stdout /dev/full", "args": ["models"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "full", "exit": 120},
        {"name": "models stdout closed pipe", "args": ["models"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "closed", "exit": 1},
        {"name": "error json stdout closed pipe", "args": ["--json", "chat", "-p", "x"], "out": "closed", "exit": 1},
        {"name": "error plain stderr closed pipe", "args": ["chat", "-p", "x"], "err": "closed", "exit": 120},
        {"name": "error plain stderr /dev/full", "args": ["chat", "-p", "x"], "err": "full", "exit": 120},
        {"name": "error json stdout /dev/full", "args": ["--json", "chat", "-p", "x"], "out": "full", "exit": 120},
        {"name": "config set stdout /dev/full", "args": ["config", "set", "api_key", "x"], "out": "full", "exit": 120},
        {"name": "config set stdout closed pipe", "args": ["config", "set", "api_key", "x"], "out": "closed", "exit": 1},
        {"name": "chat stdout /dev/full", "args": ["--api-key", "sk-test", "chat", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE}, "out": "full", "exit": 120},
        {"name": "chat stdout closed pipe", "args": ["--api-key", "sk-test", "chat", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE}, "out": "closed", "exit": 1},
    ],
}
