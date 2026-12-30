"""Every WireMock admin command against parity/fake_wiremock.py (the real server is tested apart)."""
import json, pathlib, sys
from _server import start
from _checks import answers_describe

PORT = start("fake_wiremock.py")
H = ["--host", "127.0.0.1", "--port", str(PORT)]
SERIAL = True

def sh(cmd): return ("sh", cmd)
def both(*a): return [H + list(a), ["--json"] + H + list(a)]
RESET = sh(f'curl -s -X POST http://127.0.0.1:{PORT}/__admin/reset > /dev/null')
def seed_stub(body_json):
    return sh(f"curl -s -X POST http://127.0.0.1:{PORT}/__admin/mappings -H 'Content-Type: application/json' -d {body_json!r} > /dev/null")
SEED = seed_stub('{"request":{"method":"GET","url":"/hola"},"response":{"status":200,"body":"hi \u00f1"},"name":"saludo","metadata":{"k":1}}')
HITS = sh(f'curl -s http://127.0.0.1:{PORT}/__hits > hits.txt')

BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-wiremock"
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
        *both("stub", "get", "a/b"),
        *both("stub", "get", "a?b=c"),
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
        sh(f'"{sys.executable}" ctrl.py sigint out-sig.txt "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" ctrl.py sigint-json out-sig-json.txt "{BLOOD}" {PORT}'),
        sh(f'"{sys.executable}" ctrl.py ignored out-ignored.txt "{BLOOD}" {PORT}')]),
]

ACCEPTED = {
    "--describe": ("Blood answers its own description; Python has no such option", answers_describe("cli-anything-wiremock", [
        "record snapshot", "record start", "record status", "record stop", "request count", "request find",
        "request list", "request reset", "request unmatched", "reset", "scenario list", "scenario reset",
        "scenario set", "settings get", "settings version", "shutdown", "status", "stub create", "stub delete",
        "stub get", "stub import", "stub list", "stub quick", "stub reset", "stub save"])),
    **{title: ("non-UTF-8 environment bytes are refused instead of falling back to defaults; neither side sends a request or prints credentials", env_bytes(title, var, env)) for title, var, env in ENV_BYTES},
}

IO = {
    "plain": ["--host", "127.0.0.1", "--port", str(PORT), "status"],
    "json": ["--json", "--host", "127.0.0.1", "--port", str(PORT), "status"],
    "bad": ["nope"],
    "own": [
        {"name": "json error stdout /dev/full", "args": ["--json", "--host", "127.0.0.1", "--port", "1", "stub", "list"], "out": "full", "exit": 120},
        {"name": "json error stdout closed pipe", "args": ["--json", "--host", "127.0.0.1", "--port", "1", "stub", "list"], "out": "closed", "exit": 1},
        {"name": "plain error stderr /dev/full", "args": ["--host", "127.0.0.1", "--port", "1", "stub", "list"], "err": "full", "exit": 120},
        {"name": "plain error stderr closed pipe", "args": ["--host", "127.0.0.1", "--port", "1", "stub", "list"], "err": "closed", "exit": 120},
    ],
}
