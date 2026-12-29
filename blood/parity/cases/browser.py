"""Every command against parity/fake_domshell.py, found as `npx`. $HOME/wire.log holds what each version sent to it."""
import atexit, json, os, pathlib, re, shutil, sys, tempfile

BIN = pathlib.Path(tempfile.mkdtemp(prefix="fake-npx-", dir="/tmp"))
atexit.register(shutil.rmtree, BIN)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_domshell.py"
(BIN / "npx").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{FAKE}" "$@"\n'); (BIN / "npx").chmod(0o755)
# Two folders with something called npx that can't be run.
for name, make in (("denied", lambda p: p.write_text("#!/bin/sh\nexit 0\n")), ("folder", lambda p: p.mkdir())): (BIN / name).mkdir(); make(BIN / name / "npx")
# An empty folder for PATHs where npx must not be found: /usr/bin and /bin can have the machine's own.
EMPTY = BIN / "empty"; EMPTY.mkdir()
PATH = f"{BIN}:/usr/bin:/bin"
ENV = {"DOMSHELL_TOKEN": "tok-ñ $1"}

both = lambda *a: [list(a), ["--json", *a]]
every = lambda *runs: [step for r in runs for step in both(*r)]
fake = lambda **k: ("write", "fake.json", json.dumps(k))
reply = lambda command, text, **k: fake(replies={command: text}, **k)
RED, OFF = "\x1b[31m", "\x1b[0m"

ALL = [("page", "open", "https://example.com/ñ?a=1&b=2#x"), ("page", "reload"), ("page", "back"), ("page", "forward"), ("page", "info"),
       ("fs", "ls"), ("fs", "ls", "/main"), ("fs", "cd", "/main"), ("fs", "cat", "/main/link two"), ("fs", "grep", "login"), ("fs", "grep", "login", "/main"), ("fs", "pwd"),
       ("act", "click", "/main/button[0]"), ("act", "type", "/main/form/input", "hola ñ 🗺️"),
       ("session", "status"), ("session", "daemon-stop")]
WIRED = [a for a in ALL if a[0] != "session" and a[1] not in ("info", "pwd")]

URLS = """https://example.com HTTP://EXAMPLE.com example.com localhost:3000 //example.com /etc/passwd http:example.com http:/example.com http:///example.com http:// http://:80 http://@ http://user:pw@example.com
http://?q http://#f file:///etc/passwd FILE:///etc/passwd javascript:alert(1) JaVaScRiPt:alert(1) data:text/html,<script> vbscript:x about:blank chrome://settings chrome-extension://abc/p.html
moz-extension://a edge://a safari:a opera:a brave://a ftp://example.com view-source:http://a.es blob:http://a.es 1http://a.es ht_tp://a.es :http://a.es ñttp://a.es x+y-z.1://a about javascript
http://[::1] http://[::1]:80/ http://[::1 http://::1] http://x[::1] http://[::1]x http://[::1]:x http://[1.2.3.4] http://[::ffff:1.2.3.4] http://[::1.2.3.400] http://[1:2:3:4:5:6:7:8]
http://[1:2:3:4:5:6:7] http://[1:2:3:4:5:6:7::] http://[1::2::3] http://[:1::2] http://[1:2:3:4:5:6:7:8:9] http://[12345::] http://[g::] http://[] http://[v1.a] http://[v1.] http://[vz.a] http://[V1.a]
http://[fe80::1%25Eth0] http://[fe80::1%] http://[fe80::1%a%b] http://[x]@a.es http://a@[::1] http://[::1]@a.es http://a℀b.com http://a／b.com http://a＠b.com http://a.com／x@b http://ｅxample.com
http://münchen.de http://a;b.com http://١٢٧.0.0.1 http://a.es/℀""".split() + [
    'not a url', 'http://example.com:80/a b', ' https://example.com ', '\thttps://example.com', 'ht\ntps://exa\tmple.com\r/x', '\x01\x02 https://a.es', ' file:///etc/passwd', '\x01file:///x', 'fi\nle:///etc/passwd', 'java\tscript:alert(1)', 'http://loca\nlhost', 'https://a.es/\nls', '', ' ', '\xa0\u3000']
PRIVATE = """http://localhost http://localhost:3000 http://LOCALHOST/ http://localhost.evil.com http://localhost. http://notlocalhost http://a@localhost http://localhost@evil.com http://localhost:x@evil.com http://127.0.0.1 http://127.0.0.1:80 http://127.0.0.1.evil.com
http://127.1 http://127.0.0 http://127.0.0.x http://127.٠.0.१ http://１２７.0.0.1 http://2130706433 http://0x7f.0.0.1 http://0.0.0.0 http://0.0.0.0:80 http://0.0.0.0.a http://0 http://128.0.0.1 http://10.0.0.1 http://10.0.0 http://10.9999.1.1 http://100.0.0.1 http://10.0.0.1@evil.com
http://172.15.0.1 http://172.16.0.1 http://172.19.0.1 http://172.20.0.1 http://172.2٣.0.1 http://172.29.9.9 http://172.2.0.1 http://172.30.0.1 http://172.31.0.1 http://172.32.0.1 http://172.160.0.1 http://172.1 http://172.2 http://172.3 http://192.168.0.1 http://192.168.1 http://192.169.0.1
http://169.254.169.254/latest/meta-data http://169.255.0.1 http://[::1] http://[::] http://[::2] http://[0:0:0:0:0:0:0:1] http://[::ffff:127.0.0.1] http://[fc00::1] http://[fc01::1] http://[fd00::1] http://[FDab::1] http://[fd1::1] http://[fe80::1%25En0] http://[fe81::1] http://[2001:db8::1]
http://fdn.example.com http://fdab.example.com http://fd12:80 http://fc00:80 http://fe80:80 http://user@[::1] http://metadata.google.internal https://127.0.0.1 http://É@127.0.0.1 http://127.0.0.1É""".split()
opened = lambda urls: [["page", "open", u] for u in urls]
BLOCK = ("env", {"CLI_ANYTHING_BROWSER_BLOCK_PRIVATE": "true"})
SCHEMES = lambda s: ("env", {"CLI_ANYTHING_BROWSER_ALLOWED_SCHEMES": s})

PATHS = ["/", "//", "//main", "/main/", "main", "main/form", ".", "..", "../main", "/main/link two", "main/link two", "/main/form/it's $HOME", "título", "/título", "", " ", "/ ", "~", "%here%/main", "/a;b&c|d`e`", 'a"b', "🗺️", "/nope", "a\nls", "/a\rb", "\n", "x" * 90 + "\n", "ñ" * 80 + "\r'\"", "\\n", "-1"]
def with_paths(*before, after=()): return [step for p in PATHS for step in [["--json", *before, "--", p, *after]]]

# Answers whose reading has corners.
TEXTS = {
    "plain": "uno\ndos", "empty": "", "blank lines": "\n\n a \n \n\tb\t\n", "separators": "a\rb\r\nc\x0bd\x0ce\x1cf\x85g\u2028h\u2029i\x1fj", "spaces": "\u00a0a\u3000\n\u2003",
    "green": "\x1b[32m✓ Hecho\x1b[0m", "red": f"{RED}ls: x: No such directory{OFF}", "red inside": f"bien\n{RED}mal{OFF}", "bold red": "\x1b[1;31mmal\x1b[0m", "error word": "Error: algo", "error colored": "\x1b[33m \x1b[1mERROR: algo", "error later": "un error: algo", "broken escape": "\x1b[3;error: x", "only red": RED,
    "url": "URL: https://a.es/x y\nTitle:  Hola  mundo \r\nmás", "url no space": "URL:x URL: \n\t b\nTitle:\n\n  otra\nTitle: no", "url at the end": "x\nURL:", "title at the end": "Title: \nURL: a Title: ", "title unicode": "Title:\u00a0ñ 🗺️\u2028x\n", "title only": "xTitle: t",
    "json": '{"a": [1, "\\u00f1"]}', "wide": "一" * 45 + "\n" + "a" * 41, "control": "a\x00b\x07c\x7f\ud7ff\uffff",
}
MARKS = ["\n[lane: 7]", "[lane:7]", "\n[lane: shared]", "\n[lane: ]", "\n[lane: a b]", "\n[lane: ñ]  \n\n", "\n[lane: 1] x", "[lane: 1][lane: 2]", "[lane: 1\n[lane:\n3\n]\n", "[lane:[lane:4]", "[lane: 5]]", " "]
NAMES = {"ls": ["fs", "ls"], "grep": ["fs", "grep", "x"], "back": ["page", "back"], "open": ["page", "open", "http://a"], "click": ["act", "click", "a"], "read": ["fs", "cat"], "focus": ["act", "type", "a", "b"], "type": ["act", "type", "a", "b"], "cd": ["fs", "ls", "/main"]}

NOTE = {"jsonrpc": "2.0", "method": "notifications/message", "params": {"level": "info", "data": "hola"}}
ask = lambda method, params=None, id="s1": {"jsonrpc": "2.0", "id": id, "method": method, **({"params": params} if params else {})}
SAMPLE = {"messages": [{"role": "user", "content": {"type": "text", "text": "x"}}], "maxTokens": 5}
LS, CLICK = ["--json", "fs", "ls", "/main"], ["act", "click", "/main/button[0]"]

CASES = [
    ("help everywhere", [["--help"], ["page", "--help"], ["fs", "--help"], ["act", "--help"], ["session", "--help"], ["session", "daemon-start", "--help"], *[[*a[:2], "--help"] for a in ALL]]),
    ("usage errors", every(["nope"], ["fs ls"], ["page"], ["page", "nope"], ["page", "open"], ["page", "open", "a", "b"], ["fs", "ls", "a", "b"], ["fs", "cd"], ["fs", "grep"], ["act", "click"], ["act", "type", "x"], ["act", "type", "x", "y", "z", "w"], ["session", "stop"])
        + [["--jsn"], ["--daemo", "page", "info"], ["-x"], ["page", "--json", "info"], ["page", "info", "--json"], ["fs", "ls", "-1"], ["fs", "grep", "-foo"], ["--json=1", "page", "info"], ["", "x"]]),
    ("every command", every(*ALL)),
    ("--help as text skips the npx check", [("env", {"PATH": str(EMPTY)}), ["fs", "pwd"], ["--json", "page", "info", "--", "--help"], ["fs", "grep", "--", "--help"]]),
    ("without npx", [("env", {"PATH": str(EMPTY)}), *every(*ALL[:3], ["nope"], ["fs", "nope"], ["session", "status"], []), ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{EMPTY}"}), *both("fs", "pwd"), ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{BIN}"}), *both("fs", "ls")]),
    ("without DOMShell", [fake(version_exit=1), *every(ALL[0], ["page", "nope"], ["session", "daemon-start"]), ["--daemon", "fs", "pwd"], fake(version=""), ["fs", "pwd"], fake(version="\u00f1\n\n"), ["fs", "pwd"]]),
    ("npx too slow", [fake(version_sleep=11), ["--json", "fs", "pwd"]]),
    ("without a token", [("env", {"DOMSHELL_TOKEN": ""}), *every(*ALL, ("session", "daemon-start")), ["--daemon", "page", "info"], ["--json", "--daemon", "fs", "ls"], ["--daemon", "act", "click", "x"], ["--daemon", "fs", "nope"]]),
    ("port and what the server sees", [("env", {"DOMSHELL_PORT": "0; ls", "SECRET": "x", "USER": "ana", "LOGNAME": "", "SHELL": "() { :; }", "TERM": "dumb"}), *both("page", "reload"), ("env", {"DOMSHELL_PORT": ""}), ["page", "reload"]]),
    ("a walk", [["page", "open", "https://uno.es"], ["fs", "cd", "main"], *both("fs", "ls"), ["fs", "grep", "LOGIN", "footer"], ["act", "type", "/main/form/input", ""], ["act", "type", "/main/nope", "secreto"], ["act", "type", "/nope/x", "secreto"], ["act", "click", "/main/nope"], *both("fs", "cat", "/nope"), *both("fs", "ls", "/nope"), *both("fs", "grep", "x", "/nope"), *both("fs", "grep", "zzz"), *both("fs", "ls", "/footer/p")]),
    ("paths: ls", with_paths("fs", "ls")), ("paths: cd", with_paths("fs", "cd")), ("paths: cat", with_paths("fs", "cat")), ("paths: grep", with_paths("fs", "grep", "o")),
    ("paths: click", with_paths("act", "click")), ("paths: type", with_paths("act", "type", after=["x"])),
    ("paths without --json", [["fs", "cd", ".."], ["fs", "cd", "."], ["fs", "cd", "main"], ["fs", "cd", ""], ["fs", "cd", "nope"], ["fs", "ls", "a\nb"], ["act", "click", ""], ["act", "click", "/"], ["act", "type", "/", "x"], ["act", "type", "a\nb", "c\nd"]]),
    ("texts and patterns", [step for t in ["a\nb", "a\rb", "it's", '"', "$(x) `y`", "", " ", "🗺️ ñ\u200d", "\\", "x\u00a0\u2028\n", "=:,./@%+-_", "日本\n" * 40] for step in both("fs", "grep", "--", t) + both("act", "type", "--", "main/form/input", t)] + every(["fs", "grep", "--", "-foo"], ["fs", "grep", "--", "--"], ["fs", "grep", "--", "-\n"], ["fs", "grep", "--", "a", "-odd"])),
    ("urls", opened(URLS)), ("urls with --json", [["--json", *u] for u in opened(URLS[::7])]),
    ("private networks allowed", opened(PRIVATE[::4])), ("private networks blocked", [BLOCK, *opened(PRIVATE)]),
    ("switches", [step for v in ["TRUE", "1", "yes", " true", "0", ""] for step in (("env", {"CLI_ANYTHING_BROWSER_BLOCK_PRIVATE": v}), ["--json", "page", "open", "http://localhost"])]
        + [step for v in ["ftp", " HTTPS , ftp,, https", "", ",", "file,javascript,http", "ñ,Z,a"] for step in (SCHEMES(v), *opened(["http://a.es", "https://a.es", "ftp://a.es", "file:///x", "a.es"]))]),
    *[(f"answers: {name}", [step for t, text in TEXTS.items() for step in (reply(name, text), ["--json", *args])]) for name, args in NAMES.items()],
    *[(f"answers as text: {name}", [step for t, text in TEXTS.items() for step in (reply(name, text), args)]) for name, args in NAMES.items() if name in ("ls", "grep", "back", "read", "type")],
    ("lane marks", [step for m in MARKS for step in (fake(replies={"cd": "✓", "ls": "a"}, marker=m), LS)]),
    ("server details", [step for k in [dict(ascii=True), dict(dribble=True), dict(text_ids=True), dict(newline="\r\n"), dict(stderr=True), dict(protocol="2024-11-05"), dict(protocol="2025-06-18"),
            dict(before={"init": [NOTE, ask("ping")], "call1": [NOTE, ask("roots/list", id=0), ask("ping", id=1), ask("sampling/createMessage", SAMPLE)], "call2": [ask("elicitation/create", {"message": "m", "requestedSchema": {"type": "object", "properties": {}}})]}),
            dict(before={"call1": [{"jsonrpc": "2.0", "id": 99, "result": {}}]}),
            dict(result={"isError": True}), dict(result={"content": [], "isError": True}), dict(result={"content": []}), dict(result={"structuredContent": {"a": 1}, "_meta": {"x": 1}}),
            dict(result={"content": [{"type": "text", "text": "a\n"}, {"type": "image", "data": "AA==", "mimeType": "image/png"}, {"type": "text", "text": "b"}]}),
            dict(tools=[{"name": "domshell_execute", "inputSchema": {}, "outputSchema": {"type": "object"}}], result={"structuredContent": {}}), dict(tools=[])] for step in (fake(**k), LS, CLICK)]),
    ("a long page", [reply("ls", "\n".join(f"fila {i} ñ" for i in range(20000))), ["--json", "fs", "ls"], ["fs", "ls"]]),
    ("a server that won't leave", [fake(stubborn=True), ["fs", "cd", "main"]]),
    ("a server that stays until told", [fake(linger=True), ["fs", "cd", "main"]]),
    ("an answer to nothing", [fake(before={"call1": [{"jsonrpc": "2.0", "id": "x", "error": {"code": 1, "message": "m"}}]}), LS]),
    ("logs on the server's stdout", [fake(before={"init": ["Listening on 3001"], "call1": ["{}", ""]}), LS]),
    ("server asks for something unknown", [fake(before={"call1": [ask("x/y")]}), LS]),
]

# Only on some runs: Python complains when macOS won't let it signal a group that has just ended.
MASKS = [(r"Process group termination failed for PID \d+: \[Errno 1\] Operation not permitted, falling back to simple terminate\n", "")]
TRACEBACKS = True
def turns_into(*fixes):
    """The difference is exactly this: with these replacements, what Python printed and left is what Blood did."""
    def fix(x):
        if isinstance(x, str):
            for pat, to in fixes: x = re.sub(pat, to, x)
        return x
    return lambda python, blood: ([tuple(map(fix, step)) for step in python[0]], {f: fix(x) for f, x in python[1].items()}) == blood
ACCEPTED = {
    "an answer to nothing": ("Python warns about ids that aren't numbers", turns_into((r"WARNING:root:Response ID 'x' cannot be normalized to match pending requests\n", ""))),
    "logs on the server's stdout": ("Python adds a traceback for each line that isn't a message", turns_into((r"(Failed to parse JSONRPC message from server\n)Traceback[\s\S]*?(?=Failed to parse|\Z)", r"\1"))),
    "server asks for something unknown": ("Python answers -32602, not -32601, and prints its validation errors", turns_into((r'"code": -32602, "data": "", "message": "Invalid request parameters"', '"code": -32601, "message": "Method not found"'), (r"WARNING:root:Failed to validate request: [\s\S]*", ""))),
}
# Python hides why a call failed; Blood says it.
def fails(title, why, *steps):
    CASES.append((title, list(steps)))
    ACCEPTED[title] = ("Python says only 'unhandled errors in a TaskGroup'", turns_into((r"unhandled errors in a TaskGroup \(1 sub-exception\)", why)))
CLOSED = "Connection closed"
fails("refused", "No está ñ 🗺️\nsegunda línea", fake(refuse="init"), LS[1:], fake(refuse="call1"), LS[1:], CLICK, fake(refuse="list"), LS[1:])
fails("refused with --json", json.dumps("No está ñ 🗺️\nsegunda línea")[1:-1].replace("\\", "\\\\"), fake(refuse="init"), LS, fake(refuse="call1"), LS)
fails("server dies", CLOSED, *[step for when in ("start", "init", "call1", "list") for step in (fake(die=when), LS, CLICK, ["act", "type", "/main/form/input", "x"])], fake(half="call1"), LS, fake(half="init"), LS)
fails("protocol unknown", "Unsupported protocol version from the server: 1999-01-01", fake(protocol="1999-01-01"), LS, CLICK)
fails("output schema not met", "Tool domshell_execute has an output schema but did not return structured content", fake(tools=[{"name": "domshell_execute", "inputSchema": {}, "outputSchema": {"type": "object"}}]), LS, CLICK)

# Python's daemon loses its connection as soon as it starts: tracebacks, and each line starts a server anyway. What is
# asked of the page, in what order and in which lane must be the same.
def daemon(title, *steps):
    CASES.append((title, [fake(log="commands"), *steps]))
    ACCEPTED[title] = ("Python's daemon dies at once, with tracebacks", turns_into((r"(?:an error occurred during closing of asynchronous generator|unhandled exception during asyncio.run\(\) shutdown)[\s\S]*?\nRuntimeError: Attempted to exit cancel scope in a different task than it was entered in\n", ""),
        (r"DOMShell daemon call failed, respawning per-command: \nTraceback[\s\S]*?\nanyio.ClosedResourceError\n", "")))
START = ("session", "daemon-start")
daemon("daemon: every command", *both(*START), ["--daemon", "act", "type", "x", "--help"], *[["--daemon", *a] for a in ALL + [START]], *[["--json", "--daemon", *a] for a in ALL + [START]])
daemon("daemon: failures", *[["--daemon", "act", "type", "/main/nope", "secreto"], ["--daemon", "fs", "cat", "/nope"], ["--json", "--daemon", "fs", "ls", "/nope"], ["--daemon", "fs", "nope"], ["--daemon", "nope"]])
CASES.append(("daemon that can't start", [fake(die="start"), ["--daemon", "page", "info"], ["--json", "--daemon", "page", "info"], *both("session", "daemon-start"), fake(refuse="init"), ["--daemon", "page", "info"], *both("session", "daemon-start")]))
ACCEPTED["daemon that can't start"] = ACCEPTED["daemon: failures"]

IO = {
    "plain": ["session", "status"], "json": ["--json", "session", "status"], "bad": ["nope"],
    "env": {"PATH": PATH},
    "own": [
        {"name": "dependency error normal", "args": ["fs", "pwd"], "env": {"PATH": "/nonexistent"}, "exit": 1},
        {"name": "dependency error stdout /dev/full", "args": ["fs", "pwd"], "env": {"PATH": "/nonexistent"}, "out": "full", "exit": 120},
        {"name": "dependency error stderr /dev/full", "args": ["fs", "pwd"], "env": {"PATH": "/nonexistent"}, "err": "full", "exit": 120},
        {"name": "dependency error stdout closed pipe", "args": ["fs", "pwd"], "env": {"PATH": "/nonexistent"}, "out": "closed", "exit": 1},
        {"name": "dependency error stderr closed pipe", "args": ["fs", "pwd"], "env": {"PATH": "/nonexistent"}, "err": "closed", "exit": 120},
    ],
}
