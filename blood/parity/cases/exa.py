import atexit, pathlib, shutil, socket, subprocess, sys, time
from _server import start
from _checks import answers_describe, interactive_not_ported
from tmpdir import mkdtemp
PORT = start("fake_exa.py")
BASE = f"http://127.0.0.1:{PORT}"
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_exa.py"
def start_with(*args):
    """Another stand-in for Exa's REST API on its own port, with extra arguments."""
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, str(FAKE), str(port), *map(str, args)])
    atexit.register(p.kill)
    for _ in range(200):
        try: socket.create_connection(("127.0.0.1", port), 0.1).close(); return port
        except OSError: time.sleep(0.03)
    raise RuntimeError("server did not start")
OTHER = start_with()
REDIR = start_with("307", f"{BASE}/requirekey")
BIN = pathlib.Path(mkdtemp("exa-ctrl-"))
atexit.register(shutil.rmtree, BIN, True)
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-exa"
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "exa" / "agent-harness"
RUN = BIN / "run-exa"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  PYTHONPATH="$PYTHONPATH:{HARNESS}" exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-exa'; from cli_anything.exa.exa_cli import main; main()" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
CTRL = r"""import os, signal, subprocess, sys, time
from pathlib import Path
marker = Path("arrived").resolve()
try: marker.unlink()
except FileNotFoundError: pass
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
def ignore_sigint():
    signal.signal(signal.SIGINT, signal.SIG_IGN)
mode = sys.argv[2]
if mode == "json":
    args = ["--json", "search", "slow:" + str(marker)]
elif mode == "body":
    args = ["search", "slowbody:" + str(marker)]
elif mode == "ignored":
    args = ["search", "delay:" + str(marker)]
else:
    args = ["search", "slow:" + str(marker)]
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, preexec_fn=ignore_sigint if mode == "ignored" else default_sigint)
deadline = time.time() + 15
while not marker.exists() and time.time() < deadline:
    time.sleep(0.02)
t0 = time.time()
os.kill(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=5)
    dt = time.time() - t0
except subprocess.TimeoutExpired:
    proc.kill()
    out, err = proc.communicate()
    dt = None
Path(sys.argv[1]).write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\naborted_fast={dt is not None and dt < 2}\n")
""".replace("__RUN__", repr(str(RUN)))
ORDER = r'''import os, subprocess, sys
cases = [("warn", ["search", "warn"], None), ("json", ["--json", "search", "warn"], None),
    ("err", ["search", "warn_noresults"], None), ("errjson", ["--json", "search", "warn_noresults"], None),
    ("status", ["server", "status"], {"EXA_API_KEY": "warnkey"}),
    ("statuserr", ["server", "status"], {"EXA_API_KEY": "warnerrkey"})]
text = ""
for name, args, extra in cases:
    env = dict(os.environ, **(extra or {}))
    p = subprocess.run([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    text += f"---{name} rc={p.returncode}\n" + p.stdout.decode("utf8", "replace")
open("order.txt", "w").write(text)
'''.replace("__RUN__", repr(str(RUN)))
FULLPIPE = r'''import array, fcntl, os, signal, subprocess, sys, termios, time
from pathlib import Path
marker = Path("arrived").resolve()
try: marker.unlink()
except FileNotFoundError: pass
proc = subprocess.Popen([__RUN__, "--json", "search", "big:" + str(marker)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
deadline = time.time() + 15
while not marker.exists() and time.time() < deadline:
    time.sleep(0.02)
pending = array.array("i", [0])
has_proc = os.path.isdir("/proc")
def blocked_writing():
    try:
        state = ""
        for line in open(f"/proc/{proc.pid}/status"):
            if line.startswith("State:"):
                state = line.split()[1]
                break
        wchan = open(f"/proc/{proc.pid}/wchan").read().strip()
        return state in ("S", "D") and wchan not in ("", "0")
    except OSError:
        return False
try:
    capacity = fcntl.fcntl(proc.stdout.fileno(), 1032)
except OSError:
    capacity = None
while proc.poll() is None and time.time() < deadline:
    try: fcntl.ioctl(proc.stdout.fileno(), termios.FIONREAD, pending, True)
    except OSError: pending[0] = 0
    if pending[0] > 0:
        if has_proc:
            if blocked_writing():
                break
        elif capacity is not None and pending[0] >= capacity - 4096:
            break
        elif capacity is None and pending[0] >= 4096:
            break
    time.sleep(0.002)
t0 = time.time()
os.kill(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=5)
    dt = time.time() - t0
except subprocess.TimeoutExpired:
    proc.kill()
    out, err = proc.communicate()
    dt = None
Path("fullpipe.txt").write_text(f"rc={proc.returncode}\nerr={err!r}\naborted_fast={dt is not None and dt < 2}\nnonempty={bool(out)}\n")
'''.replace("__RUN__", repr(str(RUN)))
ENV = {"EXA_API_KEY": "testkey", "EXA_BASE_URL": BASE}
MASKS = [(r"(?m)^.*?(?=cli_anything/exa/(?:core/search\.py:58|utils/exa_backend\.py:51): ExaWarning: )", "")]
both = lambda *a: [list(a), ["--json", *a]]
def env_both(extra, *a):
    return [("env", extra), *both(*a)]
BAD_BODIES = ["emptyobj", "results5", "results1", "cost7", "ent_noid", "ent_props_null", "ent_workforce5",
    "ent_headquarters5", "ent_financials5", "ent_funding5", "ent_webtraffic5", "person_props_null",
    "person_workhist1", "person_workhist5", "person_wh_dates5", "person_wh_company5", "person_edu1",
    "person_edu_dates5", "person_edu_inst5", "person_research5", "person_notable5", "person_notable1", "valid_full"]
def damaged(names):
    steps = []
    for name in names:
        steps += [("env", {"EXA_BASE_URL": f"{BASE}/bad/{name}"}), *both("search", "q"),
            *both("contents", "https://x"), *both("server", "status")]
    return steps

CASES = [
    ("help everywhere", [["--help"], ["search", "--help"], ["contents", "--help"], ["server", "--help"], ["server", "status", "--help"]]),
    ("usage errors", [["search"], ["contents"], ["nope"], ["server"], ["server", "nope"], ["search", "q", "extra"],
        ["search", "q", "--type", "bogus"], ["search", "q", "--content", "bogus"], ["search", "q", "--freshness", "bogus"],
        ["search", "q", "--category", "bogus"], ["search", "q", "-n", "0"], ["search", "q", "-n", "101"], ["search", "q", "--num-results"], ["search", "q", "--include-domains"],
        ["search", "--jsn", "q"], ["search", "q", "-zq"], ["contents", "u", "--content"], ["contents", "u", "--freshness", "bogus"],
        ["contents", "u", "--content", "none"], ["--json", "nope"], ["--jsn", "search", "q"],
        ["search", "q", "--json"], ["contents", "u", "--json"], ["search", "q", "--json=true"], ["search", "q", "-n", "-5"],
        ["search", "q", "--num-results", "-5"], ["-n", "5", "search", "q"]]),
    ("non-integer range wording", [["search", "q", "-n", "x"], ["search", "q", "--num-results", "1.5"]]),
    ("search basic", both("search", "q") + [step for t in ("auto", "fast", "instant", "deep", "deep-reasoning", "DEEP") for step in both("search", "q", "--type", t)]
        + both("search", "q", "-n", "3") + both("search", "q", "--num-results", "1") + both("search", "q", "-n", "100")
        + both("search", "hola ñ 🗺️") + both("search", "") + both("search", "-ñ 🗺️")),
    ("search contents and freshness", [step for m in ("highlights", "text", "summary", "none") for step in both("search", "q", "--content", m)]
        + [step for f in ("smart", "always", "never") for step in both("search", "q", "--freshness", f)]
        + [step for m in ("highlights", "text", "summary") for step in both("search", "q", "--content", m, "--freshness", "never")]),
    ("search filters", [step for c in ("company", "people", "research-paper", "news", "personal-site", "financial-report") for step in both("search", "q", "--category", c)]
        + both("search", "q", "--include-domains", "a.com", "--include-domains", "b.com", "--exclude-domains", "c.com")
        + both("search", "q", "--from", "2024-01-01", "--to", "2024-02-01", "--location", "US")
        + both("search", "q", "--include-domains", "") + both("search", "q", "--location", "")),
    ("contents basic", both("contents", "https://example.com") + both("contents", "https://a.com", "https://b.com")
        + [step for m in ("text", "highlights", "summary") for step in both("contents", "https://a.com", "--content", m)]
        + [step for f in ("smart", "always", "never") for step in both("contents", "https://a.com", "--freshness", f)]
        + [step for m in ("text", "highlights", "summary") for f in ("always", "never") for step in both("contents", "https://a.com", "--content", m, "--freshness", f)]
        + both("contents", "hola ñ 🗺️")),
    ("server status", both("server", "status") + [("env", {"EXA_API_KEY": "badkey"}), *both("server", "status"),
        ("env", {"EXA_API_KEY": ""}), *both("server", "status"), ("env", {"EXA_API_KEY": "   "}), *both("server", "status")]),
    ("missing key search and contents", [("env", {"EXA_API_KEY": ""}), *both("search", "q"), *both("contents", "u"),
        ("env", {"EXA_API_KEY": "   "}), *both("search", "q"), ("env", {"EXA_API_KEY": "  testkey  "}), *both("search", "q")]),
    ("http and body errors", [step for q in ("http500", "http401", "badjson", "longbad", "emptybody", "spaces", "noresults",
        "nullresults", "strresults", "intresults", "bigresults", "resultnum", "badcost", "nullcost") for step in both("search", q)]
        + [step for u in ("http500", "badjson", "emptybody", "noresults", "resultnum") for step in both("contents", u)]),
    ("search warnings", [step for q in ("warn", "warn2", "warnbad", "warnobj", "warnitem", "warnansi", "warn_noresults") for step in both("search", q)]
        + both("contents", "warn")),
    ("server status warnings", [("env", {"EXA_API_KEY": "warnkey"}), *both("server", "status"),
        ("env", {"EXA_API_KEY": "warnerrkey"}), *both("server", "status")]),
    ("warnings before results and errors, raw", [
        ("write", "order.py", ORDER),
        ("sh", f'"{sys.executable}" order.py'),
    ]),
    ("non-utf8 api key", [("env", {"EXA_API_KEY": "key\udcff"}), *both("search", "q"), *both("server", "status")]),
    ("non-utf8 base url stays on the configured server", [
        ("env", {"EXA_BASE_URL": BASE + "/\udcff"}), *both("search", "q"), *both("contents", "https://x"),
        *both("server", "status"),
    ]),
    ("malformed response shapes", [step for q in ("toplist", "topstr", "topnull", "topnum", "ents_str", "ents_int", "ents_item",
        "ents_bad", "ents_ok", "hl_str", "hl_obj") for step in both("search", q)]
        + [step for u in ("toplist", "topstr", "statuses_str", "statuses_int", "statuses_item", "statuses_none", "statuses_ok",
        "ents_str", "ents_item") for step in both("contents", u)]),
    ("server status top-level list", [("env", {"EXA_API_KEY": "topkey"}), *both("server", "status")]),
    *((f"damaged responses table {i + 1}", damaged(BAD_BODIES[i * 6:(i + 1) * 6])) for i in range(4)),
    ("results shapes", both("search", "multi") + both("search", "odd") + both("search", "long")
        + both("contents", "https://multi") + both("contents", "https://odd") + both("contents", "https://empty")),
    ("non-text result fields fail like Python", [step for q in ("nontext_date", "nontext_date_list", "nontext_date_obj",
        "nontext_hl", "nontext_hl_item", "nontext_summary", "nontext_text", "nontext_text_list", "nontext_second")
        for step in both("search", q) + both("contents", q)]),
    ("server absent", [("env", {"EXA_BASE_URL": "http://127.0.0.1:1"}), *both("search", "q"), *both("contents", "https://x"), *both("server", "status")]),
    ("key kept on a same-server redirect", [
        *both("search", "same302"), *both("search", "same307"),
        *both("contents", "same302"), *both("contents", "same307"),
    ]),
    ("the key goes only to the requested server", [
        *both("search", f"hop302:http://127.0.0.1:{OTHER}/keyecho"),
        *both("search", f"hop307:http://127.0.0.1:{OTHER}/keyecho"),
        *both("search", f"hop302:http://127.0.0.1:{OTHER}/requirekey"),
        *both("search", f"hop307:http://127.0.0.1:{OTHER}/requirekey"),
        *both("contents", f"hop302:http://127.0.0.1:{OTHER}/keyecho"),
        *both("contents", f"hop307:http://127.0.0.1:{OTHER}/keyecho"),
        ("env", {"EXA_BASE_URL": f"http://127.0.0.1:{REDIR}"}), *both("server", "status"),
        ("env", {"EXA_BASE_URL": BASE}),
    ]),
    ("ctrl-c aborts slow responses", [
        ("write", "ctrl.py", CTRL),
        ("sh", f'"{sys.executable}" ctrl.py plain.txt search'),
        ("sh", f'"{sys.executable}" ctrl.py json.txt json'),
        ("sh", f'"{sys.executable}" ctrl.py body.txt body'),
    ]),
    ("ctrl-c already ignored at start does not abort", [
        ("write", "ctrl.py", CTRL),
        ("sh", f'"{sys.executable}" ctrl.py ignored.txt ignored'),
    ]),
    ("ctrl-c with stdout blocked on a full pipe", [
        ("write", "fullpipe.py", FULLPIPE),
        ("sh", f'"{sys.executable}" fullpipe.py'),
    ]),
    ("connection errors with credentials and base paths", [
        ("env", {"EXA_BASE_URL": "http://user:hunter2@127.0.0.1:1"}), *both("search", "q"), *both("server", "status"),
        ("env", {"EXA_BASE_URL": "http://user:hunter2@127.0.0.1:1/api/v2"}), *both("search", "q"),
        ("env", {"EXA_BASE_URL": "http://127.0.0.1:1/api/v2"}), *both("contents", "https://x"),
        ("env", {"EXA_BASE_URL": "http://127.0.0.1:1?a=b"}), *both("search", "q"),
        ("env", {"EXA_BASE_URL": "HTTP://127.0.0.1:1"}), *both("search", "q"),
    ]),
    ("connection error with unresolvable host", [
        ("env", {"EXA_BASE_URL": "http://user:s3cret@nonexistent.invalid"}), *both("search", "q"), *both("server", "status"),
    ]),
    ("connection error ipv6", [("env", {"EXA_BASE_URL": "http://[::1]:1"}), ["search", "q"]]),
    ("stdin ignored", [("stdin", "hola ñ\n"), ["--json", "search", "q"], ("stdin", None), ["contents", "https://a"]]),
    ("interactive mode", [[], ["--json"], ["repl"], ["--json", "repl"]]),
    ("--describe", [["--describe"]]),
]

def ipv6_connection_wording(python, blood):
    """Blood's shared HTTP client does not dial IPv6; host, port and url match, only the cause differs."""
    (pl, _), (bl, _) = python, blood
    if len(pl) != len(bl) or len(pl) != 1: return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    if pa != ba or pc != 1 or bc != 1 or po != bo or po != "": return False
    head = "Error: Unexpected error: HTTPConnectionPool(host='::1', port=1): Max retries exceeded with url: /search (Caused by NewConnectionError(\"HTTPConnection(host='::1', port=1): Failed to establish a new connection: "
    tail = "\"))\n"
    exp_py = head + "[Errno 111] Connection refused" + tail
    exp_mac = head + "[Errno 61] Connection refused" + tail
    exp_bl = head + "address family not supported: ::1" + tail
    return pe in (exp_py, exp_mac) and be == exp_bl

def integer_range_wording(python, blood):
    """Only the shared kit's word differs: Click says 'integer range' for a non-integer in an IntRange option."""
    (pl, _), (bl, _) = python, blood
    if len(pl) != len(bl) or len(pl) != 2: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or pc != 2 or po != bo or po != "": return False
        if be != pe.replace(" is not a valid integer range.", " is not a valid integer."): return False
    return True

def key_only_to_requested_server(python, blood):
    """The key is sent only to the requested server (`net.Request.own_headers`). On the same-server redirect both
    sides match; on the hops to another port the replies differ only in the stand-in's key echo."""
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 14 or len(bl) != 14: return False
    reason = 'Request failed with status code 401: {"error": "missing key"}'
    json_reason = reason.replace('"', '\\"')
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if i in (0, 1, 2, 3, 8, 9, 10, 11):  # keyecho after a cross-port 302 or 307
            if (pc, bc, pe, be) != (0, 0, "", ""): return False
            if "key=testkey" not in po or bo != po.replace("key=testkey", "key=None"): return False
        elif i in (4, 6):  # search .../requirekey plain
            if pc != 0 or pe != "" or "key=testkey" not in po: return False
            if bc != 1 or bo != "" or be != f"Error: Unexpected error: {reason}\n": return False
        elif i in (5, 7):  # the same search with --json
            if pc != 0 or pe != "" or "key=testkey" not in po: return False
            if bc != 1 or bo != f'{{"error": "Unexpected error: {json_reason}"}}\n' or be != "": return False
        elif i == 12:  # server status plain after a cross-port redirect
            if pc != 0 or po != "[OK] API key valid — Exa reachable (note: uses 1 search credit)\n" or pe != "": return False
            if bc != 1 or bo != f"[ERROR] Exa API error: {reason}\n" or be != "": return False
        elif i == 13:  # server status --json
            if pc != 0 or '"ok": true' not in po or pe != "": return False
            if bc != 1 or bo != f'{{\n  "ok": false,\n  "message": "Exa API error: {json_reason}"\n}}\n' or be != "": return False
        else:
            return False
    return True

ACCEPTED = {
    "non-integer range wording": ("shared kit/click.blood says 'is not a valid integer' where Click says 'integer range'", integer_range_wording),
    "the key goes only to the requested server": ("the key is sent only to the requested server", key_only_to_requested_server),
    "connection error ipv6": ("Blood's shared HTTP client does not dial IPv6: host, port and url match Python, only the inner cause says address family not supported instead of Connection refused", ipv6_connection_wording),
    "interactive mode": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-exa")),
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-exa", ["contents", "search", "server status"])),
}

IO = {
    "plain": ["server", "status"], "json": ["--json", "server", "status"], "bad": ["nope"], "env": ENV,
    "own": [
        {"name": "missing key plain", "args": ["search", "q"], "env": {"EXA_API_KEY": ""}, "exit": 1, "contains": "Error: EXA_API_KEY environment variable is not set."},
        {"name": "missing key plain stderr /dev/full", "args": ["search", "q"], "env": {"EXA_API_KEY": ""}, "err": "full", "exit": 120},
        {"name": "missing key plain stderr closed pipe", "args": ["search", "q"], "env": {"EXA_API_KEY": ""}, "err": "closed", "exit": 1},
        {"name": "missing key --json", "args": ["--json", "search", "q"], "env": {"EXA_API_KEY": ""}, "exit": 1, "contains": "\"error\": \"EXA_API_KEY"},
        {"name": "missing key --json stdout /dev/full", "args": ["--json", "search", "q"], "env": {"EXA_API_KEY": ""}, "out": "full", "exit": 120},
        {"name": "missing key --json stdout closed pipe", "args": ["--json", "search", "q"], "env": {"EXA_API_KEY": ""}, "out": "closed", "exit": 1},
        {"name": "bad json error stderr closed pipe", "args": ["search", "badjson"], "env": ENV, "err": "closed", "exit": 1},
        {"name": "search result stdout /dev/full", "args": ["--json", "search", "q"], "env": ENV, "out": "full", "exit": 120},
        {"name": "search result stdout closed pipe", "args": ["--json", "search", "q"], "env": ENV, "out": "closed", "exit": 1},
    ],
}
