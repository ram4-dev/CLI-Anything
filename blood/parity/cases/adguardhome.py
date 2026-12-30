"""Every command against parity/fake_adguardhome.py. Control calls reset/mode the shared server, and the `sh`
steps copy its hit log into the work folder (hits.txt) so parity compares what each version sent."""
import base64, json, os, pathlib, shlex, sys, urllib.parse, urllib.request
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
_HITS_PY = "import urllib.request;open('hits.txt','wb').write(urllib.request.urlopen(" + repr(U + "/_hits") + ").read())"
FETCH = ("sh", shlex.quote(sys.executable) + " -c " + shlex.quote(_HITS_PY))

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

CASES = [
    ("help everywhere", [["--help"]] + [[g, "--help"] for g in GROUPS] + [[c, "--help"] for c in CMDS]
        + [["--help", "server", "status"], ["-h"], ["server", "status", "-h"]]),
    ("usage errors", [["nope"], ["config", "nope"], ["config"], ["server"], ["filter", "toggle"], ["filter", "toggle", "maybe"],
        ["filter", "add"], ["filter", "add", "--url", "u"], ["clients", "add", "--name", "n"], ["blocked-services", "set"],
        ["--port", "abc", "server", "status"], ["--port"], ["--host"], ["--jsn", "config", "show"], ["-x"],
        ["--config"], ["--json"], ["server", "status", "extra"], ["log", "show", "--limit", "x"], ["stats", "config", "--interval", "1.5"],
        ["--port", "1.5", "config", "show"], ["--port", "-1", "config", "show"], ["--port", "0", "config", "show"],
        ["--host", "", "config", "show"], ["--username", "", "config", "show"], ["filter", "toggle", "ON"],
        ["rewrite", "add", "--domain"], ["dhcp", "add-static", "--mac", "a"]]),
    ("every command echoes the request", [RESET, ECHO] + [step for a in ALL_COMMANDS if not a[:2] == ["config", "save"] for step in both(*(H + a))]),
    ("fallbacks and realistic answers", [RESET, PLAIN] + [step for a in ALL_COMMANDS if not a[:2] == ["config", "save"] for step in both(*(H + a))]),
    ("sent bodies with realistic answers", [RESET, ECHO_POST] + [step for a in ALL_COMMANDS if not a[:2] == ["config", "save"] for step in both(*(H + a))]),
]
