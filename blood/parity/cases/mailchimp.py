"""Every command against parity/fake_mailchimp.py; the stand-in replaces the API base through
MAILCHIMP_BASE_URL, and a sitecustomize redirects the Python side's mailchimp.com requests to it."""
import json, pathlib, re, sys
from _server import start
from _checks import answers_describe, interactive_not_ported
from tmpdir import mkdtemp

PORT = start("fake_mailchimp.py")
BASE = f"http://127.0.0.1:{PORT}"
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "mailchimp" / "agent-harness"
BOOT = pathlib.Path(mkdtemp("mailchimp-boot-"))
SITECUSTOMIZE = r'''
import os, site, sys
from urllib.parse import urlsplit
site.addsitedir(__HARNESS__)
import requests
_orig = requests.adapters.HTTPAdapter.send
def _send(self, request, **kwargs):
    base = os.environb.get(b"MAILCHIMP_BASE_URL")
    if base is not None:
        try:
            base_s = base.decode("utf-8")
        except UnicodeDecodeError:
            raise requests.exceptions.InvalidURL("MAILCHIMP_BASE_URL is not valid UTF-8")
        if base_s == "":
            raise requests.exceptions.InvalidURL("MAILCHIMP_BASE_URL is empty")
        b = base_s.rstrip("/")
        if b == "":
            raise requests.exceptions.InvalidURL("MAILCHIMP_BASE_URL is empty")
        parts = urlsplit(request.url)
        if parts.scheme == "https" and parts.hostname and parts.hostname.endswith(".api.mailchimp.com") and parts.path.startswith("/3.0"):
            suffix = parts.path[4:]
            request.url = b + suffix + (("?" + parts.query) if parts.query else "")
    parts = urlsplit(request.url)
    host = parts.hostname
    if host not in ("127.0.0.1", "localhost", "::1", None) and not (host or "").endswith(".invalid"):
        raise requests.exceptions.ConnectionError("non-local host blocked in tests")
    return _orig(self, request, **kwargs)
requests.adapters.HTTPAdapter.send = _send
'''.replace("__HARNESS__", repr(str(HARNESS)))
(BOOT / "sitecustomize.py").write_text(SITECUSTOMIZE)

ENV = {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE, "PYTHONPATH": str(BOOT)}
both = lambda *a: [list(a), ["--json", *a]]

# Every command and every option of the generated harness, with values the stand-in echoes back.
def every_command_steps():
    spec = pathlib.Path(__file__).resolve().parents[2] / "adapters" / "mailchimp" / "spec.blood"
    text = spec.read_text()
    data = json.loads(text[text.index('r####"') + 6:text.rindex('"####')])
    by_group = {}
    for node in data["nodes"]:
        if node["group"]:
            continue
        path = node["path"]
        group = path.split(" ")[0]
        args = [path]
        for p in node["params"]:
            name = p["name"]
            if p["kind"] == "argument":
                args.append("v_" + name)
            elif name == "extra_params":
                continue
            elif name == "data":
                args += ["--data", '{"alpha": 1, "beta": ["x", 2]}']
            elif p["ty"] == "Int":
                args += [p["flag"], "7"]
            elif p["ty"] == "Bool":
                args += [p["flag"], "true"]
            else:
                args += [p["flag"], "v_" + name]
        by_group.setdefault(group, []).append(["--json", *args])
    return by_group

EVERY = [("every command: " + group, steps) for group, steps in sorted(every_command_steps().items())]

PATH_VALUES = [
    ("a/b", "/lists/a%2Fb", "", True),
    ("..", "/lists/%252E%252E", "", True),
    (".", "/lists/%252E", "", True),
    ("a?b=1", "/lists/a%3Fb%3D1", "", True),
    ("100%", "/lists/100%25", "", False),
    ("café ñ 🚀", "/lists/caf%C3%A9%20%C3%B1%20%F0%9F%9A%80", "", False),
    ("a b", "/lists/a%20b", "", False),
    ("../x", "/lists/..%2Fx", "", True),
    ("a#b", "/lists/a%23b", "", True),
    ("a%2Fb", "/lists/a%252Fb", "", True),
    ("a%2e%2e", "/lists/a%252e%252e", "", True),
    ("", "/lists/", "", False),
    (" ", "/lists/%20", "", False),
]
PATH_STEPS = []
for _v, _p, _q, _d in PATH_VALUES:
    PATH_STEPS += both("lists", "get", _v)

# The key suffix must be letters and digits.
SUFFIX_GROUPS = [("testkey-US8", "ok")] + [
    ("testkey-" + suffix, "bad") for suffix in [
        "us/1", "us#1", "us?1", "us:1", "us@1", "us 1", "us\n1", "usñ", "u_s", ".", "", "abc\udcff",
    ]
] + [("nodash", "nodash")]
SUFFIX_STEPS = []
SUFFIX_RUNS = []
for _key, _kind in SUFFIX_GROUPS:
    SUFFIX_STEPS.append(("env", {"MAILCHIMP_API_KEY": _key}))
    for _js in (False, True):
        SUFFIX_STEPS.append(["--json", "ping"] if _js else ["ping"])
        SUFFIX_RUNS.append((_key, _kind, _js))
SUFFIX_STEPS.append(("env", {"MAILCHIMP_API_KEY": "testkey-us1"}))

EMPTY_PATH_GROUPS = [
    (["lists", "delete", ""], "list_id"),
    (["lists", "update", "", "--data", "{}"], "list_id"),
    (["lists", "create-members", "", "--data", "{}"], "list_id"),
    (["automations", "delete", "W", ""], "workflow_email_id"),
]
EMPTY_PATH_STEPS = []
EMPTY_PATH_RUNS = []
for _args, _arg in EMPTY_PATH_GROUPS:
    for _js in (False, True):
        _step = ["--json", *_args] if _js else list(_args)
        EMPTY_PATH_STEPS.append(_step)
        EMPTY_PATH_RUNS.append((_step, _arg))

CASES = [
    ("first commands", [
        *both("ping"),
        *both("ping", "list"),
        *both("lists", "list"),
        *both("lists", "list", "--count", "5", "--offset", "0"),
    ]),
    ("plain and json answers", [
        *both("lists", "get", "datashapes"),
        *both("lists", "get", "listanswer"),
        *both("lists", "get", "scalarstr"),
        *both("lists", "get", "scalarint"),
        *both("lists", "get", "scalarbig"),
        *both("lists", "get", "scalarnull"),
        *both("lists", "get", "scalarfloat"),
        *both("lists", "get", "scalarfalse"),
        *both("lists", "get", "floats"),
        *both("lists", "get", "htmlname"),
        *both("root", "list"),
    ]),
    ("create update delete", [
        *both("lists", "create", "--data", '{"name":"Lista ñ 🚀","n":12,"ok":true,"z":null,"arr":[1,"a"]}'),
        *both("lists", "create", "--data", ""),
        *both("lists", "create"),
        *both("lists", "create", "--data", "null"),
        *both("lists", "create", "--data", "0"),
        *both("lists", "create", "--data", "false"),
        *both("lists", "create", "--data", '""'),
        *both("lists", "create", "--data", "[1,2]"),
        *both("lists", "create", "--data", '{"case":"204"}'),
        *both("lists", "create", "--data", '{"case":"badjson"}'),
        *both("lists", "update", "L1", "--data", '{"name":"nuevo"}'),
        *both("lists", "update", "L1"),
        *both("lists", "update", "L1", "--data", '{"case":"204"}'),
        *both("campaigns", "update-campaigns-id-content", "C1", "--data", '{"plain_text":"x"}'),
        *both("campaigns", "update-campaigns-id-content", "C1", "--data", '{"case":"204"}'),
        *both("lists", "create-members", "L1", "--skip-merge-validation", "true", "--data", '{"members":[]}'),
        *both("lists", "create-lists-id", "L1", "--data", '{"members":[]}'),
        *both("lists", "delete", "L1"),
        *both("lists", "delete", " "),
        *both("lists", "update", " ", "--data", "{}"),
        *both("lists", "delete", "200"),
        *both("lists", "delete", "err404"),
        *both("lists", "list-lists-id-segments", "L1"),
        *both("lists", "list-preview-a-segment", "L1"),
    ]),
    ("non-finite JSON", [
        *both("lists", "create", "--data", "NaN"),
        *both("lists", "create", "--data", "[Infinity]"),
        *both("lists", "create", "--data", "1e400"),
        *both("lists", "create", "--data", '{"a": [1, {"b": -Infinity}]}'),
        *both("lists", "update", "L1", "--data", "NaN"),
        *both("campaigns", "update-campaigns-id-content", "C1", "--data", "[Infinity]"),
        *both("lists", "create", "--data", '{"ok": true, "deep": [[[{"x": 1e400}]]]}'),
    ]),
    ("non-UTF-8 arguments", [
        *both("lists", "get", "a\udcffb"),
        *both("lists", "delete", "a\udcffb"),
        *both("lists", "create", "--data", '{"case":"close","x":"a\udcffb"}'),
        *both("lists", "list", "--fields", "a\udcffb"),
    ]),
    ("options and encoding", [
        *both("lists", "list", "--fields", "a,b", "--exclude-fields", "", "--count", "0",
              "--offset", "-3", "--include-total-contacts", "false", "--email", "ñ 🚀 +&="),
        *both("lists", "list", "--include-total-contacts", "on", "--count", "123456789012345678901234567890"),
        *both("lists", "list", "--extra-params", '{"count": 9, "zz": "ñ", "arr": [1, "x", null], "skip": null, "flag": true, "big": 123456789012345678901234567890, "obj": {"a": 1, "b": 2}}'),
        *both("lists", "list", "--count", "3", "--extra-params", '{"count": 9, "new": "v"}'),
        *both("lists", "list", "--extra-params", ""),
        *both("lists", "create", "--data", '{"n": 1}', "--extra-params", '{"skip_merge_validation": true}'),
        *both("lists", "list", "--fields", "-x"),
        *both("lists", "list", "--fields=-x"),
    ]),
    ("option errors", [
        ["lists"], ["lists", "list", "--help"], ["lists", "create", "--help"], ["ping", "--help"],
        ["lists", "get", "--help"], ["lists", "create-members", "--help"],
        ["nope"], ["lists", "nope"], ["lists", "list", "--json"], ["repl"],
        ["lists", "list", "--count", "x"], ["lists", "list", "--count"],
        ["lists", "list", "--count", " 5 "], ["lists", "list", "--count", "+5"], ["lists", "list", "--count", "1_0"],
        ["lists", "list", "--count", "1" * 4301],
        ["lists", "list", "--count=" + "0" * 4300 + "1"],
        ["lists", "list", "--include-total-contacts", "maybe"],
        ["lists", "create", "--data", "{"], ["lists", "create", "--data", "x"],
        ["lists", "list", "--extra-params", "["], ["lists", "list", "--extra-params", "[]"],
        ["lists", "list", "--extra-params", "1"], ["lists", "list", "--extra-params", '"x"'],
        ["lists", "list", "--extra-params", "{"],
        *both("lists", "create", "--data", "{"),
        ("env", {"MAILCHIMP_API_KEY": ""}),
        ["lists", "create", "--data", "{"],
        ["lists", "list", "--extra-params", "x"],
        ("env", {"MAILCHIMP_API_KEY": "testkey-us1"}),
        ["lists", "create", "--data", "{"], ["lists", "list", "--extra-params", "x"],
        ["lists", "create", "--data", "{", "--extra-params", "x"],
        ("env", {"MAILCHIMP_API_KEY": ""}),
        ["lists", "list", "--count", "x"],
        ["lists", "create", "--data", "{"],
        ("env", {"MAILCHIMP_API_KEY": "testkey-us1"}),
        ["lists", "get"], ["lists", "delete"], ["lists", "create", "extra"],
        ["lists", "create", "--data"], ["lists", "list", "--extra-params"],
        ["--bad"], ["--jsn"],
    ]),
    ("version and help", [
        ["--version"], ["--json", "--version"], ["--version", "lists", "list"], ["--version", "--bad"],
        ["--help"], ["--json", "--help"], ["lists", "--help"], ["campaigns", "--help"],
        ["root", "list", "--help"],
    ]),
    ("http errors", [
        *both("lists", "get", "404"),
        *both("lists", "get", "404-nodetail"),
        *both("lists", "get", "404-nontitle"),
        *both("lists", "get", "404-null"),
        *both("lists", "get", "404-empty"),
        *both("lists", "get", "404-text"),
        *both("lists", "get", "400-plain"),
        *both("lists", "get", "401body"),
        *both("lists", "get", "404-list"),
        *both("lists", "get", "404-scalar"),
        *both("lists", "get", "404-num"),
        *both("lists", "get", "204"),
        *both("lists", "get", "badjson"),
        *both("lists", "delete", "404"),
    ]),
    ("redirects", [
        *both("lists", "get", "redirect"),
        *both("lists", "get", "redirectloop"),
    ]),
    ("connection and base", [
        ("env", {"MAILCHIMP_BASE_URL": "http://127.0.0.1:1"}),
        *both("lists", "list"),
        *both("lists", "list", "--count", "1", "--email", "a@b.c", "--include-total-contacts", "false"),
        ("env", {"MAILCHIMP_BASE_URL": "http://nonexistent.invalid:1"}),
        *both("lists", "list"),
        ("env", {"MAILCHIMP_BASE_URL": ""}),
        *both("lists", "list"),
        ("env", {"MAILCHIMP_BASE_URL": "http://127.0.0.1:1/"}),
        *both("lists", "list"),
        ("env", {"MAILCHIMP_BASE_URL": BASE}),
        ("env", {"MAILCHIMP_BASE_URL": BASE + "/\udcff"}),
        *both("lists", "list"),
        ("env", {"MAILCHIMP_BASE_URL": BASE}),
    ]),
    ("cuts and slow", [
        *both("lists", "get", "close"),
        *both("lists", "get", "garbage"),
        *both("lists", "get", "cutbody"),
        *both("lists", "get", "slow"),
    ]),
    ("key flavours", [
        ("env", {"MAILCHIMP_API_KEY": "clé-us1"}),
        *both("ping"),
        ("env", {"MAILCHIMP_API_KEY": "bad-us1"}),
        *both("ping"),
        *both("lists", "get", "401body"),
        ("env", {"MAILCHIMP_API_KEY": "testkey-us1"}),
    ]),
    ("key suffix", SUFFIX_STEPS),
    ("empty path in mutating commands", EMPTY_PATH_STEPS),
    ("key errors", [
        ("env", {"MAILCHIMP_API_KEY": ""}), *both("ping"),
        ("env", {"MAILCHIMP_API_KEY": "nodash"}), *both("ping"),
        ("env", {"MAILCHIMP_API_KEY": "😀-us1"}), *both("ping"),
        ("env", {"MAILCHIMP_API_KEY": "\udcff-us1"}), *both("ping"),
        ("env", {"MAILCHIMP_API_KEY": "testkey-us1"}),
    ]),
    ("paths", PATH_STEPS),
    ("stdin ignored", [
        ("stdin", "hola\n"), *both("ping"),
        ("stdin", None), *both("ping"),
    ]),
    ("interactive mode", [[], ["--json"]]),
    ("--describe", [["--describe"]]),
]
CASES += EVERY


def paths_escaped(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != len(PATH_VALUES) * 2:
        return False
    expected = []
    for value, path, query, differs in PATH_VALUES:
        expected.append((value, path, query, differs, False))
        expected.append((value, path, query, differs, True))
    for i, ((pa, pc, po, pe), (ba, bc, bo, be), (value, path, query, differs, js)) in enumerate(zip(pl, bl, expected)):
        if pa != ba or pa[-1] != value or pc != 0 or bc != 0 or pe != "" or be != "":
            return False
        if js:
            if f'"path": "{path}"' not in bo or f'"query": "{query}"' not in bo:
                return False
        else:
            plain = re.sub(r"\x1b\[[0-9;]*m", "", bo)
            if f"  path: {path}\n" not in plain or f"  query: {query}\n" not in plain:
                return False
        if differs and po == bo:
            return False
        if not differs and po != bo:
            return False
    return True


BAD_SUFFIX = "Error: MAILCHIMP_API_KEY must include the data-centre suffix, e.g. 'abc123-us8'.\n"
BAD_SUFFIX_CHARS = "Error: MAILCHIMP_API_KEY data-centre suffix must be letters and digits, e.g. 'abc123-us8'.\n"


def suffix_letters_and_digits(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != len(SUFFIX_RUNS):
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be), (key, kind, js) in zip(pl, bl, SUFFIX_RUNS):
        if pa != ba:
            return False
        if kind == "ok":
            if bc != 0 or (pc, po, pe) != (bc, bo, be):
                return False
            continue
        if kind == "nodash":
            if bc != 1 or bo != "" or be != BAD_SUFFIX or (pc, po, pe) != (bc, bo, be):
                return False
            continue
        if bc != 1 or bo != "" or be != BAD_SUFFIX_CHARS:
            return False
        if key in be or "testkey" in be:
            return False
        if (pc, po, pe) == (bc, bo, be):
            return False
    return True


MISSING_KEY_ERROR = "Error: MAILCHIMP_API_KEY is not set. Export it before use: export MAILCHIMP_API_KEY=<key>-<dc>\n"
LATIN1_BLOOD = "CRASH UnicodeEncodeError: 'latin-1' codec can't encode the characters of MAILCHIMP_API_KEY: ordinal not in range(256)\n"
KEY_ERROR_EXPECTED = [
    (MISSING_KEY_ERROR, MISSING_KEY_ERROR),
    (MISSING_KEY_ERROR, MISSING_KEY_ERROR),
    (BAD_SUFFIX, BAD_SUFFIX),
    (BAD_SUFFIX, BAD_SUFFIX),
    ("CRASH UnicodeEncodeError: 'latin-1' codec can't encode character '\\U0001f600' in position 0: ordinal not in range(256)\n", LATIN1_BLOOD),
    ("CRASH UnicodeEncodeError: 'latin-1' codec can't encode character '\\U0001f600' in position 0: ordinal not in range(256)\n", LATIN1_BLOOD),
    ("CRASH UnicodeEncodeError: 'latin-1' codec can't encode character '\\udcff' in position 0: ordinal not in range(256)\n", LATIN1_BLOOD),
    ("CRASH UnicodeEncodeError: 'latin-1' codec can't encode character '\\udcff' in position 0: ordinal not in range(256)\n", LATIN1_BLOOD),
]


def key_errors_no_repeat(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != len(KEY_ERROR_EXPECTED):
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be), (want_p, want_b) in zip(pl, bl, KEY_ERROR_EXPECTED):
        if pa != ba:
            return False
        if pc != 1 or po != "" or pe != want_p:
            return False
        if bc != 1 or bo != "" or be != want_b:
            return False
        for secret in ("😀", "\\udcff", "testkey", "key-us1"):
            if secret in be:
                return False
    return True


CLOSE_ERROR = "CRASH requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))\n"
CUT_EXPECTED = [
    (1, "", CLOSE_ERROR, 1, "", CLOSE_ERROR),
    (1, "", CLOSE_ERROR, 1, "", CLOSE_ERROR),
    (1, "", "CRASH requests.exceptions.ConnectionError: ('Connection aborted.', BadStatusLine('garbage\\r\\n'))\n", 1, "", "CRASH requests.exceptions.ConnectionError: malformed response: bad reply at byte 0\n"),
    (1, "", "CRASH requests.exceptions.ConnectionError: ('Connection aborted.', BadStatusLine('garbage\\r\\n'))\n", 1, "", "CRASH requests.exceptions.ConnectionError: malformed response: bad reply at byte 0\n"),
    (1, "", "CRASH requests.exceptions.ChunkedEncodingError: ('Connection broken: IncompleteRead(5 bytes read, 95 more expected)', IncompleteRead(5 bytes read, 95 more expected))\n", 1, "", CLOSE_ERROR),
    (1, "", "CRASH requests.exceptions.ChunkedEncodingError: ('Connection broken: IncompleteRead(5 bytes read, 95 more expected)', IncompleteRead(5 bytes read, 95 more expected))\n", 1, "", CLOSE_ERROR),
    (0, "  \x1b[38;5;245mslow:\x1b[0m \x1b[97mTrue\x1b[0m\n", "", 0, "  \x1b[38;5;245mslow:\x1b[0m \x1b[97mTrue\x1b[0m\n", ""),
    (0, '{\n  "slow": true\n}\n', "", 0, '{\n  "slow": true\n}\n', ""),
]


def cut_and_malformed(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != len(CUT_EXPECTED):
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be), (wpc, wpo, wpe, wbc, wbo, wbe) in zip(pl, bl, CUT_EXPECTED):
        if pa != ba:
            return False
        if (pc, po, pe) != (wpc, wpo, wpe):
            return False
        if (bc, bo, be) != (wbc, wbo, wbe):
            return False
    return True


def empty_path_refused(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != len(EMPTY_PATH_RUNS):
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be), (_, arg) in zip(pl, bl, EMPTY_PATH_RUNS):
        if pa != ba:
            return False
        expected = f"Error: path argument '{arg}' must not be empty.\n"
        if bc != 1 or bo != "" or be != expected:
            return False
        if (pc, po, pe) == (bc, bo, be):
            return False
    return True


def non_utf8_arguments(python, blood):
    (pl, pf), (bl, bf) = python, blood
    expected = "Error: argument is not valid UTF-8\n"
    if pf != bf or len(pl) != len(bl) or len(pl) != 8:
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba:
            return False
        if bc != 1 or bo != "" or be != expected:
            return False
        if "\ufffd" in be or "a\udcffb" in be:
            return False
        if (pc, po, pe) == (bc, bo, be):
            return False
    return True


def option_errors_bool_wording(python, blood):
    quoted = "Recognized values: '', '0', '1', 'f', 'false', 'n', 'no', 'off', 'on', 't', 'true', 'y', 'yes'"
    plain = "Recognized values: , 0, 1, f, false, n, no, off, on, t, true, y, yes"
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl):
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo:
            return False
        if pa == ["lists", "list", "--include-total-contacts", "maybe"]:
            if quoted not in be or be.replace(quoted, plain) != pe:
                return False
        elif pe != be:
            return False
    return True


ACCEPTED = {
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-mailchimp")),
    "interactive mode": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-mailchimp")),
    "paths": ("Blood sends each path value as one percent-encoded segment", paths_escaped),
    "key suffix": ("The suffix of the key must be letters and digits; Blood refuses any other before any request without showing the key", suffix_letters_and_digits),
    "option errors": ("shared kit quotes the recognized boolean values where Click lists them unquoted", option_errors_bool_wording),
    "non-UTF-8 arguments": ("Blood refuses arguments that are not valid UTF-8 before any request with a clear error", non_utf8_arguments),
    "empty path in mutating commands": ("Blood refuses an empty path argument in commands that delete or modify, before any request", empty_path_refused),
    "key errors": ("Blood reports keys it cannot encode without repeating them", key_errors_no_repeat),
    "cuts and slow": ("Blood reports a malformed or cut response with net's detail", cut_and_malformed),
}

IO = {
    "plain": ["ping"], "json": ["--json", "ping"], "bad": ["nope"],
    "env": {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE},
    "own": [
        {"name": "missing key plain stderr full", "args": ["ping"], "env": {"MAILCHIMP_API_KEY": ""}, "err": "full", "exit": 120},
        {"name": "missing key plain stderr closed", "args": ["ping"], "env": {"MAILCHIMP_API_KEY": ""}, "err": "closed", "exit": 120},
        {"name": "missing key json stderr full", "args": ["--json", "ping"], "env": {"MAILCHIMP_API_KEY": ""}, "err": "full", "exit": 120},
        {"name": "api error plain stderr full", "args": ["lists", "get", "404"], "env": {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE}, "err": "full", "exit": 120},
        {"name": "api error plain stderr closed", "args": ["lists", "get", "404"], "env": {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE}, "err": "closed", "exit": 120},
        {"name": "api error json stderr full", "args": ["--json", "lists", "get", "404"], "env": {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE}, "err": "full", "exit": 120},
        {"name": "api error json stderr closed", "args": ["--json", "lists", "get", "404"], "env": {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE}, "err": "closed", "exit": 120},
        {"name": "api error exits 1", "args": ["lists", "get", "404"], "env": {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE}, "exit": 1, "contains": "HTTP 404: Resource Not Found"},
    ],
}
