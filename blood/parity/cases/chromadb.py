import json, urllib.request
from _server import start
from _checks import answers_describe, interactive_not_ported
PORT = start("fake_chromadb.py")
BASE = f"http://127.0.0.1:{PORT}"
SERIAL = True
RESET = ("call", lambda: urllib.request.urlopen(BASE + "/__reset").read())
H = ["--host", BASE]
def both(*a):
    return [H + list(a), H + ["--json"] + list(a)]
def at(host, *a):
    h = ["--host", host]
    return [h + list(a), h + ["--json"] + list(a)]

BIG = "9" * 25
HUGE = "9" * 4301

CASES = [
    ("help", [["--help"]] + [[g, "--help"] for g in ("server", "collection", "document", "query")]
        + [["server", "heartbeat", "--help"], ["server", "version", "--help"],
           ["collection", "create", "--help"], ["collection", "delete", "--help"], ["collection", "info", "--help"], ["collection", "list", "--help"],
           ["document", "add", "--help"], ["document", "get", "--help"], ["document", "delete", "--help"], ["document", "count", "--help"],
           ["query", "search", "--help"]]),
    ("usage", [["server"], ["collection"], ["document"], ["query"], ["nope"], ["server", "nope"],
        ["collection", "create"], ["collection", "delete"], ["collection", "info"],
        ["document", "add"], ["document", "add", "--collection", "c"], ["document", "add", "--collection", "c", "--id", "a"],
        ["document", "add", "--collection", "c", "--document", "d"],
        ["document", "get"], ["document", "delete"], ["document", "count"], ["query", "search"],
        ["query", "search", "--collection", "c"], ["query", "search", "--text", "t"],
        ["collection", "info", "a", "b"], ["server", "heartbeat", "x"],
        ["document", "get", "--collection", "c", "--limit", "x"], ["document", "get", "--collection", "c", "--offset", "-"],
        ["query", "search", "--collection", "c", "--text", "t", "--n-results", "1.5"],
        ["document", "get", "--collection", "c", "--limit", HUGE],
        ["document", "get", "--collection", "c", "--limit", HUGE, "--offset", "abc"],
        ["document", "get", "--collection", "c", "--offset", "abc", "--limit", HUGE],
        ["document", "get", "--limit", HUGE],
        ["query", "search", "--collection", "c", "--text", "t", "--n-results", HUGE],
        ["query", "search", "--text", "t", "--n-results", HUGE],
        ["--jsn", "server", "heartbeat"], ["server", "heartbeat", "--json"], ["--host"],
        ["repl"], ["--json", "repl"]]),
    ("server", [RESET, *both("server", "heartbeat"), *both("server", "version"),
        *at(BASE + "/json/bad", "server", "heartbeat"), *at(BASE + "/json/empty", "server", "version"),
        *at(BASE + "/json/space", "server", "heartbeat"),
        *at(BASE + "/status/404", "server", "heartbeat"), *at(BASE + "/status/500", "server", "version")]),
    ("collections", [RESET, *both("collection", "list"),
        *both("collection", "create", "--name", "base", "--metadata", '{"a": 1, "ñ": "x"}'),
        *both("collection", "create", "--name", "plain"),
        *both("collection", "create", "--name", "base"),
        *both("collection", "create", "--name", "emptymeta", "--metadata", "{}"),
        *both("collection", "create", "--name", "nullmeta", "--metadata", "null"),
        *both("collection", "create", "--name", "emptystrmeta", "--metadata", ""),
        *both("collection", "create", "--name", "spacemeta", "--metadata", "  "),
        *both("collection", "create", "--name", "badmeta", "--metadata", "{bad"),
        *both("collection", "list"),
        *both("collection", "info", "base"), *both("collection", "info", "plain"), *both("collection", "info", "missing"),
        *both("collection", "delete", "--name", "plain"), *both("collection", "delete", "--name", "plain"),
        *both("collection", "list"), *both("collection", "delete", "--name", "base"),
        *at(BASE + "/status/500", "collection", "list"), *at(BASE + "/status/500", "collection", "create", "--name", "x"),
        *at(BASE + "/status/500", "collection", "delete", "--name", "x"), *at(BASE + "/status/500", "collection", "info", "x")]),
    ("documents", [RESET,
        *both("collection", "create", "--name", "docs", "--metadata", '{"k": "v"}'),
        *both("document", "count", "--collection", "docs"),
        *both("document", "add", "--collection", "docs", "--id", "d1", "--document", "uno"),
        *both("document", "add", "--collection", "docs", "--id", "d2", "--document", "dos ñ 🗺️", "--metadata", '{"n": 2}'),
        *both("document", "add", "--collection", "docs", "--id", "d3", "--id", "d4", "--document", "tres", "--document", "cuatro",
              "--metadata", '{"a": 1}', "--metadata", '{"b": 2}'),
        *both("document", "add", "--collection", "docs", "--id", "d5", "--document", "larga " + "x" * 100, "--metadata", "{bad"),
        *both("document", "add", "--collection", "missing", "--id", "x", "--document", "y"),
        *both("document", "add", "--collection", "missing", "--id", "x", "--document", "y", "--metadata", "{bad"),
        *both("document", "count", "--collection", "docs"),
        *both("document", "get", "--collection", "docs"),
        *both("document", "get", "--collection", "docs", "--id", "d2"),
        *both("document", "get", "--collection", "docs", "--id", "d1", "--id", "d4"),
        *both("document", "get", "--collection", "docs", "--limit", "2"),
        *both("document", "get", "--collection", "docs", "--offset", "2"),
        *both("document", "get", "--collection", "docs", "--limit", "2", "--offset", "1"),
        *both("document", "get", "--collection", "docs", "--limit", BIG),
        *both("document", "get", "--collection", "missing"),
        *both("document", "delete", "--collection", "docs", "--id", "d1"),
        *both("document", "delete", "--collection", "docs", "--id", "d1", "--id", "d2"),
        *both("document", "delete", "--collection", "missing", "--id", "x"),
        *both("document", "count", "--collection", "docs"),
        *both("document", "get", "--collection", "docs"),
        *both("document", "add", "--collection", "docs", "--id", "", "--document", ""),
        *both("document", "add", "--collection", "docs", "--id", "e", "--document", "x", "--metadata", ""),
        *both("document", "get", "--collection", "docs", "--id", ""),
        *both("document", "count", "--collection", "docs"),
    ]),
    ("query", [RESET,
        *both("collection", "create", "--name", "q"),
        *both("query", "search", "--collection", "q", "--text", "hola"),
        *both("document", "add", "--collection", "q", "--id", "a", "--document", "primero ñ", "--metadata", '{"m": 1}'),
        *both("document", "add", "--collection", "q", "--id", "b", "--id", "c", "--document", "segundo", "--document", "tercero"),
        *both("query", "search", "--collection", "q", "--text", "hola"),
        *both("query", "search", "--collection", "q", "--text", "hola ñ 🗺️", "--n-results", "1"),
        *both("query", "search", "--collection", "q", "--text", "x", "--n-results", "0"),
        *both("query", "search", "--collection", "q", "--text", "x", "--n-results", "-1"),
        *both("query", "search", "--collection", "q", "--text", "x", "--n-results", BIG),
        *both("query", "search", "--collection", "missing", "--text", "x"),
    ]),
    ("echo bodies", [RESET,
        *both("collection", "create", "--name", "echo-c", "--metadata", '{"z": [1, 2]}'),
        *both("document", "add", "--collection", "echo-c", "--id", "e1", "--document", "texto"),
        *both("document", "add", "--collection", "echo-c", "--id", "e2", "--id", "e3", "--document", "a", "--document", "b",
              "--metadata", '{"k": true}', "--metadata", '{"n": 1.5}'),
        *both("document", "get", "--collection", "echo-c"),
        *both("document", "get", "--collection", "echo-c", "--id", "e2", "--limit", "5", "--offset", "1"),
        *both("document", "get", "--collection", "echo-c", "--limit", BIG),
        *both("document", "delete", "--collection", "echo-c", "--id", "e1"),
        *both("query", "search", "--collection", "echo-c", "--text", "consulta ñ", "--n-results", "7"),
        *both("query", "search", "--collection", "echo-c", "--text", ""),
        *both("document", "count", "--collection", "echo-c"),
        *both("document", "get", "--collection", "echo-c", "--id", ""),
    ]),

    ("non-finite metadata", [RESET,
        *both("collection", "create", "--name", "finite", "--metadata", '{"k": 1.5}'),
        *both("collection", "create", "--name", "nan", "--metadata", '{"k": NaN}'),
        *both("collection", "create", "--name", "posinf", "--metadata", '{"k": Infinity}'),
        *both("collection", "create", "--name", "neginf", "--metadata", '{"k": -Infinity}'),
        *both("collection", "create", "--name", "bigexp", "--metadata", '{"k": 1e999}'),
        *both("collection", "create", "--name", "nested", "--metadata", '{"a": [{"b": -1e999}]}'),
        *both("document", "add", "--collection", "finite", "--id", "d1", "--document", "x", "--metadata", '{"k": NaN}'),
        *both("document", "add", "--collection", "finite", "--id", "d1", "--document", "x", "--metadata", '{"k": Infinity}'),
        *both("document", "add", "--collection", "finite", "--id", "d1", "--document", "x", "--metadata", '{"k": 1e999}'),
        *both("document", "add", "--collection", "finite", "--id", "d1", "--document", "x", "--metadata", '{"ok": 1}', "--metadata", '{"k": NaN}'),
        *both("document", "count", "--collection", "finite"),
        *both("collection", "list"),
    ]),

]
SHAPES = [
    ("shape heartbeat", [RESET] + [s for k in ("badheartbeat", "strheartbeat", "nullheartbeat", "intheartbeat")
        for s in at(BASE + "/shape/" + k, "server", "heartbeat")]),
    ("shape version", [RESET] + [s for k in ("nullversion", "numversion") for s in at(BASE + "/shape/" + k, "server", "version")]),
    ("shape collections", [RESET] + [s for k in ("colsdict", "colsint", "colsitems") for s in at(BASE + "/shape/" + k, "collection", "list")]
        + [s for k in ("badheartbeat", "strheartbeat") for s in at(BASE + "/shape/" + k, "collection", "list")]),
    ("shape info", [RESET] + [s for k in ("infonull", "infolist", "infomissingid", "infometa", "infometaempty")
        for s in at(BASE + "/shape/" + k, "collection", "info", "x")]),
    ("shape get", [RESET] + [s for k in ("getempty", "getnull", "getnoids", "getshortdocs", "getshortmeta",
        "getnonstr", "getmetanull", "getlongdocs", "getidsempty", "getbigdict") for s in at(BASE + "/shape/" + k, "document", "get", "--collection", "x")]),
    ("shape add and delete", [RESET] + [s for k in ("addobj", "addnull") for s in at(BASE + "/shape/" + k, "document", "add", "--collection", "x", "--id", "a", "--document", "d")]
        + [s for k in ("addobj", "addnull") for s in at(BASE + "/shape/" + k, "document", "delete", "--collection", "x", "--id", "a")]),
    ("shape count", [RESET] + [s for k in ("cntstr", "cntnull") for s in at(BASE + "/shape/" + k, "document", "count", "--collection", "x")]),
    ("shape query", [RESET] + [s for k in ("qempty", "qids", "qemptyout", "qshort", "qnonstr", "qlongdoc", "qmetanull", "qbigdict")
        for s in at(BASE + "/shape/" + k, "query", "search", "--collection", "x", "--text", "t")]),
]
CASES += SHAPES

CASES += [
    ("connection", [
        *at("http://127.0.0.1:1", "server", "heartbeat"),
        *at("http://127.0.0.1:1", "server", "version"),
        *at("http://127.0.0.1:1", "collection", "list"),
        *at("http://127.0.0.1:1/api/v2", "document", "count", "--collection", "c"),
        *at("HTTP://127.0.0.1:1", "server", "heartbeat"),
        *at("http://127.0.0.1:1", "query", "search", "--collection", "c", "--text", "t"),
        *at("http://nonexistent.invalid", "server", "heartbeat"),
    ]),
    ("bad hosts", [
        *at("", "server", "heartbeat"),
        *at("/x", "server", "heartbeat"),
        *at("/x/", "collection", "list"),
        *at("localhost:1", "server", "heartbeat"),
        *at("ftp://x", "server", "heartbeat"),
        *at("http://", "server", "heartbeat"),
        *at("http://127.0.0.1:99999", "server", "heartbeat"),
        *at("http://[bad", "server", "heartbeat"),
        *at("http://[bad]x", "server", "heartbeat"),
        *at("http://x:y", "server", "heartbeat"),
        *at("http://x:1:2", "server", "heartbeat"),
        *at("http://x y", "server", "heartbeat"),
        *at("http://x:-1", "server", "heartbeat"),
        *at("http://user:hunter2@[bad", "server", "heartbeat"),
        *at("http://user:hunter2@127.0.0.1:1", "server", "heartbeat"),
        *at("http://user:hunter2@nonexistent.invalid", "server", "version"),
    ]),
    ("cut after send", [
        *at(BASE + "/close", "server", "heartbeat"),
        *at(BASE + "/cutbody", "server", "heartbeat"),
    ]),

]

def odd_names_case():
    names = ["a/b", "..", ".", "a?b", "a%2Fb", "a b", "ñ 🗺️", "a#b", "a+b"]
    steps = [RESET]
    for n in names:
        steps += both("collection", "create", "--name", n)
    steps += both("collection", "list")
    for n in names:
        steps += both("collection", "info", n)
    steps += [H + ["document", "add", "--collection", "a/b", "--id", "x", "--document", "d"]]
    steps += [H + ["--json", "document", "count", "--collection", "a/b"]]
    steps += [H + ["document", "add", "--collection", "..", "--id", "x", "--document", "d"]]
    steps += [H + ["document", "get", "--collection", ".."]]
    return ("odd collection names", steps)
CASES.append(odd_names_case())

def odd_ids_case():
    steps = [RESET]
    steps += both("collection", "create", "--name", "weirdid")
    steps += [H + ["collection", "info", "weirdid"]]
    steps += [H + ["document", "add", "--collection", "weirdid", "--id", "w", "--document", "d"]]
    steps += [H + ["--json", "document", "get", "--collection", "weirdid"]]
    steps += [H + ["--json", "query", "search", "--collection", "weirdid", "--text", "t"]]
    return ("collection id in path", steps)
CASES.append(odd_ids_case())

def collection_id_types_case():
    steps = [RESET]
    for kind in ("idint", "idnull", "idbool", "idfloat", "idlist", "idbig"):
        steps += at(BASE + "/shape/" + kind, "document", "count", "--collection", "x")
    for args in (("document", "add", "--collection", "x", "--id", "a", "--document", "d"),
            ("document", "get", "--collection", "x"),
            ("document", "delete", "--collection", "x", "--id", "a"),
            ("query", "search", "--collection", "x", "--text", "t")):
        steps += at(BASE + "/shape/idint", *args)
    return ("collection id types", steps)
CASES.append(collection_id_types_case())

def action_errors_case():
    steps = []
    for prefix in ("actbad", "act500", "actempty", "act404"):
        host = BASE + "/" + prefix
        for args in (("document", "add", "--collection", "x", "--id", "a", "--document", "d"),
                ("document", "get", "--collection", "x"),
                ("document", "delete", "--collection", "x", "--id", "a"),
                ("document", "count", "--collection", "x"),
                ("query", "search", "--collection", "x", "--text", "t")):
            steps += at(host, *args)
    return ("action errors", steps)
CASES.append(action_errors_case())

def userinfo_status_case():
    steps = [RESET]
    for code in ("404", "500"):
        for args in (("server", "heartbeat"), ("collection", "list")):
            steps += at("http://user:hunter2@127.0.0.1:" + str(PORT) + "/status/" + code, *args)
    return ("userinfo in status errors", steps)
CASES.append(userinfo_status_case())

CASES += [
    ("root environment", [
        RESET,
        ("env", {"CHROMADB_CLI_HOST": BASE}),
        ["collection", "list"],
        ["--json", "collection", "list"],
        ["collection", "create", "--name", "env-c", "--metadata", '{"k": 1}'],
        ["collection", "info", "env-c"],
        ["collection", "delete", "--name", "env-c"],
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_USE_JSON": "1"}),
        ["server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_USE_JSON": "false"}),
        ["server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_USE_JSON": "  "}),
        ["server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_USE_JSON": "maybe"}),
        ["server", "heartbeat"],
        ["--json", "server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": "", "CHROMADB_CLI_USE_JSON": "maybe"}),
        ["--help"],
        ("env", {"CHROMADB_CLI_HOST": "", "CHROMADB_CLI_USE_JSON": ""}),
        ["--host", BASE, "server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": "http://127.0.0.1:1"}),
        ["--host", BASE, "server", "heartbeat"],
    ]),
    ("subcommand env value", [RESET,
        ("env", {"CHROMADB_CLI_HOST": BASE}),
        ["collection", "create", "--name", "victim"],
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_COLLECTION_DELETE_NAME": "victim"}),
        ["collection", "delete"],
    ]),
    ("subcommand env with --name", [RESET,
        ("env", {"CHROMADB_CLI_HOST": BASE}),
        ["collection", "create", "--name", "victim"],
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_COLLECTION_DELETE_NAME": "victim"}),
        ["collection", "delete", "--name", "victim"],
    ]),
    ("unrelated subcommand env", [RESET,
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_COLLECTION_DELETE_NAME": "victim"}),
        ["collection", "list"],
    ]),
    ("empty subcommand env", [RESET,
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_COLLECTION_DELETE_NAME": ""}),
        ["collection", "delete"],
    ]),
    ("non-UTF-8 arguments", [RESET,
        H + ["collection", "create", "--name", "docs"],
        H + ["document", "delete", "--collection", "docs", "--id", "caf\udce8"],
        H + ["--json", "document", "delete", "--collection", "docs", "--id", "caf\udce8"],
    ]),
    ("non-UTF-8 environment", [RESET,
        ("env", {"CHROMADB_CLI_HOST": BASE + "/x\udce8"}),
        ["server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": "http://127.0.0.1:1\udce8"}),
        ["--host", BASE, "server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": BASE, "CHROMADB_CLI_USE_JSON": "1\udce8"}),
        ["server", "heartbeat"],
        ("env", {"CHROMADB_CLI_HOST": BASE + "/x\udce8", "CHROMADB_CLI_USE_JSON": "1"}),
        ["server", "heartbeat"],
    ]),
    ("userinfo in unsupported host", [
        *at("ftp://user:hunter2@x", "server", "heartbeat"),
        *at("localhost:1", "server", "version"),
        *at("http://user:hunter2@x:99999", "server", "heartbeat"),
    ]),
    ("interactive mode", [[], ["--json"]]),
    ("--describe", [["--describe"]]),
    ("stdin ignored", [("stdin", "hola ñ\n"), ["--host", BASE, "--json", "server", "heartbeat"], ("stdin", None), ["--host", BASE, "server", "version"]]),
]


def _base_of(args):
    return args[args.index("--host") + 1]

def check_odd_names(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 42 or len(bl) != 42: return False
    for i in range(20):
        if pl[i] != bl[i]: return False
    names = ["a/b", "..", ".", "a?b", "a%2Fb", "a b", "ñ 🗺️", "a#b", "a+b"]
    ids = [f"col-{i+1}" for i in range(9)]
    def section(title):
        return "\n  " + title + "\n  " + "─" * len(title) + "\n"
    for j, name in enumerate(names):
        for variant in (0, 1):
            i = 20 + j * 2 + variant
            pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
            if pa != ba: return False
            js = "--json" in pa
            base = _base_of(pa)
            coll = f"{base}/api/v2/tenants/default_tenant/databases/default_database/collections/"
            if name in ("a/b", "a?b", "a#b"):
                msg = f"404 Client Error: Not Found for url: {coll}{name}"
                if js:
                    if (pc, po, pe) != (1, json.dumps({"error": msg}, indent=2) + "\n", ""): return False
                    if (bc, bo, be) != (0, json.dumps({"id": ids[j], "name": name, "metadata": None}, indent=2) + "\n", ""): return False
                else:
                    if (pc, po, pe) != (1, "", f"  ✗ Failed to get collection info: {msg}\n"): return False
                    exp = section(f"Collection: {name}") + f"  ID: {ids[j]}\n  Name: {name}\n  Metadata: {{}}\n"
                    if (bc, bo, be) != (0, exp, ""): return False
            elif name in (".", ".."):
                tail = "collections/" if name == "." else ""
                msg = f"404 Client Error: Not Found for url: {base}/api/v2/tenants/default_tenant/databases/default_database/{tail}"
                refusal = f"Refusing path segment '{name}'"
                if js:
                    if (pc, po, pe) != (1, json.dumps({"error": msg}, indent=2) + "\n", ""): return False
                    if (bc, bo, be) != (1, json.dumps({"error": refusal}, indent=2) + "\n", ""): return False
                else:
                    if (pc, po, pe) != (1, "", f"  ✗ Failed to get collection info: {msg}\n"): return False
                    if (bc, bo, be) != (1, "", f"  ✗ Failed to get collection info: {refusal}\n"): return False
            elif name == "a%2Fb":
                if js:
                    if (pc, po, pe) != (0, json.dumps({"id": "col-1", "name": "a/b", "metadata": None}, indent=2) + "\n", ""): return False
                    if (bc, bo, be) != (0, json.dumps({"id": "col-5", "name": "a%2Fb", "metadata": None}, indent=2) + "\n", ""): return False
                else:
                    exp_py = section("Collection: a%2Fb") + "  ID: col-1\n  Name: a/b\n  Metadata: {}\n"
                    exp_bl = section("Collection: a%2Fb") + "  ID: col-5\n  Name: a%2Fb\n  Metadata: {}\n"
                    if (pc, po, pe) != (0, exp_py, ""): return False
                    if (bc, bo, be) != (0, exp_bl, ""): return False
            else:
                if (pc, po, pe) != (bc, bo, be): return False
    base = _base_of(pl[20][0])
    coll = f"{base}/api/v2/tenants/default_tenant/databases/default_database/collections/"
    # 38: add a/b plain
    if pl[38][0] != bl[38][0]: return False
    msg = f"404 Client Error: Not Found for url: {coll}a/b"
    if tuple(pl[38][1:]) != (1, "", f"  ✗ Failed to add documents: {msg}\n"): return False
    if tuple(bl[38][1:]) != (0, "  ✓ Added 1 document(s) to 'a/b'\n", ""): return False
    # 39: count a/b --json
    if pl[39][0] != bl[39][0]: return False
    if tuple(pl[39][1:]) != (1, json.dumps({"error": msg}, indent=2) + "\n", ""): return False
    if tuple(bl[39][1:]) != (0, json.dumps({"collection": "a/b", "count": 1}, indent=2) + "\n", ""): return False
    # 40: add .. plain; 41: get .. plain
    msg_root = f"404 Client Error: Not Found for url: {base}/api/v2/tenants/default_tenant/databases/default_database/"
    if pl[40][0] != bl[40][0]: return False
    if tuple(pl[40][1:]) != (1, "", f"  ✗ Failed to add documents: {msg_root}\n"): return False
    if tuple(bl[40][1:]) != (1, "", "  ✗ Failed to add documents: Refusing path segment '..'\n"): return False
    if pl[41][0] != bl[41][0]: return False
    if tuple(pl[41][1:]) != (1, "", f"  ✗ Failed to get documents: {msg_root}\n"): return False
    if tuple(bl[41][1:]) != (1, "", "  ✗ Failed to get documents: Refusing path segment '..'\n"): return False
    return True

def check_odd_ids(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 6 or len(bl) != 6: return False
    for i in range(3):
        if pl[i] != bl[i]: return False
    if pl[3][0] != bl[3][0]: return False
    base = _base_of(pl[3][0])
    coll = f"{base}/api/v2/tenants/default_tenant/databases/default_database/collections/id/with%20space/"
    msg = f"404 Client Error: Not Found for url: {coll}add"
    if tuple(pl[3][1:]) != (1, "", f"  ✗ Failed to add documents: {msg}\n"): return False
    if tuple(bl[3][1:]) != (0, "  ✓ Added 1 document(s) to 'weirdid'\n", ""): return False
    if pl[4][0] != bl[4][0]: return False
    msg_get = f"404 Client Error: Not Found for url: {coll}get"
    if tuple(pl[4][1:]) != (1, json.dumps({"error": msg_get}, indent=2) + "\n", ""): return False
    if tuple(bl[4][1:]) != (0, json.dumps({"ids": ["w"], "documents": ["d"], "metadatas": [None]}, indent=2) + "\n", ""): return False
    if pl[5][0] != bl[5][0]: return False
    msg_q = f"404 Client Error: Not Found for url: {coll}query"
    if tuple(pl[5][1:]) != (1, json.dumps({"error": msg_q}, indent=2) + "\n", ""): return False
    exp_q = json.dumps({"ids": [["w"]], "documents": [["d"]], "metadatas": [[None]], "distances": [[0.1]]}, indent=2) + "\n"
    if tuple(bl[5][1:]) != (0, exp_q, ""): return False
    return True

def check_cut(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 4 or len(bl) != 4: return False
    for i in (0, 1):
        if pl[i] != bl[i]: return False
    py_msg = "('Connection broken: IncompleteRead(3 bytes read, 97 more expected)', IncompleteRead(3 bytes read, 97 more expected))"
    bl_msg = "('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))"
    for i, js in ((2, False), (3, True)):
        if pl[i][0] != bl[i][0]: return False
        if js:
            if tuple(pl[i][1:]) != (1, json.dumps({"error": py_msg}, indent=2) + "\n", ""): return False
            if tuple(bl[i][1:]) != (1, json.dumps({"error": bl_msg}, indent=2) + "\n", ""): return False
        else:
            if tuple(pl[i][1:]) != (1, "", f"  ✗ Server unreachable: {py_msg}\n"): return False
            if tuple(bl[i][1:]) != (1, "", f"  ✗ Server unreachable: {bl_msg}\n"): return False
    return True

def check_userinfo(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 6 or len(bl) != 6: return False
    for i in (0, 1, 4, 5):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba: return False
        if "hunter2" not in po + pe: return False
        if (pc, po.replace("user:hunter2@", ""), pe.replace("user:hunter2@", "")) != (bc, bo, be): return False
        if "hunter2" in bo + be or "user:" in bo + be: return False
    for i in (2, 3):
        if pl[i] != bl[i]: return False
    return True

def check_subcommand_env_value(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 2 or len(bl) != 2 or pl[0] != bl[0]: return False
    if tuple(pl[1][1:]) != (0, "  ✓ Collection 'victim' deleted\n", ""): return False
    return tuple(bl[1][1:]) == (1, "", "  ✗ Subcommand environment variables are not supported yet: CHROMADB_CLI_COLLECTION_DELETE_NAME\n")

def check_subcommand_env_cli(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 2 or len(bl) != 2 or pl[0] != bl[0]: return False
    if pl[1][0] != bl[1][0]: return False
    if tuple(pl[1][1:]) != (0, "  ✓ Collection 'victim' deleted\n", ""): return False
    return tuple(bl[1][1:]) == (1, "", "  ✗ Subcommand environment variables are not supported yet: CHROMADB_CLI_COLLECTION_DELETE_NAME\n")

def check_userinfo_status(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 8 or len(bl) != 8: return False
    for i in range(8):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba: return False
        if "hunter2" not in po + pe: return False
        if (pc, po.replace("user:hunter2@", ""), pe.replace("user:hunter2@", "")) != (bc, bo, be): return False
        if "hunter2" in bo + be or "user:" in bo + be: return False
    return True

def check_non_utf8_args(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 3 or len(bl) != 3 or pl[0] != bl[0]: return False
    for i in (1, 2):
        if pl[i][0] != bl[i][0]: return False
    if pl[1][1] != 0 or pl[2][1] != 0: return False
    if tuple(bl[1][1:]) != (1, "", "  ✗ Argument is not valid UTF-8\n"): return False
    if tuple(bl[2][1:]) != (1, json.dumps({"error": "Argument is not valid UTF-8"}, indent=2) + "\n", ""): return False
    return True

def check_non_utf8_env(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 4 or len(bl) != 4: return False
    if pl[1] != bl[1] or pl[1][1] != 0: return False
    for i in (0, 2, 3):
        if pl[i][0] != bl[i][0]: return False
    if tuple(bl[0][1:]) != (1, "", "  ✗ Environment variable CHROMADB_CLI_HOST is not valid UTF-8\n"): return False
    if tuple(bl[2][1:]) != (1, "", "  ✗ Environment variable CHROMADB_CLI_USE_JSON is not valid UTF-8\n"): return False
    if tuple(bl[3][1:]) != (1, json.dumps({"error": "Environment variable CHROMADB_CLI_HOST is not valid UTF-8"}, indent=2) + "\n", ""): return False
    for i in (0, 2, 3):
        if pl[i][1:] == bl[i][1:]: return False
    return True

ACCEPTED = {
    "interactive mode": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-chromadb")),
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option",
        answers_describe("cli-anything-chromadb", ["collection create", "collection delete", "collection info", "collection list",
            "document add", "document count", "document delete", "document get", "query search", "server heartbeat", "server version"])),
    "odd collection names": ("collection names are encoded as one path segment and '.'/'..' are refused", check_odd_names),
    "collection id in path": ("the collection id returned by the server is encoded as one path segment", check_odd_ids),
    "cut after send": ("a response cut mid-body reports the shared network layer's wording and never says it could not connect", check_cut),
    "userinfo in unsupported host": ("userinfo is left out of connection parse errors", check_userinfo),
    "subcommand env value": ("subcommand environment variables are refused before any request", check_subcommand_env_value),
    "subcommand env with --name": ("subcommand environment variables are refused before any request", check_subcommand_env_cli),
    "userinfo in status errors": ("userinfo is left out of HTTP status error messages", check_userinfo_status),
    "non-UTF-8 arguments": ("non-UTF-8 argument bytes are refused before any request", check_non_utf8_args),
    "non-UTF-8 environment": ("non-UTF-8 environment values that would be used are refused before any request", check_non_utf8_env),
}

IO = {
    "plain": ["--help"], "json": ["--json", "--help"], "bad": ["nope"],
    "own": [
        {"name": "heartbeat plain", "args": H + ["server", "heartbeat"], "exit": 0, "contains": "ChromaDB server is alive"},
        {"name": "heartbeat plain stdout /dev/full", "args": H + ["server", "heartbeat"], "out": "full", "exit": 120},
        {"name": "heartbeat plain stdout closed pipe", "args": H + ["server", "heartbeat"], "out": "closed", "exit": 1},
        {"name": "heartbeat --json", "args": H + ["--json", "server", "heartbeat"], "exit": 0, "contains": "\"nanosecond_heartbeat\""},
        {"name": "heartbeat --json stdout /dev/full", "args": H + ["--json", "server", "heartbeat"], "out": "full", "exit": 120},
        {"name": "heartbeat --json stdout closed pipe", "args": H + ["--json", "server", "heartbeat"], "out": "closed", "exit": 1},
        {"name": "heartbeat error plain stderr /dev/full", "args": ["--host", "http://127.0.0.1:1", "server", "heartbeat"], "err": "full", "exit": 120},
        {"name": "heartbeat error plain stderr closed pipe", "args": ["--host", "http://127.0.0.1:1", "server", "heartbeat"], "err": "closed", "exit": 120},
        {"name": "heartbeat error --json", "args": ["--host", "http://127.0.0.1:1", "--json", "server", "heartbeat"], "exit": 1, "contains": "\"error\""},
        {"name": "heartbeat error --json stdout /dev/full", "args": ["--host", "http://127.0.0.1:1", "--json", "server", "heartbeat"], "out": "full", "exit": 120},
        {"name": "heartbeat error --json stdout closed pipe", "args": ["--host", "http://127.0.0.1:1", "--json", "server", "heartbeat"], "out": "closed", "exit": 1},
    ],
}
