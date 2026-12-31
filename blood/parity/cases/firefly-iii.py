"""Every command against parity/fake_firefly-iii.py."""
import atexit, json, pathlib, urllib.parse, urllib.request
from _server import start
from _checks import answers_describe
from tmpdir import mkdtemp

PORT = start("fake_firefly-iii.py")
U = f"http://127.0.0.1:{PORT}"
SERIAL = True
ENV = {"FIREFLY_III_BASE_URL": U, "FIREFLY_III_PAT": "testtoken"}
both = lambda *a: [list(a), ["--json", *a]]

def ctl(path):
    return ("call", lambda: urllib.request.urlopen(U + path).read())
RESET = ctl("/_reset")
def mode(**q):
    return ctl("/_mode?" + urllib.parse.urlencode(q))
import socket, subprocess, sys as _sys, time
def start_with():
    with socket.socket() as sk: sk.bind(("127.0.0.1", 0)); port = sk.getsockname()[1]
    p = subprocess.Popen([_sys.executable, str(pathlib.Path(__file__).resolve().parent.parent / "fake_firefly-iii.py"), str(port)])
    atexit.register(p.kill)
    for _ in range(200):
        try: socket.create_connection(("127.0.0.1", port), 0.1).close(); return port
        except OSError: time.sleep(0.03)
    raise RuntimeError("server did not start")
OTHER = start_with()
BLOOD_PATH = str(pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-firefly-iii")
def envbase(base): return [("env", {"FIREFLY_III_BASE_URL": base}), *both("accounts", "list")]

def fetch(name):
    code = "import urllib.request;open(" + repr(name) + ",'wb').write(urllib.request.urlopen(" + repr(U + "/_hits") + ").read())"
    return ("sh", "\"" + __import__('sys').executable + "\" -c " + __import__('shlex').quote(code))

def command_paths():
    text = (pathlib.Path(__file__).resolve().parents[2] / "adapters/firefly-iii/spec.blood").read_text()
    raw = text.split('r####"')[1].split('"####')[0]
    return [n["path"] for n in json.loads(raw)["nodes"] if n["path"] and not n["group"]]

PTY_CONFIRM = r"""import fcntl, json, os, pty, select, signal, struct, subprocess, sys, termios, time
mode, outfile, blood = sys.argv[1], sys.argv[2], sys.argv[3]
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; sys.argv[0]='cli-anything-firefly-iii'; from cli_anything.firefly_iii.firefly_iii_cli import main; main()"]
else:
    cmd = [blood]
args = ["tags", "delete", "--id", "uno"]
env = os.environ.copy(); env["COLUMNS"] = "80"; env["TERM"] = "dumb"
PROMPT = b"Are you sure you want to delete this tag? [y/N]: "
def pty_run(actions):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    attrs = termios.tcgetattr(slave); attrs[3] &= ~termios.ECHO; termios.tcsetattr(slave, termios.TCSANOW, attrs)
    def pre():
        os.setsid(); fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    p = subprocess.Popen(cmd + args, stdin=slave, stdout=slave, stderr=slave, env=env, preexec_fn=pre, close_fds=True, pass_fds=(slave,))
    os.close(slave)
    buf = b""
    def read_some(timeout):
        nonlocal buf
        r, _, _ = select.select([master], [], [], timeout)
        if not r: return b""
        try: chunk = os.read(master, 4096)
        except OSError: return b""
        buf += chunk; return chunk
    def wait_for(needle, count=1, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            if buf.count(needle) >= count: return True
            if not read_some(0.05) and p.poll() is not None:
                read_some(0.05); return buf.count(needle) >= count
        return False
    wait_for(PROMPT, 1, 5)
    for action in actions:
        if isinstance(action, bytes): os.write(master, action)
        else: wait_for(action[0], action[1], 5)
    end = time.time() + 5
    while time.time() < end:
        read_some(0.05)
        if p.poll() is not None:
            while read_some(0.05): pass
            break
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        p.wait(); code = "timeout"
    else: code = p.returncode
    os.close(master)
    return {"code": code, "out": buf.decode("utf-8", "replace")}
if mode == "yes": res = pty_run([b"y\n"])
elif mode == "no": res = pty_run([b"n\n"])
elif mode == "empty": res = pty_run([b"\n"])
elif mode == "invalid": res = pty_run([b"x\n", (b"Error: invalid input", 1), (PROMPT, 2), b"y\n"])
else: res = pty_run([b"y\n"])
open(outfile, "w").write(json.dumps(res, ensure_ascii=False, sort_keys=True))
"""

PTY_INTERACTIVE = r"""import fcntl, json, os, pty, select, signal, struct, subprocess, sys, termios, time
mode, outfile, blood = sys.argv[1], sys.argv[2], sys.argv[3]
if os.environ.get("PYTHONPATH"):
    cmd = [sys.executable, "-c", "import sys; sys.argv[0]='cli-anything-firefly-iii'; from cli_anything.firefly_iii.firefly_iii_cli import main; main()"]
else:
    cmd = [blood]
args = {"plain": [], "json": ["--json"], "repl": ["repl"], "jsonrepl": ["--json", "repl"]}[mode]
env = os.environ.copy(); env["COLUMNS"] = "80"; env["TERM"] = "dumb"
master, slave = pty.openpty()
fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
attrs = termios.tcgetattr(slave); attrs[3] &= ~termios.ECHO; termios.tcsetattr(slave, termios.TCSANOW, attrs)
def pre():
    os.setsid(); fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
p = subprocess.Popen(cmd + args, stdin=slave, stdout=slave, stderr=slave, env=env, preexec_fn=pre, close_fds=True, pass_fds=(slave,))
os.close(slave)
buf = b""
def read_some(timeout):
    global buf
    r, _, _ = select.select([master], [], [], timeout)
    if not r: return b""
    try: chunk = os.read(master, 4096)
    except OSError: return b""
    buf += chunk; return chunk
def wait_for(needle, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if needle in buf: return True
        if not read_some(0.05) and p.poll() is not None:
            read_some(0.05); return needle in buf
    return False
wait_for(b"firefly-iii", 5)
if p.poll() is None:
    try: os.write(master, b"exit\n")
    except OSError: pass
end = time.time() + 5
while time.time() < end:
    read_some(0.05)
    if p.poll() is not None:
        while read_some(0.05): pass
        break
if p.poll() is None:
    try: os.killpg(p.pid, signal.SIGKILL)
    except OSError: pass
    p.wait(); code = "timeout"
else: code = p.returncode
os.close(master)
open(outfile, "w").write(json.dumps({"code": code, "out": buf.decode("utf-8", "replace")}, ensure_ascii=False, sort_keys=True))
"""

ALL_COMMANDS = [
    ["accounts", "list"], ["accounts", "list", "--type", "asset", "--limit", "2", "--page", "3"],
    ["accounts", "list", "--type", "all"],
    ["accounts", "get", "--id", "7"],
    ["accounts", "create", "--name", "Caja ñ", "--type", "asset", "--currency-code", "EUR", "--opening-balance", "10.50",
     "--account-role", "defaultAsset", "--iban", "ES00", "--bic", "BIC", "--account-number", "123", "--notes", "nota"],
    ["accounts", "create", "--name", "x", "--type", "liability"],
    ["accounts", "update", "--id", "7", "--name", "Nuevo", "--opening-balance", "0", "--notes", "n"],
    ["accounts", "delete", "--id", "7", "--yes"],
    ["autocomplete", "accounts", "--query", "q", "--limit", "5", "--date", "2024-02-02", "--types", "asset,expense"],
    ["autocomplete", "bills", "--query", "q", "--limit", "5"],
    ["autocomplete", "budgets", "--query", "q"],
    ["autocomplete", "categories", "--query", "q"],
    ["autocomplete", "currencies", "--query", "q"],
    ["autocomplete", "piggy-banks", "--query", "q"],
    ["autocomplete", "tags", "--query", "q"],
    ["autocomplete", "transactions", "--query", "q"],
    ["autocomplete", "rule-groups", "--query", "q"],
    ["autocomplete", "rules", "--query", "q"],
    ["autocomplete", "recurring", "--query", "q"],
    ["autocomplete", "object-groups", "--query", "q"],
    ["autocomplete", "transaction-types", "--query", "q"],
    ["bills", "list", "--limit", "5", "--page", "2"],
    ["bills", "get", "--id", "3"],
    ["bills", "create", "--name", "Luz", "--amount-min", "1", "--amount-max", "2", "--currency-code", "EUR",
     "--frequency", "weekly", "--start-date", "2024-01-01", "--end-date", "2024-12-31", "--pay-date", "2024-01-02",
     "--payment-date", "2024-01-03", "--notes", "n"],
    ["bills", "update", "--id", "3", "--name", "Luz2", "--amount-min", "2", "--amount-max", "3",
     "--currency-code", "USD", "--frequency", "yearly", "--start-date", "2024-01-01", "--end-date", "2024-02-02",
     "--pay-date", "2024-02-03", "--payment-date", "2024-02-04", "--notes", "m", "--active", "false"],
    ["bills", "delete", "--id", "3", "--yes"],
    ["budgets", "list", "--limit", "5", "--page", "2"], ["budgets", "get", "--id", "4"],
    ["budgets", "create", "--name", "Comida", "--notes", "n"],
    ["budgets", "update", "--id", "4", "--name", "B2", "--notes", "m"],
    ["budgets", "delete", "--id", "4", "--yes"],
    ["budgets", "limits", "--budget-id", "4", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["budgets", "limit-create", "--budget-id", "4", "--amount", "100", "--start", "2024-01-01", "--end", "2024-01-31", "--currency-code", "EUR"],
    ["budgets", "limit-update", "--id", "9", "--amount", "200"],
    ["budgets", "limit-delete", "--id", "9", "--yes"],
    ["categories", "list", "--limit", "5", "--page", "2"], ["categories", "get", "--id", "5"],
    ["categories", "create", "--name", "Gato ñ", "--notes", "n"],
    ["categories", "update", "--id", "5", "--name", "C2", "--notes", "m"],
    ["categories", "delete", "--id", "5", "--yes"],
    ["currencies", "list", "--limit", "5", "--page", "2"], ["currencies", "get", "--id", "6"],
    ["currencies", "create", "--code", "EUR", "--name", "Euro", "--symbol", "€", "--decimal-places", "0", "--enabled", "false"],
    ["currencies", "update", "--id", "6", "--name", "E2", "--symbol", "E", "--decimal-places", "3", "--enabled", "false"],
    ["currencies", "delete", "--id", "6", "--yes"],
    ["currencies", "exchange-rates", "--from", "EUR", "--to", "USD"],
    ["export", "accounts", "--type", "csv"],
    ["export", "transactions", "--start", "2024-01-01", "--end", "2024-01-31", "--accounts", "1,2", "--type", "csv"],
    ["export", "budgets"], ["export", "categories"],
    ["info", "about"], ["info", "status"],
    ["insights", "expense", "--start", "2024-01-01", "--end", "2024-01-31", "--group-by", "tag", "--accounts", "1,2"],
    ["insights", "expense", "--start", "2024-01-01", "--end", "2024-01-31", "--group-by", "bill"],
    ["insights", "income", "--start", "2024-01-01", "--end", "2024-01-31", "--group-by", "revenue", "--accounts", "3"],
    ["insights", "transfer", "--start", "2024-01-01", "--end", "2024-01-31", "--accounts", "1,2"],
    ["insights", "overview", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["piggy-banks", "list", "--limit", "5", "--page", "2"], ["piggy-banks", "get", "--id", "8"],
    ["piggy-banks", "create", "--name", "Hucha", "--account-id", "7", "--target-amount", "100", "--start-date", "2024-01-01", "--notes", "n"],
    ["piggy-banks", "update", "--id", "8", "--name", "H2", "--target-amount", "200", "--start-date", "2024-01-01",
     "--end-date", "2024-12-31", "--notes", "m", "--active", "true"],
    ["piggy-banks", "delete", "--id", "8", "--yes"], ["piggy-banks", "events", "--id", "8"],
    ["piggy-banks", "add-money", "--id", "8", "--amount", "5.5", "--date", "2024-03-03", "--note", "n"],
    ["recurrences", "list", "--limit", "5", "--page", "2"], ["recurrences", "get", "--id", "9"],
    ["recurrences", "create", "--title", "Renta", "--type", "deposit", "--amount", "100", "--currency-code", "EUR",
     "--source-account", "7", "--destination-account", "8", "--frequency", "daily", "--start-date", "2024-01-01",
     "--end-date", "2024-12-31", "--description", "d", "--notes", "n", "--tags", "a, b ,c"],
    ["recurrences", "update", "--id", "9", "--title", "R2", "--type", "transfer", "--amount", "200",
     "--currency-code", "USD", "--source-account", "1", "--destination-account", "2", "--frequency", "yearly",
     "--start-date", "2024-02-01", "--end-date", "2024-03-01", "--description", "e", "--notes", "o", "--tags", "x,y"],
    ["recurrences", "delete", "--id", "9", "--yes"],
    ["rule-groups", "list", "--limit", "5", "--page", "2"], ["rule-groups", "get", "--id", "10"],
    ["rule-groups", "create", "--title", "G", "--description", "d", "--priority", "2"],
    ["rule-groups", "update", "--id", "10", "--title", "G2", "--description", "e", "--priority", "0", "--active", "false"],
    ["rule-groups", "delete", "--id", "10", "--yes"], ["rule-groups", "execute", "--id", "10"],
    ["rules", "list", "--limit", "5", "--page", "2"], ["rules", "get", "--id", "11"],
    ["rules", "create", "--title", "R", "--trigger", "description_contains", "--value", "luz", "--action", "set_category",
     "--action-value", "Luz", "--rule-group-id", "10", "--priority", "3", "--notes", "n"],
    ["rules", "update", "--id", "11", "--title", "R2", "--trigger", "from_account_is", "--value", "1", "--action", "add_tag",
     "--action-value", "x", "--rule-group-id", "2", "--priority", "0", "--notes", "m", "--active", "true"],
    ["rules", "update", "--id", "11", "--trigger", "only"],
    ["rules", "delete", "--id", "11", "--yes"], ["rules", "test", "--id", "11"],
    ["rules", "test", "--id", "11", "--data", '{"a": 1}'], ["rules", "execute", "--id", "11"],
    ["search", "transactions", "--query", "café ñ", "--limit", "5", "--page", "2"],
    ["summary", "default-set", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "account-summary", "--start", "2024-01-01", "--end", "2024-01-31", "--accounts", "1,2"],
    ["summary", "available-budget", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "bill-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "budget-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "category-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "tag-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["summary", "transfer-summary", "--start", "2024-01-01", "--end", "2024-01-31"],
    ["tags", "list", "--limit", "5", "--page", "2"], ["tags", "get", "--id", "uno"],
    ["tags", "create", "--tag", "t", "--description", "d", "--date", "2024-01-01"],
    ["tags", "update", "--id", "uno", "--tag", "t2", "--description", "e", "--date", "2024-01-02"],
    ["tags", "delete", "--id", "uno", "--yes"],
    ["transactions", "list", "--limit", "5", "--page", "2", "--start", "2024-01-01", "--end", "2024-01-31",
     "--type", "deposit", "--source-account", "1", "--destination-account", "2"],
    ["transactions", "get", "--id", "12"],
    ["transactions", "create", "--description", "Café ñ", "--amount", "9.99", "--source-account", "1",
     "--destination-account", "2", "--type", "transfer", "--date", "2024-04-04", "--category", "Comida",
     "--tags", "a, b ,c", "--budget", "B", "--notes", "n"],
    ["transactions", "update", "--id", "12", "--description", "D2", "--amount", "1", "--category", "C", "--tags", "x,y", "--notes", "m"],
    ["transactions", "delete", "--id", "12", "--yes"],
    ["webhooks", "list", "--limit", "5", "--page", "2"], ["webhooks", "get", "--id", "13"],
    ["webhooks", "create", "--title", "W", "--trigger", "create", "--url", "https://x", "--secret", "s",
     "--active", "false", "--events", "ANY", "--events", "TRANSACTION_STORE"],
    ["webhooks", "update", "--id", "13", "--title", "W2", "--trigger", "delete", "--url", "https://y", "--secret", "s2",
     "--active", "true", "--events", "JOURNAL_UPDATE"],
    ["webhooks", "delete", "--id", "13", "--yes"], ["webhooks", "trigger", "--id", "13"],
]

CASES = [
    ("accounts list", both("accounts", "list") + both("accounts", "list", "--type", "asset", "--limit", "2", "--page", "3")
        + both("accounts", "list", "--type", "all") + both("accounts", "list", "--type", "bogus")),
    ("missing config", [("env", {"FIREFLY_III_BASE_URL": "", "FIREFLY_III_PAT": ""}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": U, "FIREFLY_III_PAT": ""}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": "", "FIREFLY_III_PAT": "testtoken"}), *both("accounts", "list")]),
    ("every command", [step for a in ALL_COMMANDS for step in both(*a)]),
    ("response shapes", [step for m in ("shapelist", "shapelistnoattrs", "shapelistbaditem", "shapeempty",
        "shapedict", "shapedictnoattrs", "shapedictbad", "shapemeta", "shapemetaempty", "shapemetabad",
        "shapedictplain", "nulljson", "listjson", "strjson", "numjson", "floatjson", "booljson", "204")
        for step in both("tags", "get", "--id", m)]),
    ("command http errors", [step for m in ("http401", "http404", "http422", "http422nomsg", "http422list",
        "http422bad", "http500", "empty", "badjson") for step in both("tags", "get", "--id", m)]
        + [step for m in ("empty", "badjson", "http500", "http422") for step in both("accounts", "list")] * 0),
    ("validation modes", sum((envbase(f"{U}/{name}") for name in ("m401", "m500", "m422", "m204", "m200bad")), [])
        + [("env", {"FIREFLY_III_BASE_URL": U})]),
    ("authentication and base url", [
        ("env", {"FIREFLY_III_PAT": "badtoken"}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_PAT": "testtoken"}), ["--base-url", U + "///", "accounts", "list"],
        ["--base-url", U, "--pat", "badtoken", "accounts", "list"],
        ["--base-url", U, "--pat", "", "accounts", "list"],
        ["--base-url", "", "accounts", "list"],
    ]),
    ("connection failures", sum((envbase(base) for base in ("http://127.0.0.1:1", "http://127.0.0.1:1/sub",
        "http://127.0.0.1:1?a=b", "HTTP://127.0.0.1:1")), [])
        + [("env", {"FIREFLY_III_BASE_URL": U})]),
    ("cut responses after send", [step for m in ("close", "reset", "garbage", "cutbody")
        for step in both("tags", "get", "--id", m)]),
    ("redirects", [RESET, mode(to=f"http://127.0.0.1:{OTHER}/keyecho"),
        ("env", {"FIREFLY_III_BASE_URL": U + "/redir"}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": U + "/same"}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": U}), RESET, *both("tags", "get", "--id", "same")]),
    ("delete prompts", [("stdin", "y\n"), ["tags", "delete", "--id", "uno"],
        ("stdin", "yes\n"), ["tags", "delete", "--id", "uno"],
        ("stdin", "\n"), ["tags", "delete", "--id", "uno"],
        ("stdin", "n\n"), ["tags", "delete", "--id", "uno"],
        ("stdin", "no\n"), ["tags", "delete", "--id", "uno"],
        ("stdin", " \n"), ["tags", "delete", "--id", "uno"],
        ("stdin", "x\ny\n"), ["tags", "delete", "--id", "uno"],
        ("stdin", "x\n"), ["tags", "delete", "--id", "uno"],
        ("stdin", None), ["tags", "delete", "--id", "uno"],
        ("stdin", "y\n"), ["--json", "tags", "delete", "--id", "uno"],
        ("stdin", "n\n"), ["--json", "tags", "delete", "--id", "uno"],
        ("stdin", None)]),
    ("validation cut after send", [RESET] + sum(([mode(aboutraw=m), *both("accounts", "list")] for m in ("close", "reset", "garbage", "cutbody")), []) + [RESET]),
    ("userinfo base url", [step for base in (U.replace("http://", "http://user:hunter2@"), U.replace("http://", "http://user@")) for step in envbase(base)]
        + [("env", {"FIREFLY_III_BASE_URL": U})]),
    ("invalid base urls", sum((envbase(base) for base in ("not a url", "http://", "http://127.0.0.1:99999",
        "notaurl", "ftp://127.0.0.1:1", " http://127.0.0.1:1", "http://[::1]:1", "http://bad host",
        "http://127.0.0.1:abc", "http://127.0.0.1:-1", "http://127.0.0.1:65536", "https://", "//host")), [])
        + [("env", {"FIREFLY_III_BASE_URL": U})]),
    ("credentials never printed", sum((envbase(base) for base in (
        "http://user:hunter2@127.0.0.1:1", "user:hunter2@127.0.0.1:1", "http://user:hunter2@",
        "http://user:hunter2@127.0.0.1:99999", "http://user:hunter2@127.0.0.1:1/sub", "http://user@127.0.0.1:1")), [])
        + [("env", {"FIREFLY_III_BASE_URL": U})]),
    ("big integers", [*both("accounts", "get", "--id", "123456789012345678901234567890"),
        *both("budgets", "limits", "--budget-id", "999999999999999999999999999"),
        *both("rules", "create", "--title", "r", "--trigger", "t", "--value", "v", "--action", "add_tag",
            "--rule-group-id", "888888888888888888888888", "--priority", "77777777777777777777777"),
        *both("accounts", "list", "--limit", "555555555555555555555555", "--page", "444444444444444444444"),
        *both("piggy-banks", "create", "--name", "p", "--account-id", "333333333333333333333333"),
        *both("currencies", "create", "--code", "C", "--name", "N", "--symbol", "S", "--decimal-places", "222222222222222222222222")]),
    ("integer digit limit", [*both("accounts", "get", "--id", "1" * 4300),
        *both("accounts", "get", "--id", "1" * 4301),
        *both("accounts", "get", "--id", "0" * 4301),
        *both("accounts", "get", "--id", "-" + "1" * 4301),
        *both("accounts", "get", "--id", "1_" * 4301 + "1")]),
    ("non-utf8 env", [("env", {"FIREFLY_III_BASE_URL": U + "/\udcff"}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": U}),
        ("env", {"FIREFLY_III_PAT": "tok\udcff"}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_PAT": "testtoken"}),
        ("env", {"FIREFLY_III_BASE_URL": "http://127.0.0.1:1/\udcff"}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": U})]),
    ("path escaping", [RESET] + sum(([step for step in both("tags", "get", "--id", i) + both("tags", "update", "--id", i, "--tag", "t")
        + both("tags", "delete", "--id", i, "--yes")] for i in ("a/b", "..", ".", "a?b", "a%b", "a#b", "%2e%2e", "a b")), [])
        + [fetch("hits.json")]),
    ("help everywhere", [["--help"], ["accounts", "--help"], ["accounts", "list", "--help"],
        ["rules", "create", "--help"], ["--json", "--help"]]),
    ("describe", [["--describe"]]),
    ("usage errors", [["accounts"], ["nope"], ["accounts", "nope"], ["accounts", "list", "extra"],
        ["accounts", "list", "--type", "bogus"], ["accounts", "list", "--json"], ["accounts", "list", "--limit"],
        ["accounts", "list", "--limit", "x"], ["accounts", "get"], ["accounts", "get", "--id", "x"],
        ["bills", "update", "--id", "1", "--active", "maybe"], ["--preset", "bogus", "accounts", "list"],
        ["--base-url"], ["accounts", "list", "--unknown"], ["accounts", "list", "-z"],
        ("env", {"FIREFLY_III_BASE_URL": "", "FIREFLY_III_PAT": ""}),
        ["accounts", "list", "--type", "bogus"], ["nope"], ["accounts", "nope"], ["--preset", "bogus", "accounts", "list"],
        ("env", {"FIREFLY_III_BASE_URL": U, "FIREFLY_III_PAT": "testtoken"})]),
    ("query and bodies", [RESET,
        ["accounts", "create", "--name", "Café ñ 🗺 & = + % / ?", "--type", "asset", "--notes", "línea\n\t"],
        ["transactions", "create", "--description", "emoji 🗺", "--amount", "1.5", "--source-account", "1", "--tags", " a , ñ , 🗺 "],
        ["search", "transactions", "--query", "a&b=c+d %/ñ 🗺?x#y"],
        ["insights", "expense", "--start", "2024-01-01", "--end", "2024-01-31", "--accounts", "1, 2,3"],
        ["rules", "test", "--id", "5", "--data", '{"x": "ñ"}'],
        ["tags", "get", "--id", "a b"],
        ["accounts", "list", "--limit", "-5", "--page", "0"], fetch("hits.json")]),
    ("pat header errors", [("env", {"FIREFLY_III_PAT": "tok€"}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_PAT": "secret€token"}), *both("accounts", "list"),
        ["--pat", "tok€", "accounts", "list"],
        ("env", {"FIREFLY_III_PAT": "tok\nline"}), *both("accounts", "list"),
        ["--pat", "tok\nline", "accounts", "list"],
        ("env", {"FIREFLY_III_PAT": "testtoken"})]),
    ("delete prompt pty", [("write", "pty_confirm.py", PTY_CONFIRM),
        *[("sh", '"' + __import__('sys').executable + '" pty_confirm.py ' + m + ' pty-' + m + '.json "' + BLOOD_PATH + '"') for m in ("yes", "no", "empty", "invalid")]]),
    ("interactive pty", [("write", "pty_int.py", PTY_INTERACTIVE),
        *[("sh", '"' + __import__('sys').executable + '" pty_int.py ' + m + ' int-' + m + '.json "' + BLOOD_PATH + '"') for m in ("plain", "json", "repl", "jsonrepl")]]),
    ("stdin ignored", [("stdin", "hola ñ\n"), *both("accounts", "list"), ("stdin", None), *both("tags", "get", "--id", "x")]),
]

def _cut_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl): return False
    want = {"close": "CRASH RuntimeError: Request failed: connection closed before the response ended\n",
            "reset": "CRASH RuntimeError: Request failed: connection lost: Connection reset by peer\n",
            "garbage": "CRASH RuntimeError: Request failed: malformed response: bad reply at byte 0\n",
            "cutbody": "CRASH RuntimeError: Request failed: malformed response: unexpected EOF before response body completed\n"}
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != 1 or bc != 1 or po != "" or bo != "": return False
        m = pa[-1]
        if m not in want or be != want[m] or "Cannot connect" in be: return False
        if m == "cutbody":
            if not pe.startswith("CRASH RuntimeError: Request failed: ('Connection broken: IncompleteRead("): return False
        else:
            if not pe.startswith("CRASH RuntimeError: Cannot connect to Firefly III instance: "): return False
    return True

def _val_cut_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 8 or len(bl) != 8: return False
    modes = ["close", "reset", "garbage", "cutbody"]
    want = ["Error: Request failed: connection closed before the response ended\n",
            "Error: Request failed: connection lost: Connection reset by peer\n",
            "Error: Request failed: malformed response: bad reply at byte 0\n",
            "Error: Request failed: malformed response: unexpected EOF before response body completed\n"]
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or pc != 1 or bc != 1 or po != "" or bo != "": return False
        m = modes[i // 2]
        if be != want[i // 2] or "Cannot connect" in be: return False
        if m == "cutbody":
            if not pe.startswith("CRASH requests.exceptions.ChunkedEncodingError: ('Connection broken: IncompleteRead("): return False
        else:
            if not pe.startswith("Error: Cannot connect to Firefly III instance: ") or "Please ensure:" not in pe: return False
    return True

def _credentials_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo or "hunter2" in be or "hunter2" in bo or "user@" in be: return False
        if be != pe.replace("user:hunter2@", "").replace("user@", ""): return False
    return True

def _hits(files):
    for k, v in files.items():
        if k.endswith("/hits.json"): return json.loads(v)
    return None

def _path_escaping_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 48: return False
    ph, bh = _hits(pf), _hits(bf)
    if ph is None or bh is None or len(ph) != len(bh) or len(ph) != 96: return False
    ids = ("a/b", "..", ".", "a?b", "a%b", "a#b", "%2e%2e", "a b")
    exp = []
    for i in ids:
        seg = urllib.parse.quote(i, safe="")
        if seg in (".", ".."): seg = seg.replace(".", "%252E")
        for method in ("GET", "PUT", "DELETE"):
            for _ in range(2): exp.append((method, "/api/v1/tags/" + seg))
    # each command logs two hits: validation /about then the resource request
    pairs = []
    for (method, path) in exp:
        pairs.append(("GET", "/api/v1/about"))
        pairs.append((method, path))
    for i, (phit, bhit) in enumerate(zip(ph, bh)):
        em, ep = pairs[i]
        if phit["method"] != bhit["method"] or bhit["method"] != em: return False
        if bhit["path"] != ep or bhit["raw_path"] != ep or bhit["query"] != "": return False
        for k in ("method", "body", "auth", "accept", "content_type"):
            if phit[k] != bhit[k]: return False
    for step, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or pc != 0 or bc != 0 or pe != be: return False
        phit, bhit = ph[step * 2 + 1], bh[step * 2 + 1]
        if phit["raw_path"] == bhit["raw_path"] and phit["query"] == bhit["query"]:
            if po != bo: return False
        else:
            expect = po.replace(phit["raw_path"], bhit["raw_path"])
            expect = expect.replace("'query': '" + phit["query"] + "'", "'query': '" + bhit["query"] + "'")
            expect = expect.replace('"query": "' + phit["query"] + '"', '"query": "' + bhit["query"] + '"')
            if expect != bo: return False
    return True

def _bool_wording_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl): return False
    quoted = "Recognized values: '', '0', '1', 'f', 'false', 'n', 'no', 'off', 'on', 't', 'true', 'y', 'yes'"
    plain = "Recognized values: , 0, 1, f, false, n, no, off, on, t, true, y, yes"
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if pa == ["bills", "update", "--id", "1", "--active", "maybe"]:
            if quoted not in be or be.replace(quoted, plain) != pe: return False
        elif pe != be: return False
    return True

def _pat_header_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != 8: return False
    base = "Invalid leading whitespace, reserved character(s), or return character(s) in header value"
    bs_n = chr(92) + "n"
    nl = "\n"
    for idx, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or pc != bc or po != bo: return False
        if idx >= 5:
            if be != "CRASH requests.exceptions.InvalidHeader: " + base + nl: return False
            if "tok" in be: return False
            if pe != "CRASH requests.exceptions.InvalidHeader: " + base + ": 'Bearer tok" + bs_n + "line'" + nl: return False
        elif pe != be: return False
    return True

def _interactive_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl or bl or set(pf) != set(bf): return False
    refusal = "\u001b[?12l\u001b[?25hError: interactive mode is not available in this build. Run 'cli-anything-firefly-iii --help' for the commands.\r\n"
    repl_err = "Usage: cli-anything-firefly-iii [OPTIONS] COMMAND [ARGS]...\r\nTry 'cli-anything-firefly-iii --help' for help.\r\n\r\nError: No such command 'repl'.\r\n"
    files = [(k, v) for k, v in pf.items() if k.rsplit("/", 1)[-1].startswith("int-") and k.endswith(".json")]
    if len(files) != 4: return False
    for k, v in files:
        name = k.rsplit("/", 1)[-1]
        py = json.loads(v); bl = json.loads(bf[k])
        if py.get("code") != 0 or "Firefly III CLI" not in py.get("out", "") or "Thank you for using Firefly III CLI, goodbye!" not in py.get("out", ""): return False
        if "\u001b[?12l\u001b[?25h" not in py.get("out", ""): return False
        if bl.get("code") != 2: return False
        want = repl_err if "repl" in name else refusal
        if bl.get("out") != want: return False
    return True

ACCEPTED = {
    "cut responses after send": ("una respuesta cortada después de mandar el pedido se informa como falla del pedido, no como error de conexión", _cut_check),
    "validation cut after send": ("una respuesta cortada en la validación se informa como falla del pedido, no como error de conexión", _val_cut_check),
    "credentials never printed": ("los errores con URL no muestran usuario ni contraseña", _credentials_check),
    "path escaping": ("cada dato de la ruta va escapado como un solo segmento", _path_escaping_check),
    "describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-firefly-iii", command_paths())),
    "usage errors": ("shared kit/click.blood quotes the recognized boolean values where Click lists them unquoted", _bool_wording_check),
    "pat header errors": ("una cabecera inválida se informa sin incluir su valor", _pat_header_check),
    "interactive pty": ("Blood refuses the interactive mode where Python opens its REPL", _interactive_check),
}

IO = {
    "plain": ["accounts", "list"], "json": ["--json", "accounts", "list"], "bad": ["nope"], "env": ENV,
}
