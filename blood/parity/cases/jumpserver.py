import sys
from _server import start
from _checks import interactive_not_ported, answers_describe

PORT = start("fake_jumpserver.py")
PORT2 = start("fake_jumpserver.py")
BASE = f"http://127.0.0.1:{PORT}"
BASE2 = f"http://127.0.0.1:{PORT2}"
ENV = {}
MASKS = [
    (r'"token_expiry": [0-9][0-9.e+]*', '"token_expiry": <EXPIRY>'),
    (r'"token_expires_in": "[0-9]+s"', '"token_expires_in": "<LEFT>"'),
    (r'(?m)^(\s*token_expires_in\s*:\s*)[0-9]+s', r'\1<LEFT>'),
]

def both(*a): return [list(a), ["--json", *a]]
def login(url=None, user="admin", pw="pw"):
    return ["auth", "login", "-u", url or BASE, "-n", user, "-p", pw]
def grouped(*steps):
    """Login first, then each step with its --json twin unless already prefixed."""
    out = [login()]
    for s in steps:
        if isinstance(s, tuple): out.extend(s)
        elif isinstance(s, list): out.extend(both(*s))
    return out

ASSET_READS = [
    ["asset", "list"], ["asset", "list", "-t", "device"], ["asset", "list", "-t", "ds"],
    ["asset", "list", "--search", "ñandú", "--node", "n 1", "--platform", "2", "--active", "--limit", "5", "--offset", "3"],
    ["asset", "list", "--inactive"], ["asset", "list", "-c", "name,missing,id"],
    ["asset", "get", "a1"], ["asset", "get", "a1", "-t", "web"],
    ["asset", "create", "--name", "Host ñ", "--address", "10.0.0.1", "--platform", "1"],
    ["asset", "create", "--name", "H", "--address", "a", "--platform", "2", "--type", "custom", "--nodes", " 1, 2 ,, 3", "--comment", "c", "--domain", "d", "--inactive"],
    ["asset", "update", "a1", "--name", "New", "--address", "", "--comment", "x", "--inactive"],
    ["asset", "delete", "a1", "--force"],
    ["asset", "node", "list"], ["asset", "node", "list", "--search", "s"], ["asset", "node", "list", "--parent", "n1"],
    ["asset", "node", "list", "--tree"],
    ["asset", "node", "create", "--name", "N", "--parent", "p1"], ["asset", "node", "create", "--name", "N"],
    ["asset", "node", "delete", "n1", "--force"],
    ["asset", "node", "add-assets", "n1", "-a", "a, b ,,c"],
    ["asset", "platform", "list"], ["asset", "platform", "list", "--search", "s", "--category", "c"],
    ["asset", "gateway", "list"], ["asset", "gateway", "list", "--search", "s"], ["asset", "gateway", "test", "g1"],
    ["asset", "zone", "list"], ["asset", "zone", "list", "--search", "s"],
]

USER_READS = [
    ["user", "list"], ["user", "list", "--search", "s", "--source", "ldap", "--active", "--limit", "2", "--offset", "1"],
    ["user", "list", "--inactive", "-c", "username,bogus"],
    ["user", "get", "u1"],
    ["user", "create", "--name", "N", "--username", "u", "--email", "e@x", "--password", "s3cret", "--role", "Admin", "--inactive"],
    ["user", "create", "--name", "N", "--username", "u", "--email", "e@x"],
    ["user", "update", "u1", "--name", "N", "--email", "e", "--role", "Auditor", "--inactive"],
    ["user", "delete", "u1", "--force"],
    ["user", "reset-password", "u1", "-p", "newpw", "--force"],
    ["user", "reset-password", "u1", "-p", "newpw", "--yes"],
    ["user", "unblock", "u1"],
    ["user", "group", "list"], ["user", "group", "list", "--search", "s"],
    ["user", "group", "create", "--name", "G", "--comment", "c"], ["user", "group", "create", "--name", "G"],
    ["user", "group", "members", "g1"], ["user", "profile"], ["user", "my-assets"], ["user", "my-assets", "--search", "s"],
]

PERM_ACCOUNT = [
    ["perm", "list"], ["perm", "list", "--search", "s", "--user", "u1", "--inactive", "--limit", "3", "--offset", "2"],
    ["perm", "list", "--active", "-c", "name,is_active"], ["perm", "get", "p1"],
    ["perm", "create", "--name", "P"],
    ["perm", "create", "--name", "P", "--users", "1, 2", "--user-groups", "g1", "--assets", "a1", "--nodes", "n1", "--actions", "connect, download", "--date-start", "2024-01-01", "--date-expired", "2025-01-01", "--inactive"],
    ["perm", "create", "--name", "P", "--actions", ""],
    ["perm", "update", "p1", "--name", "Q", "--users", "", "--user-groups", "g", "--assets", "a", "--nodes", "n", "--actions", "all", "--active"],
    ["perm", "update", "p1", "--inactive"],
    ["perm", "delete", "p1", "--force"], ["perm", "users", "p1"], ["perm", "assets", "p1"],
    ["account", "list"], ["account", "list", "--search", "s", "--asset", "a1", "--secret-type", "ssh_key", "--privileged", "--active", "--limit", "4", "--offset", "1"],
    ["account", "list", "--unprivileged", "--inactive", "-c", "username,is_active"], ["account", "get", "acc1"],
    ["account", "create", "-a", "1", "--username", "root", "--name", "N", "--secret-type", "ssh_key", "--secret", "KEYDATA", "--privileged", "--comment", "c"],
    ["account", "create", "-a", "2", "--username", "u", "--inactive"],
    ["account", "update", "acc1", "--username", "u2", "--name", "N", "--secret-type", "password", "--secret", "pw2", "--privileged", "--inactive"],
    ["account", "update", "acc1", "--unprivileged", "--active"],
    ["account", "delete", "acc1", "--force"],
    ["account", "secret", "view", "acc1"], ["account", "secret", "history", "acc1"],
    ["account", "template", "list"], ["account", "template", "list", "--search", "s"],
]

SESSION_CMDS = [
    ["session", "list"], ["session", "list", "--search", "s", "--user", "u1", "--asset", "a1", "--protocol", "ssh", "--active", "--limit", "2", "--offset", "1"],
    ["session", "list", "--finished", "-c", "id,protocol"], ["session", "get", "s1"],
    ["session", "replay", "s1"], ["session", "replay", "nourl"],
    ["session", "kill", "s1", "--force"],
    ["session", "command", "list"], ["session", "command", "list", "-s", "s1", "-u", "u1", "--search", "q", "--risk", "0", "--limit", "10", "--offset", "2"],
    ["session", "command", "list", "--risk", "5", "-c", "input,risk_level"],
    ["session", "terminal", "list"], ["session", "terminal", "list", "--search", "s"], ["session", "terminal", "status", "t1"],
]

AUDIT_OPS = [
    ["audit", "login"], ["audit", "login", "--search", "s", "--status", "success", "--limit", "2", "--offset", "1"],
    ["audit", "login", "--status", "failed"],
    ["audit", "operate"], ["audit", "operate", "--search", "s", "-u", "u1", "-a", "delete", "-r", "Asset", "--limit", "2", "--offset", "1"],
    ["audit", "operate", "-a", "create", "-c", "user,action"],
    ["audit", "ftp"], ["audit", "ftp", "--search", "s", "-u", "u1", "--limit", "2", "--offset", "1"],
    ["audit", "password"], ["audit", "password", "--search", "s", "--limit", "2", "--offset", "1"],
    ["audit", "activity"], ["audit", "activity", "--limit", "2", "--offset", "1"],
    ["ops", "job-list"], ["ops", "job-list", "--search", "s", "--limit", "2", "--offset", "1"],
    ["ops", "job-log", "j1"], ["ops", "adhoc-list"], ["ops", "adhoc-list", "--search", "s", "--limit", "2", "--offset", "1"],
    ["ops", "playbook-list"], ["ops", "playbook-list", "--search", "s"],
]

SYSTEM_CMDS = [
    ["system", "settings"], ["system", "settings", "--search", "s", "--category", "c"],
    ["system", "health"], ["system", "info"],
    ["label", "list"], ["label", "list", "--search", "s"],
    ["role", "list"], ["role", "list", "--search", "s"],
    ["role", "bindings"], ["role", "bindings", "-u", "u1", "-r", "r1"],
]

DRY = [
    ["asset", "create", "--name", "N", "--address", "a", "--platform", "1", "--nodes", "1,2", "--dry-run"],
    ["asset", "update", "a1", "--name", "N", "--dry-run"], ["asset", "delete", "a1", "--dry-run"],
    ["asset", "node", "create", "--name", "n", "--dry-run"], ["asset", "node", "delete", "n1", "--dry-run"],
    ["asset", "node", "add-assets", "n1", "-a", "a,b", "--dry-run"],
    ["user", "create", "--name", "N", "--username", "u", "--email", "e", "--password", "secret", "--dry-run"],
    ["user", "update", "u1", "--name", "N", "--dry-run"], ["user", "delete", "u1", "--dry-run"],
    ["user", "reset-password", "u1", "-p", "secret", "--dry-run"], ["user", "unblock", "u1", "--dry-run"],
    ["user", "group", "create", "--name", "G", "--dry-run"],
    ["perm", "create", "--name", "P", "--users", "1", "--dry-run"], ["perm", "update", "p1", "--name", "Q", "--dry-run"],
    ["perm", "delete", "p1", "--dry-run"],
    ["account", "create", "-a", "1", "--username", "u", "--secret", "secret", "--dry-run"],
    ["account", "update", "acc1", "--secret", "secret", "--dry-run"], ["account", "delete", "acc1", "--dry-run"],
    ["session", "kill", "s1", "--dry-run"],
]

# Dry runs without a session still work for most commands.
DRY_ANON = [
    ["asset", "create", "--name", "N", "--address", "a", "--platform", "1", "--dry-run"],
    ["asset", "delete", "a1", "--dry-run"], ["user", "create", "--name", "N", "--username", "u", "--email", "e", "--dry-run"],
    ["user", "delete", "u1", "--dry-run"], ["user", "reset-password", "u1", "-p", "x", "--dry-run"],
    ["perm", "create", "--name", "P", "--dry-run"], ["account", "create", "-a", "1", "--username", "u", "--dry-run"],
    ["session", "kill", "s1", "--dry-run"],
    ["asset", "update", "a1", "--name", "N", "--dry-run"],
    ["asset", "node", "create", "--name", "n", "--dry-run"],
]

FORMATS = [
    ["--json", "auth", "status"], ["-o", "json", "auth", "status"], ["-o", "yaml", "auth", "status"],
    ["--json", "-o", "yaml", "auth", "status"], ["--json-output", "auth", "status"],
    ["--json-output", "asset", "list"], ["-o", "yaml", "asset", "list"],
    ["--json", "-o", "yaml", "asset", "list"], ["-o", "table", "asset", "list", "-c", "name,id"],
]

CASES = [
    ("help everywhere", [["--help"], ["auth", "--help"], ["auth", "login", "--help"], ["asset", "list", "--help"], ["user", "create", "--help"], ["system", "health", "--help"]]),
    ("usage errors", [["nope"], ["--json", "nope"], ["--json"], ["--json-output"], ["--interactive"], ["--version"],
        ["auth"], ["--json", "auth"], ["auth", "login"], ["--json", "auth", "login"],
        ["auth", "login", "-u", BASE], ["asset", "list", "--bogus"], ["asset", "delete"],
        ["asset", "list", "--type", "bogus"], ["asset", "create", "--name", "n", "--address", "a", "--platform", "x"],
        ["auth", "status", "--json"], ["user", "list", "--limit", "x"], ["-o", "json", "nope"]]),
    ("login status logout", [
        *both("auth", "status"),
        login(), ["auth", "status"], ["--json", "auth", "status"], ["auth", "org"], ["auth", "logout"], ["auth", "logout"], ["auth", "status"],
    ]),
    ("login output formats", [
        ["auth", "login", "-u", BASE, "-n", "admin", "-p", "pw", "-o", "json"], ["auth", "logout"],
        ["auth", "login", "-u", BASE, "-n", "admin", "-p", "pw", "-o", "yaml"], ["auth", "logout"],
        ["--json", "auth", "login", "-u", BASE, "-n", "admin", "-p", "pw"],
        ["--json", "auth", "login", "-u", BASE, "-n", "admin", "-p", "pw", "-o", "yaml"],
        ["auth", "status", "-o", "yaml"],
    ]),
    ("login errors", [
        ["auth", "login", "-u", BASE, "-n", "admin", "-p", "wrong"], ["--json", "auth", "login", "-u", BASE, "-n", "admin", "-p", "wrong"],
        ["auth", "login", "-u", BASE, "-n", "admin", "-p", "boom"], ["auth", "login", "-u", BASE, "-n", "badjson", "-p", "pw"],
        ["--json", "auth", "login", "-u", BASE, "-n", "listjson", "-p", "pw"], ["auth", "login", "-u", BASE, "-n", "notoken", "-p", "pw"],
        ["auth", "status"],
    ]),
    ("login connection errors", [
        ["auth", "login", "-u", "http://127.0.0.1:1", "-n", "admin", "-p", "secret"],
        ["--json", "auth", "login", "-u", "http://127.0.0.1:1", "-n", "admin", "-p", "secret"],
        ["auth", "login", "-u", "notaurl", "-n", "admin", "-p", "secret"],
        ["auth", "login", "-u", "ftp://127.0.0.1/x", "-n", "admin", "-p", "secret"],
        ["auth", "login", "-u", "http://", "-n", "admin", "-p", "secret"],
        ["auth", "login", "-u", "http://user:hunter2@127.0.0.1:1", "-n", "admin", "-p", "secret"],
    ]),
    ("root url overrides session", [
        ["--url", BASE, "auth", "login", "-u", BASE, "-n", "admin", "-p", "pw"],
        ["--url", BASE + "/", "auth", "status"], ["--url", BASE + "///", "auth", "org"], ["--url", BASE, "auth", "org"],
    ]),
    ("auth org", [
        login(BASE)[0:3] + [BASE, "-n", "admin", "-p", "pw", "--org", "org1"],
        ["auth", "org"], ["auth", "org", "--list"], ["auth", "org", "org2"], ["auth", "org"], ["auth", "status"],
    ]),
    ("env url and credentials", [
        ("env", {"JUMPSERVER_URL": BASE, "JUMPSERVER_USERNAME": "admin", "JUMPSERVER_PASSWORD": "pw"}),
        ["auth", "login"], ["auth", "status"], ("env", {}),
    ]),
    ("asset reads and writes", grouped(*ASSET_READS)),
    ("user reads and writes", grouped(*USER_READS)),
    ("perm and account commands", grouped(*PERM_ACCOUNT)),
    ("session commands", grouped(*SESSION_CMDS)),
    ("audit and ops commands", grouped(*AUDIT_OPS)),
    ("system label role commands", grouped(*SYSTEM_CMDS)),
    ("dry runs", [login(), *[s for c in DRY for s in both(*c)]]),
    ("dry runs without session", [s for c in DRY_ANON for s in both(*c)]),
    ("output formats", [login(), *FORMATS, ["auth", "logout"], *FORMATS]),
    ("interactive mode", [[], ["--interactive"], ["-i"]]),
    ("--describe", [["--describe"]]),
]


import json as _json
import urllib.parse as _urlparse
from tmpdir import mkdtemp

def seed(**kw):
    d = {"base_url": BASE, "username": "admin", "token": "tok", "token_expiry": 9999999999.0,
         "refresh_token": "", "org_id": "", "org_name": "", "verify_ssl": True, "timeout": 60}
    d.update(kw)
    return ("write", "../home/.jumpserver-cli/session.json", _json.dumps(d))

ERROR_MARKERS = ["err400", "err400none", "err400error", "err400obj", "err400list", "err400text", "err400empty",
    "err401", "err404", "err500", "err500text", "badjson", "badjson2", "emptybody", "spacesbody",
    "jsonstring", "jsonlist", "jsonnull", "jsonnum"]

EXTRA = [
    ("api error shapes", [login(), *[s for m in ERROR_MARKERS for s in both("asset", "get", m)]]),
    ("system and list with error markers", [
        seed(base_url=BASE + "/err500"), *both("auth", "status"), *both("system", "health"), *both("system", "info"), *both("asset", "list"),
        seed(base_url=BASE + "/err500text"), *both("system", "health"), *both("system", "info"),
        seed(base_url=BASE + "/badjson"), *both("auth", "status"), *both("system", "health"), *both("system", "info"),
        seed(base_url=BASE + "/emptybody"), *both("system", "health"), *both("system", "info"),
        seed(base_url=BASE + "/nover"), *both("system", "info"),
        seed(base_url=BASE + "/noversion"), *both("system", "info"),
        seed(base_url=BASE + "/listpublic"), *both("system", "info"),
        seed(base_url="http://127.0.0.1:1"), *both("auth", "status"), *both("system", "health"), *both("system", "info"), *both("asset", "list"),
    ]),
    ("profile and token shapes", [
        seed(token="badtoken"), *both("auth", "status"), *both("asset", "list"), *both("user", "profile"),
        seed(token="boomtoken"), *both("auth", "status"), *both("user", "profile"),
        seed(token="htmlprofile"), *both("auth", "status"), *both("user", "profile"),
        seed(token="listprofile"), *both("auth", "status"), *both("user", "profile"),
        seed(token="nofields"), *both("auth", "status"), *both("user", "profile"),
        seed(token=""), *both("auth", "status"), *both("asset", "list"),
        seed(token_expiry=1.0), *both("auth", "status"), ["auth", "logout"], *both("asset", "list"),
        seed(token_expiry=0), *both("auth", "status"),
        seed(token_expiry=0.0, refresh_token="r", org_id="o1", org_name="Org", verify_ssl=False, timeout=5), *both("auth", "status"),
    ]),
    ("seeded sessions and root url", [
        seed(username="bob", token="tok-bob", org_id="org1", org_name="Org", refresh_token="r1", verify_ssl=False, timeout=9),
        ["--url", BASE, "auth", "org"], ["auth", "status"],
        ["--url", BASE + "/", "auth", "org", "org2"], ["auth", "status"],
        seed(token="tok-old"), login(pw="wrong"), ["auth", "status"],
    ]),
    ("session read-only save", [
        seed(), ("sh", "chmod 444 ../home/.jumpserver-cli/session.json"),
        ["--url", BASE + "/x", "auth", "status"],
    ]),
    ("confirmations by pipe", [
        login(),
        ("stdin", "n\n"), ["asset", "delete", "a1"], ("stdin", "y\n"), ["asset", "delete", "a1"],
        ("stdin", "maybe\nn\n"), ["asset", "delete", "a1"], ("stdin", "maybe\n"), ["asset", "delete", "a1"],
        ("stdin", None), ["asset", "delete", "a1"], ("stdin", "\n"), ["asset", "delete", "a1"],
        ("stdin", "YES\n"), ["user", "delete", "u1"], ("stdin", "No\n"), ["--json", "user", "delete", "u1"],
        ("stdin", "y\n"), ["asset", "node", "delete", "n1"], ("stdin", "y\n"), ["asset", "node", "delete", "n1", "--force"],
        ("stdin", "y\n"), ["user", "reset-password", "u1", "-p", "x"], ("stdin", "n\n"), ["user", "reset-password", "u1", "-p", "x"],
        ("stdin", "y\n"), ["perm", "delete", "p1"], ("stdin", "y\n"), ["account", "delete", "a1"],
        ("stdin", "y\n"), ["session", "kill", "s1"], ("stdin", "n\n"), ["session", "kill", "s1"],
        ("stdin", None),
    ]),
    ("big integers", [login(),
        *both("asset", "list", "--limit", "18446744073709551616", "--offset", "-1"),
        *both("account", "create", "-a", "99999999999999999999999999", "--username", "u"),
        *both("asset", "create", "--name", "N", "--address", "a", "--platform", "-18446744073709551616"),
    ]),
    ("int digit limit", [
        ["user", "list", "--limit", "9" * 4301], ["--json", "user", "list", "--limit", "9" * 4301],
        ["asset", "create", "--name", "n", "--address", "a", "--platform", "9" * 4301],
        ["--json", "account", "create", "-a", "9" * 4301, "--username", "u"],
        ["--json", "user", "list", "--limit", "-" + "9" * 4301],
    ]),
]

CASES = CASES + EXTRA

# ── accepted differences ─────────────────────────────────────────────────────

def describe_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf: return False
    (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) = pl[0], bl[0]
    if pargs != ["--describe"] or bargs != ["--describe"]: return False
    if pcode != 2 or pout != "" or "No such option: --describe" not in perr or "Usage: cli-anything-jumpserver" not in perr: return False
    if bcode != 0 or berr != "" or '"mechanism": "--describe"' not in bout: return False
    if '"distribution": "cli-anything-jumpserver"' not in bout or '"path": "asset list"' not in bout: return False
    if '"path": "role bindings"' not in bout: return False
    return True

def damaged_check(original):
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if len(pl) != len(bl): return False
        for (args, bcode, bout, berr) in bl:
            if bcode == 0 or "session file" not in berr: return False
        if all(p[1:] == b[1:] for p, b in zip(pl, bl)): return False
        if original is not None and original not in bf.values(): return False
        if original is None and any(k.endswith("session.json") for k in bf): return False
        return True
    return check

HOME_PLANT = '{"base_url": "http://127.0.0.1:1", "username": "admin", "token": "planted", "token_expiry": 9999999999.0, "refresh_token": "", "org_id": "", "org_name": "", "verify_ssl": true, "timeout": 60}'

def home_refused_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for (args, bcode, bout, berr) in bl:
        if bcode == 0 or "HOME is not set" not in berr: return False
    if not any("planted" in v for v in bf.values()): return False
    if all(p[1:] == b[1:] for p, b in zip(pl, bl)): return False
    return True

def env_bytes_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for (args, bcode, bout, berr) in bl:
        if bcode != 1 or "not valid UTF-8" not in berr: return False
    if any(k.endswith("session.json") for k in bf): return False
    if all(p[1:] == b[1:] for p, b in zip(pl, bl)): return False
    return True

def damaged_binary_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for (args, bcode, bout, berr) in bl:
        if bcode == 0 or "session file" not in berr: return False
    if all(p[1:] == b[1:] for p, b in zip(pl, bl)): return False
    if not any(k.endswith("session.json") and str(v).startswith("<binary") for k, v in bf.items()): return False
    return True

WEIRD_IDS = ["a/b", "..", ".", "a?b", "a#b", "a%b", "a b", "ñ🗺️"]
ESCAPE_ENDPOINTS = [
    (["asset", "get"], "/api/v1/assets/hosts/{s}/"),
    (["user", "get"], "/api/v1/users/users/{s}/"),
    (["perm", "get"], "/api/v1/perms/asset-permissions/{s}/"),
    (["account", "get"], "/api/v1/accounts/accounts/{s}/"),
    (["account", "secret", "view"], "/api/v1/accounts/account-secrets/{s}/"),
    (["account", "secret", "history"], "/api/v1/accounts/account-secrets/{s}/histories/"),
    (["session", "get"], "/api/v1/terminal/sessions/{s}/"),
    (["session", "terminal", "status"], "/api/v1/terminal/terminals/{s}/status/"),
    (["user", "group", "members"], "/api/v1/users/groups/{s}/"),
    (["ops", "job-log"], "/api/v1/ops/job-executions/{s}/"),
    (["asset", "gateway", "test"], "/api/v1/assets/gateways/{s}/test-connective/"),
    (["asset", "update", None], "/api/v1/assets/hosts/{s}/"),
]
def _seg(s):
    q = _urlparse.quote(s, safe="")
    if q in (".", ".."): q = q.replace(".", "%252E")
    return q
ESCAPE_STEPS = []
for _ep, _tmpl in ESCAPE_ENDPOINTS:
    for _id in WEIRD_IDS:
        _base = [(_id if x is None else x) for x in _ep]
        if None not in _ep: _base = _base + [_id]
        _args = ["--json", *_base] + (["--name", "X"] if _ep == ["asset", "update", None] else [])
        ESCAPE_STEPS.append((_args, _tmpl.format(s=_seg(_id))))
for _id in WEIRD_IDS:
    ESCAPE_STEPS.append((["--json", "auth", "org", _id], None))
CASES = CASES + [("api path escaping", [login(), *[s[0] for s in ESCAPE_STEPS]])]

def path_escape_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    if pl[0] != bl[0]: return False
    for (pa, pc, po, pe), (ba, bc, bo, be), (_, expected) in zip(pl[1:], bl[1:], ESCAPE_STEPS):
        if pa != ba or pc != bc or pe != be or pc != 0: return False
        if expected is not None:
            try: answer = _json.loads(bo)
            except ValueError: return False
            if answer.get("echo", {}).get("path") != expected: return False
        else:
            seg = _seg(ba[-1])
            try: answer = _json.loads(bo)
            except ValueError: return False
            if answer.get("id") != seg: return False
    return True

CASES = CASES + [
    ("damaged session json", [("write", "../home/.jumpserver-cli/session.json", "{"),
        ["auth", "status"], ["--json", "auth", "status"], ["asset", "list"], login(), ["auth", "org"], ["auth", "logout"]]),
    ("damaged session non object", [("write", "../home/.jumpserver-cli/session.json", "[]"),
        ["auth", "status"], login()]),
    ("damaged session unknown field", [("write", "../home/.jumpserver-cli/session.json", '{"base_url": "' + BASE + '", "zzz": 1}'),
        ["auth", "status"], login()]),
    ("damaged session invalid utf8", [("write", "../home/.jumpserver-cli/session.json", b'{"token": "\xff"}'),
        ["auth", "status"], login()]),
    ("damaged session directory", [("sh", "mkdir -p ../home/.jumpserver-cli/session.json"),
        ["auth", "status"], login()]),
    ("unsafe home is refused", [("sh", "mkdir -p .jumpserver-cli && cat > .jumpserver-cli/session.json <<'JSON'\n" + HOME_PLANT + "\nJSON"),
        ("env", {"HOME": "."}), ["auth", "status"],
        ("env", {"HOME": ""}), ["auth", "status"], ["--json", "auth", "status"],
        ("env", {"HOME": "rel"}), ["auth", "status"],
        ("env", {"HOME": "\udcff"}), ["auth", "status"],
        ("env", {"HOME": "."}), login(),
        ("env", {"HOME": ""})]),
    ("env invalid bytes", [
        ("env", {"JUMPSERVER_URL": BASE + "/\udcff"}), ["auth", "login"],
        ("env", {"JUMPSERVER_URL": BASE, "JUMPSERVER_USERNAME": "ad\udcffmin", "JUMPSERVER_PASSWORD": "pw"}), ["auth", "login"],
        ("env", {"JUMPSERVER_URL": BASE, "JUMPSERVER_USERNAME": "admin", "JUMPSERVER_PASSWORD": "p\udcffw"}), ["auth", "login"],
        ("env", {}),
    ]),
    ("env invalid bytes overridden by cli", [
        ("env", {"JUMPSERVER_URL": BASE + "/\udcff"}), login(), ("env", {"JUMPSERVER_URL": ""}), ["auth", "logout"],
        ("env", {"JUMPSERVER_USERNAME": "ad\udcffmin", "JUMPSERVER_PASSWORD": "p\udcffw"}), login(), ("env", {"JUMPSERVER_USERNAME": "", "JUMPSERVER_PASSWORD": ""}), ["auth", "logout"],
    ]),
]


# ── confirmations on a terminal (pty) ────────────────────────────────────────
import atexit, pathlib, shutil, subprocess
from tmpdir import mkdtemp as _mkdtemp
_BIN = pathlib.Path(_mkdtemp("jumpserver-pty-"))
atexit.register(shutil.rmtree, _BIN, True)
_BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-jumpserver"
_HARNESS = pathlib.Path(__file__).resolve().parents[3] / "jumpserver" / "agent-harness"
RUN = _BIN / "run-jumpserver"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  PYTHONPATH="$PYTHONPATH:{_HARNESS}" exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-jumpserver'; from cli_anything.jumpserver.jumpserver_cli import cli_main; cli_main()" "$@"
else
  exec "{_BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
PTY_SCRIPT = r"""import os, pty, select, subprocess, sys, time
run, outpath, mode = sys.argv[1], sys.argv[2], sys.argv[3]
args = sys.argv[4:]
master, slave = pty.openpty()
env = dict(os.environ)
proc = subprocess.Popen([run, *args], stdin=slave, stdout=slave, stderr=slave, env=env, close_fds=True)
os.close(slave)
out = b""

def read_until(marker, timeout=15.0, after=0):
    global out
    deadline = time.time() + timeout
    while marker not in out[after:]:
        if time.time() > deadline: raise RuntimeError("timeout waiting for " + repr(marker))
        r, _, _ = select.select([master], [], [], 0.05)
        if r:
            try: chunk = os.read(master, 65536)
            except OSError: break
            if not chunk: break
            out += chunk

def send(text):
    os.write(master, text.encode())

try:
    if mode == "yes":
        read_until(b"[y/N]: "); send("y\n")
    elif mode == "invalid":
        read_until(b"[y/N]: "); send("maybe\n")
        read_until(b"Error: invalid input\r\n"); out_marker = b"[y/N]: "
        after = out.rfind(b"Error: invalid input\r\n")
        read_until(out_marker, after=after + 1); send("yes\n")
    elif mode == "no":
        read_until(b"[y/N]: "); send("n\n")
    elif mode == "empty":
        read_until(b"[y/N]: "); send("\n")
    elif mode == "eof":
        read_until(b"[y/N]: "); send("\x04")
except Exception as e:
    out += ("\nSCRIPT_ERROR " + repr(e)).encode()
while True:
    try:
        chunk = os.read(master, 65536)
    except OSError:
        break
    if not chunk: break
    out += chunk
try: rc = proc.wait(timeout=15)
except subprocess.TimeoutExpired:
    proc.kill(); rc = proc.wait()
os.close(master)
with open(outpath, "a") as f:
    f.write(f"---{mode} rc={rc}\n{out.decode('utf8','replace')!r}\n")
"""
PTY_ARGS = [
    ("yes", ["asset", "delete", "a1"]),
    ("invalid", ["asset", "delete", "a1"]),
    ("no", ["asset", "delete", "a1"]),
    ("empty", ["asset", "delete", "a1"]),
    ("eof", ["asset", "delete", "a1"]),
    ("no", ["--json", "user", "delete", "u1"]),
    ("yes", ["user", "reset-password", "u1", "-p", "x"]),
]
CASES = CASES + [("confirmations on a pty", [login(), ("write", "pty_pty.py", PTY_SCRIPT)] +
    [("sh", f'"{sys.executable}" pty_pty.py {str(RUN)!r} pty_out.txt {mode} ' + " ".join(repr(a) for a in args)) for mode, args in PTY_ARGS])]

EMPTY_IDS = [
    ["asset", "update", "", "--name", "N"], ["asset", "delete", "", "--force"],
    ["user", "update", "", "--name", "N"], ["user", "delete", "", "--force"],
    ["user", "reset-password", "", "-p", "x", "--force"], ["user", "unblock", ""],
    ["perm", "update", "", "--name", "N"], ["perm", "delete", "", "--force"],
    ["account", "update", ""], ["account", "delete", "", "--force"],
    ["asset", "node", "delete", "", "--force"], ["asset", "node", "add-assets", "", "-a", "a1"],
    ["session", "kill", "", "--force"],
]
CASES = CASES + [
    ("empty ids are refused before any request", [seed(), *[s for c in EMPTY_IDS for s in both(*c)]]),
    ("retry waits between GET retries", [seed(base_url=BASE + "/slowretry"), ["asset", "list"]]),
    ("Retry-After header controls the wait", [seed(base_url=BASE + "/retryafter"), ["--json", "asset", "list"]]),
    ("same-origin body redirect follows", [
        login(BASE + "/r307same"), ["auth", "status"], ["auth", "logout"],
        login(BASE + "/r308same"), ["--json", "auth", "status"], ["auth", "logout"],
    ]),
    ("cross-origin body redirect is refused", [
        ["auth", "login", "-u", BASE + f"/r307/{PORT2}", "-n", "admin", "-p", "old-secret"],
        ["--json", "auth", "login", "-u", BASE + f"/r308/{PORT2}", "-n", "admin", "-p", "old-secret"],
        seed(base_url=BASE + f"/r307/{PORT2}"),
        ["user", "reset-password", "u1", "-p", "new-secret", "--force"],
        seed(base_url=BASE + f"/r308/{PORT2}"),
        ["--json", "user", "reset-password", "u1", "-p", "new-secret", "--yes"],
        ["auth", "login", "-u", BASE + f"/r307cred/{PORT2}", "-n", "admin", "-p", "old-secret"],
    ]),
]

def empty_id_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for (args, code, out, err) in bl:
        if code != 1 or "cannot be empty" not in err: return False
        if "echo" in out or "echo" in err: return False
    if all(p[1:] == b[1:] for p, b in zip(pl, bl)): return False
    return True

def cross_redirect_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl): return False
    for (args, code, out, err) in bl:
        if code == 0: return False
        if "refusing to follow a redirect that would resend the request body to another origin" not in err: return False
        if f"127.0.0.1:{PORT2}" not in err: return False
        if "hunter2" in err or "user:" in err or "old-secret" in err or "new-secret" in err: return False
    if all(p[1:] == b[1:] for p, b in zip(pl, bl)): return False
    return True

ACCEPTED = {
    "empty ids are refused before any request": ("Blood rejects an empty id with a clear error before any request in commands that delete or change resources", empty_id_check),
    "cross-origin body redirect is refused": ("Blood refuses a 307/308 redirect that would resend a request body to another origin and names the target without credentials", cross_redirect_check),
    "--describe": ("Blood answers --describe; Python has no such option", describe_ok),
    "damaged session json": ("Blood refuses a damaged session file untouched and reports it; Python ignores or replaces it", damaged_check("{")),
    "damaged session non object": ("Blood refuses a non-object session file untouched; Python raises or replaces it", damaged_check("[]")),
    "damaged session unknown field": ("Blood refuses an unknown session field untouched; Python treats it as empty", damaged_check('{"base_url": "' + BASE + '", "zzz": 1}')),
    "damaged session invalid utf8": ("Blood refuses an unreadable session file untouched; Python raises a decode error", damaged_binary_check),
    "damaged session directory": ("Blood refuses a directory in place of the session file and reports it; Python raises", damaged_check(None)),
    "unsafe home is refused": ("Blood refuses an unset, empty, relative or non-UTF-8 HOME; it never uses the current folder or /", home_refused_check),
    "env invalid bytes": ("Blood refuses a JUMPSERVER_* variable that is not UTF-8 instead of treating it as absent", env_bytes_check),
    "api path escaping": ("Blood escapes each id as one path segment so /, .., ?, # and % never change the endpoint", path_escape_check),
}

IO = {
    "plain": ["auth", "status"], "json": ["--json", "auth", "status"], "bad": ["nope"], "env": ENV,
    "own": [
        {"name": "not authenticated plain", "args": ["asset", "list"], "exit": 1, "contains": "Error: Not authenticated. Please login first."},
        {"name": "not authenticated json", "args": ["--json", "asset", "list"], "exit": 1, "contains": '"status": "error"'},
        {"name": "status stdout full", "args": ["auth", "status"], "out": "full", "exit": 120},
        {"name": "status stdout closed", "args": ["auth", "status"], "out": "closed", "exit": 1},
        {"name": "json error stderr full", "args": ["--json", "asset", "list"], "err": "full", "exit": 120},
        {"name": "json error stderr closed", "args": ["--json", "asset", "list"], "err": "closed", "exit": 120},
    ],
}
