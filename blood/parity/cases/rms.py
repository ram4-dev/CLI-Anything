"""Every command of cli-anything-rms against parity/fake_rms.py (no real Teltonika server)."""
import atexit, json, os, pathlib, shlex, shutil, subprocess, sys, urllib.request
from _server import start
from _checks import interactive_not_ported, answers_describe
from tmpdir import mkdtemp

PORT = start("fake_rms.py")
BASE = f"http://127.0.0.1:{PORT}"
OTHER_PORT = start("fake_rms.py")
OTHER_BASE = f"http://127.0.0.1:{OTHER_PORT}"
ENV = {"RMS_API_TOKEN": "test-token-123", "RMS_API_BASE": BASE}
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "rms" / "agent-harness"
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-rms"
BIN = pathlib.Path(mkdtemp("rms-run-"))
atexit.register(shutil.rmtree, BIN, True)
RUN = BIN / "run-rms"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  PYTHONPATH="$PYTHONPATH:{HARNESS}" exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-rms'; from cli_anything.rms.rms_cli import main; main()" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
both = lambda *a: [list(a), ["--json", *a]]

def at(base=None, token="test-token-123"):
    """Environment step selecting the stand-in URL and token."""
    e = {"RMS_API_BASE": base or BASE}
    if token is None:
        e["RMS_API_TOKEN"] = ""
    else:
        e["RMS_API_TOKEN"] = token
    return ("env", e)

def mode(name, token="test-token-123"):
    return at(f"{BASE}/m/{name}", token)

_SPEC = json.loads((pathlib.Path(__file__).resolve().parents[2] / "adapters" / "rms" / "spec.blood").read_text().split('r####"')[1].split('"####')[0])
ALL_HELP = [["--help"]] + [[*n["path"].split(), "--help"] for n in _SPEC["nodes"] if n["path"]]
LIST_COMMANDS = [["alerts", "configs", "list"], ["alerts", "list", "--device", "d"], ["companies", "list"],
    ["configs", "list", "--device", "d"], ["credits", "codes"], ["credits", "list"], ["devices", "list"],
    ["files", "list"], ["hotspots", "list", "--device", "d"], ["location", "history", "d"],
    ["logs", "list", "--device", "d"], ["remote-access", "list", "--device", "d"], ["reports", "list"],
    ["reports", "templates", "list"], ["smtp", "list"], ["tags", "list"], ["users", "list"]]

IDS_FOR_PATHS = ["a/b", "a?b", "a#b", "a%b", "..", ".", "ñ 🗺", "a b", "%2F", "x/../y"]

def escaped_segment(s):
    from urllib.parse import quote
    q = quote(s, safe="")
    if q in (".", ".."):
        q = q.replace(".", "%252E")
    return q

def ids_in_paths(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    idx = 0
    for ident in IDS_FOR_PATHS:
        seg = escaped_segment(ident)
        expected = [("/devices/" + seg, ""), ("/devices/" + seg, ""),
                    ("/device_location/" + seg + "/history", "limit=25&offset=0"), ("/files/" + seg, "")]
        for ep, eq in expected:
            (pa, pc, po, pe), (ba, bc, bo, be) = pl[idx], bl[idx]
            idx += 1
            if pa != ba or bc != 0 or be != "" or bo == "": return False
            try: req = json.loads(bo)["meta"]["request"]
            except Exception: return False
            if req["path"] != ep or req["query"] != eq: return False
    # At least one path differs between the two sides; the checks below say what the port sends.
    differs = False
    idx = 0
    for ident in IDS_FOR_PATHS:
        seg = escaped_segment(ident)
        expected = [("/devices/" + seg, ""), ("/devices/" + seg, ""),
                    ("/device_location/" + seg + "/history", "limit=25&offset=0"), ("/files/" + seg, "")]
        for ep, eq in expected:
            (_, _, po, _), (_, _, bo, _) = pl[idx], bl[idx]
            idx += 1
            try:
                preq = json.loads(po)["meta"]["request"]
                breq = json.loads(bo)["meta"]["request"]
            except Exception: return False
            if breq["path"] != ep or breq["query"] != eq: return False
            if preq["path"] != ep or preq["query"] != eq: differs = True
    return differs

def cut_wording(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    diffs = 0
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if pe == be: continue
        diffs += 1
        if not (be.startswith("CRASH requests.exceptions.") and
                ("connection closed before the response ended" in be or "malformed response" in be or "connection lost" in be)):
            return False
        for bad in ("Failed to establish", "Max retries exceeded", "Could not connect", "could not connect"):
            if bad in be: return False
    return diffs == 8

CASES = [
    ("help everywhere", [["--help"], ["devices", "--help"], ["devices", "list", "--help"], ["files", "upload", "--help"], ["config", "set", "--help"], ["session", "history", "--help"]]),
    ("usage errors", [at(),
        ["nope"], ["devices"], ["devices", "nope"], ["devices", "list", "extra"],
        ["devices", "list", "--status", "maybe"], ["devices", "list", "--limit", "abc"], ["devices", "list", "--json=true"],
        ["--jsn", "devices", "list"], ["files", "upload"], ["files", "upload", "nada.txt"],
        ["config", "set", "nope", "x"], ["config", "set", "api_token"], ["alerts", "configs", "create"],
        ["remote-access", "create"], ["smtp", "update", "1"], ["passwords", "update", "1"],
        ["companies", "update", "1"], ["users", "update", "1"], ["tags", "update", "1"],
        ["hotspots", "update", "1"], ["session", "history", "--limit", "abc"],
        ["--token"], ["-x"], ["devices", "list", "--limit", "999999999999999999999999999999"],
        ["devices", "list", "--json"], ["devices", "--json", "list"], ["--json", "nope"],
    ]),
    ("devices list plain and json", [at(), *both("devices", "list"), *both("devices", "list", "--limit", "5", "--offset", "2"),
        *both("devices", "list", "--status", "online", "--tag", "a", "--tag", "b", "--sort", "-name"),
        *both("devices", "list", "--status", "offline"), *both("devices", "list", "--tag", "ñ 🗺"), *both("devices", "list", "--tag", ""),
    ]),
    ("devices get update delete", [at(), *both("devices", "get", "dev-1"),
        *both("devices", "update", "dev-1", "--name", "Nuevo ñ", "--tag", "x", "--tag", "y"),
        *both("devices", "update", "dev-1"), *both("devices", "update", "dev-1", "--name", ""),
        *both("devices", "delete", "dev-1"), *both("devices", "get", "otro")]),
    ("devices get session file", [at(), ["devices", "get", "dev-1"], ["session", "status"], ["--json", "session", "status"],
        ["devices", "get", "dev-2"], ["--json", "session", "status"], ["session", "history", "-n", "5"], ["session", "clear"],
        ["session", "status"], ["session", "history"], ["session", "history", "-n", "0"], ["session", "history", "-n", "-1"],
    ]),
    ("reports companies users tags", [at(),
        *both("companies", "list"), *both("companies", "get", "c-1"), *both("companies", "create", "--name", "Acme ñ"),
        *both("companies", "update", "c-1", "--name", "Nueva"), *both("companies", "delete", "c-1"),
        *both("users", "list"), *both("users", "get", "u-1"), *both("users", "invite", "--email", "a@b.c", "--role", "admin"),
        *both("users", "invite", "--email", ""), *both("users", "update", "u-1", "--role", "viewer"), *both("users", "delete", "u-1"),
        *both("tags", "list"), *both("tags", "get", "t-1"), *both("tags", "create", "--name", "tag ñ"),
        *both("tags", "update", "t-1", "--name", "otro"), *both("tags", "delete", "t-1"),
        *both("reports", "list"), *both("reports", "get", "r-1"), *both("reports", "create", "--template", "tpl", "--name", "n"),
        *both("reports", "delete", "r-1"),
        *both("reports", "templates", "list"), *both("reports", "templates", "get", "tpl-1"),
        *both("reports", "templates", "create", "--data", '{"a": 1, "b": [true, null, "ñ"]}'),
        *both("reports", "templates", "update", "tpl-1", "--data", '{"name": "x"}'),
        *both("reports", "templates", "delete", "tpl-1"),
        *both("reports", "templates", "create", "--data", '{bad json'),
    ]),
    ("alerts configs locations credits", [at(),
        *both("alerts", "list", "--device", "d-1", "--limit", "3"), *both("alerts", "list", "--device", ""),
        *both("alerts", "get", "a-1"), *both("alerts", "delete", "a-1"),
        *both("alerts", "configs", "list"), *both("alerts", "configs", "get", "ac-1"),
        *both("alerts", "configs", "create", "--data", '{"threshold": 3}'),
        *both("alerts", "configs", "update", "ac-1", "--data", '{"threshold": 4}'),
        *both("alerts", "configs", "delete", "ac-1"), *both("alerts", "configs", "create", "--data", "[]"),
        *both("configs", "list", "--device", "d-1"), *both("configs", "get", "cfg-1"),
        *both("configs", "update", "cfg-1", "--data", '{"x": 1}'),
        *both("location", "get", "d-1"), *both("location", "history", "d-1", "--limit", "4", "--offset", "1"),
        *both("credits", "list"), *both("credits", "transfer", "--code", "ABC123"), *both("credits", "codes"),
    ]),
    ("remote access logs hotspots", [at(),
        *both("remote-access", "list", "--device", "d-1"), *both("remote-access", "get", "s-1"),
        *both("remote-access", "create", "--device", "d-1", "--protocol", "ssh", "--port", "22"),
        *both("remote-access", "create", "--device", "d-1", "--port", "0"),
        *both("remote-access", "delete", "s-1"),
        *both("logs", "list"), *both("logs", "get", "l-1"), *both("logs", "delete", "l-1"),
        *both("hotspots", "list", "--device", "d-1"), *both("hotspots", "get", "h-1"),
        *both("hotspots", "create", "--device", "d-1", "--name", "Café 🗺"),
        *both("hotspots", "update", "h-1", "--name", "otro"), *both("hotspots", "delete", "h-1"),
    ]),
    ("passwords smtp", [at(), ("stdin", "s3cr3t line\n"),
        *both("passwords", "get", "d-1"), *both("passwords", "update", "d-1", "--password", "hunter2"),
        *both("passwords", "update", "d-1", "--password-stdin"),
        ("stdin", "\n"), *both("passwords", "update", "d-1", "--password-stdin"),
        ("stdin", "con dos espacios \n"), *both("passwords", "update", "d-1", "--password-stdin"),
        ("stdin", None), *both("passwords", "update", "d-1"),
        ("stdin", "smtp pass\r\n"), *both("smtp", "create", "--host", "mail.example", "--port", "587", "--username", "u", "--password-stdin"),
        *both("smtp", "list"), *both("smtp", "get", "s-1"),
        *both("smtp", "create", "--host", "h", "--password", "p"),
        *both("smtp", "update", "s-1", "--host", "h2", "--po", "22"),
        *both("smtp", "update", "s-1", "--host", "h2", "--port", "25", "--username", "u2", "--password", "p2"),
        *both("smtp", "update", "s-1", "--port", "0"),
        *both("smtp", "delete", "s-1"),
        ("stdin", None),
    ]),
    ("files upload", [at(),
        ("write", "nota.txt", "hola ñ 🗺\n"),
        ("write", "bin.dat", b"\x00\x01\xffdata"),
        *both("files", "list"), *both("files", "get", "f-1"),
        *both("files", "upload", "nota.txt"), *both("files", "upload", "bin.dat"),
        *both("files", "delete", "f-1"),
    ]),
    ("auth test and status", [at(), *both("auth", "test"), *both("auth", "status"),
        at(token="short"), *both("auth", "status"), *both("auth", "test"),
        at(token="a-much-longer-token-value"), *both("auth", "status"), *both("auth", "test"),
        at(token=""), *both("auth", "status"), *both("auth", "test"),
        ("env", {"RMS_API_TOKEN": ""}), *both("auth", "status"), *both("auth", "test"),
    ]),
    ("config commands", [at(),
        *both("config", "path"), *both("config", "get"), *both("config", "get", "api_token"),
        *both("config", "set", "api_token", "tok-1234567890-abcdef"),
        *both("config", "get"), *both("config", "get", "api_token"),
        *both("config", "set", "default_limit", "5"), *both("config", "get"),
        *both("config", "set", "api_token", "short"), *both("config", "get", "api_token"),
        *both("config", "delete", "api_token"), *both("config", "delete", "nope"),
        *both("config", "get"), *both("config", "delete", "default_limit"), *both("config", "get"),
        ("sh", "ls -l ../home/.config/cli-anything-rms/config.json | awk '{print $1}' | cut -c1-10 > mode.txt"),
    ]),
    ("config token used for requests", [at(token=""), *both("config", "set", "api_token", "from-config-token"),
        *both("devices", "list"), *both("auth", "status"), *both("config", "get"), *both("config", "delete", "api_token")]),
    ("--token overrides env and config", [at(),
        *both("--token", "cli-token", "devices", "list"), *both("--token", "", "devices", "list"),
        *both("--token", "cli-token", "auth", "status")]),
    ("missing token", [at(token=""), *both("devices", "list"), *both("auth", "test"), *both("auth", "status"),
        ("env", {"RMS_API_TOKEN": ""}), *both("devices", "list"), *both("--token", "", "devices", "list")]),
    ("error statuses", [at(),
        mode("e400"), *both("devices", "list"), *both("--json", "devices", "get", "x"),
        mode("e500"), *both("devices", "list"),
        mode("e422nomsg"), *both("devices", "list"),
        mode("e400strings"), *both("devices", "list"),
        mode("e400badmsg"), *both("devices", "list"),
        mode("e400dictmsg"), *both("devices", "list"),
        mode("e400notiter"), *both("devices", "list"),
        mode("e400empty"), *both("devices", "list"),
        mode("e400nokey"), *both("devices", "list"),
        mode("e400dict"), *both("devices", "list"),
        mode("e400str"), *both("devices", "list"),
        mode("e400none"), *both("devices", "list"),
        mode("e400zero"), *both("devices", "list"),
        mode("e400emptydict"), *both("devices", "list"),
        mode("e400listtop"), *both("devices", "list"),
        mode("e400nulltop"), *both("devices", "list"),
        mode("e400inttop"), *both("devices", "list"),
        mode("e400strtop"), *both("devices", "list"),
        mode("e400badjson"), *both("devices", "list"),
        mode("e400long"), *both("devices", "list"),
        mode("e400emptybody"), *both("devices", "list"),
        mode("e400unicode"), *both("devices", "list"),
        mode("e400itemptr"), *both("devices", "list"),
        mode("r429"), *both("devices", "list"),
        mode("r429ra"), *both("devices", "list"),
        mode("r429empty"), *both("devices", "list"),
        mode("e600"), *both("devices", "list"),
    ]),
    ("success response shapes", [at(),
        mode("s204"), *both("companies", "list"),
        mode("jsonnull"), *both("companies", "get", "x"),
        mode("jsonlist"), *both("companies", "get", "x"),
        mode("jsonstr"), *both("companies", "get", "x"),
        mode("jsonint"), *both("companies", "get", "x"),
        mode("jsonbool"), *both("companies", "get", "x"),
        mode("jsonfloat"), *both("companies", "get", "x"),
        mode("jsonbig"), *both("devices", "get", "x"),
        mode("jsonnan"), *both("devices", "get", "x"),
        mode("text"), *both("companies", "get", "x"),
        mode("textlatin"), *both("companies", "get", "x"),
        mode("empty"), *both("companies", "get", "x"),
        mode("badjson"), *both("companies", "get", "x"),
        mode("unicode"), *both("companies", "get", "x"),
        mode("escaped"), *both("companies", "get", "x"),
        mode("htmlspace"), *both("companies", "get", "x"),
    ]),
    ("connection errors and invalid base", [at(), mode("redir"), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://127.0.0.1:1"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://127.0.0.1:1/api/v2"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://127.0.0.1:1///"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://user:hunter2@127.0.0.1:1"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": ""}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "ftp://127.0.0.1:1"}), *both("devices", "list"),
    ]),
    ("cut and reset responses", [at(), mode("cutclose"), *both("devices", "list"),
        mode("cutgarbage"), *both("devices", "list"), mode("reset"), *both("devices", "list"),
        mode("cuthalf"), *both("devices", "list"),
    ]),
    ("ids in paths", [at(),
        *[step for i in IDS_FOR_PATHS for step in (
            ["--json", "devices", "get", i], ["--json", "devices", "delete", i],
            ["--json", "location", "history", i], ["--json", "files", "get", i],
        )],
    ]),
    ("interactive mode", [at(), [], ["--json"], ["repl"], ["--json", "repl"]]),
    ("--describe", [["--describe"]]),
]

def _file(files, suffix):
    for k, v in files.items():
        if k.endswith(suffix): return v
    return None

def config_not_overwritten(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 6: return False
    sets = 0
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba: return False
        if pa[:2] == ["config", "set"]:
            sets += 1
            if pc != 0 or bc != 1: return False
            if bo != "" or not be.startswith("Error: ") or "refusing to overwrite" not in be: return False
            if pe != "" or not po.startswith("Set api_token = "): return False
        else:
            if pc != bc or po != bo or pe != be: return False
    if sets != 2: return False
    pc = _file(pf, "/home/.config/cli-anything-rms/config.json")
    bc = _file(bf, "/home/.config/cli-anything-rms/config.json")
    if pc is None or bc is None or pc == "{": return False
    if bc != '{"keep": 1}': return False
    return True

def session_not_overwritten(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 4: return False
    for i, jsonmode in enumerate((False, True, False, True)):
        (pa, pc, po, pe), (ba, bc, bo, be) = pl[i], bl[i]
        if pa != ba or pc != 0 or bc != 1: return False
        if jsonmode:
            if be != "": return False
            try: benv = json.loads(bo)
            except Exception: return False
            if benv.get("type") != "RuntimeError" or "refusing to overwrite" not in benv.get("error", ""): return False
            try: json.loads(po)
            except Exception: return False
        else:
            if bo != "" or pe != "" or not be.startswith("Error: ") or "refusing to overwrite" not in be: return False
            if i == 0 and po != "Session cleared\ncleared: True\n": return False
            if i == 2 and not po.startswith("Device dev-1\n"): return False
    ps = _file(pf, "/home/.cli-anything-rms/session.json")
    bs = _file(bf, "/home/.cli-anything-rms/session.json")
    if ps is None or bs != "{": return False
    try: data = json.loads(ps)
    except Exception: return False
    if data.get("last_device_id") != "dev-1": return False
    return True

CASES += [
    ("config file values", [at(),
        ("write", "../home/.config/cli-anything-rms/config.json", '{"api_token": "tok-1234567890-abcdef", "default_limit": "7", "extra": {"a": [1, 2]}, "flag": true, "none": null}'),
        *both("config", "get"), *both("config", "get", "api_token"), *both("config", "get", "default_limit"),
        *both("config", "get", "extra"), *both("config", "get", "missing"), *both("config", "get", "none"),
        *both("config", "set", "default_limit", "9"), *both("config", "get"),
        *both("config", "delete", "extra"), *both("config", "get"), *both("config", "delete", "missing"),
        ("write", "../home/.config/cli-anything-rms/config.json", '[1, 2]'),
        *both("config", "get"), *both("config", "get", "x"), *both("config", "delete", "x"), *both("config", "set", "api_token", "x"),
        ("write", "../home/.config/cli-anything-rms/config.json", '"abc"'),
        *both("config", "get"), *both("config", "get", "x"), *both("config", "delete", "x"), *both("config", "set", "api_token", "x"),
        ("write", "../home/.config/cli-anything-rms/config.json", '5'),
        *both("config", "get"), *both("config", "get", "x"), *both("config", "delete", "x"), *both("config", "set", "api_token", "x"),
        ("write", "../home/.config/cli-anything-rms/config.json", 'null'),
        *both("config", "get"), *both("config", "get", "x"), *both("config", "delete", "x"), *both("config", "set", "api_token", "x"),
        ("write", "../home/.config/cli-anything-rms/config.json", 'true'),
        *both("config", "get"), *both("config", "get", "x"), *both("config", "delete", "x"), *both("config", "set", "api_token", "x"),
        ("write", "../home/.config/cli-anything-rms/config.json", '{"api_token": 123456789012345}'),
        *both("config", "get"), *both("config", "get", "api_token"),
        ("write", "../home/.config/cli-anything-rms/config.json", '{"api_token": ["a","b","c","d","e","f","g","h","i","j","k","l"]}'),
        *both("config", "get"), *both("config", "get", "api_token"),
        ("write", "../home/.config/cli-anything-rms/config.json", '{"api_token": {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5, "f": 6, "g": 7, "h": 8, "i": 9, "j": 10, "k": 11}}'),
        *both("config", "get"), *both("config", "get", "api_token"),
        *both("config", "path"),
    ]),
    ("config broken JSON is not overwritten", [at(),
        ("write", "../home/.config/cli-anything-rms/config.json", "{"),
        *both("config", "get"), *both("config", "delete", "api_token"),
        ("write", "../home/.config/cli-anything-rms/config.json", '{"keep": 1}'),
        ("sh", "chmod 200 ../home/.config/cli-anything-rms/config.json"),
        ("write", "../home/.config/cli-anything-rms/config.json", "{"),
        ["config", "set", "api_token", "tok-1234567890"],
        ("write", "../home/.config/cli-anything-rms/config.json", '{"keep": 1}'),
        ("sh", "chmod 200 ../home/.config/cli-anything-rms/config.json"),
        ["config", "set", "api_token", "tok-1234567890"],
        ("sh", "chmod 644 ../home/.config/cli-anything-rms/config.json"),
    ]),
    ("config links and read-only", [at(),
        ("sh", "mkdir -p ../home/.config/cli-anything-rms ../home/real; printf '%s' '{\"old\": 1}' > ../home/real/cfg.json; ln -s ../../real/cfg.json ../home/.config/cli-anything-rms/config.json"),
        *both("config", "set", "default_limit", "3"), *both("config", "get"),
        ("sh", "rm ../home/.config/cli-anything-rms/config.json; ln -s ../../nuevo.json ../home/.config/cli-anything-rms/config.json"),
        *both("config", "set", "api_token", "tok-1234567890"), *both("config", "get"),
        ("sh", "rm ../home/.config/cli-anything-rms/config.json; printf '%s' '{\"ro\": 1}' > ../home/ro.json; chmod 444 ../home/ro.json; ln -s ../../ro.json ../home/.config/cli-anything-rms/config.json"),
        *both("config", "set", "default_limit", "4"), *both("config", "get"),
        ("sh", "chmod 644 ../home/ro.json"),
    ]),
    ("session files and shapes", [at(),
        ("write", "../home/.cli-anything-rms/session.json", json.dumps({"last_device_id": 5, "history": [{"command": "x", "result": {"a": 1}, "timestamp": "t"}], "preferences": {"theme": "ñ"}, "extra": 1})),
        *both("session", "status"), *both("session", "history"), *both("session", "history", "-n", "0"),
        *both("devices", "get", "dev-2"), *both("session", "status"),
        ("write", "../home/.cli-anything-rms/session.json", json.dumps({"history": 5, "preferences": [1, "a"]})),
        *both("session", "status"), *both("session", "history"), *both("session", "history", "-n", "-2"),
        ("write", "../home/.cli-anything-rms/session.json", json.dumps({"history": "abcdef", "preferences": None, "last_device_id": None})),
        *both("session", "status"), *both("session", "history", "-n", "2"), *both("session", "history", "-n", "0"),
        *both("session", "history", "-n", "999999999999999999999999"),
        ("write", "../home/.cli-anything-rms/session.json", "[]"),
        *both("session", "status"), *both("session", "history"), *both("session", "clear"), *both("devices", "get", "dev-1"),
        ("write", "../home/.cli-anything-rms/session.json", json.dumps({"last_device_id": "old"})),
        ("sh", "ln -sf ../session-real.json ../home/.cli-anything-rms/link.json"),
        ("write", "../home/session-real.json", json.dumps({"history": [], "preferences": {}})),
        *both("session", "status"),
        ("write", "../home/.cli-anything-rms/session.json", "{"),
        *both("session", "status"), *both("session", "history"),
        ("write", "../home/.cli-anything-rms/session.json", b'\xff'),
        *both("session", "status"), *both("session", "history"), *both("session", "clear"),
    ]),
    ("session broken is not overwritten", [at(),
        ("write", "../home/.cli-anything-rms/session.json", "{"),
        ["session", "clear"], ["--json", "session", "clear"],
        ("write", "../home/.cli-anything-rms/session.json", "{"),
        ["devices", "get", "dev-1"], ["--json", "devices", "get", "dev-1"],
    ]),
    ("session read-only file", [at(),
        ("write", "../home/.cli-anything-rms/session.json", json.dumps({"history": [], "preferences": {}})),
        ("sh", "chmod 444 ../home/.cli-anything-rms/session.json"),
        *both("devices", "get", "dev-1"), *both("session", "clear"), *both("session", "status"),
        ("sh", "chmod 644 ../home/.cli-anything-rms/session.json"),
    ]),
]

CASES += [
    ("auth test shapes", [at(),
        mode("auth_ok1"), *both("auth", "test"), mode("auth_okstr"), *both("auth", "test"),
        mode("auth_false"), *both("auth", "test"), mode("auth_missing"), *both("auth", "test"),
        mode("auth_errint"), *both("auth", "test"), mode("auth_errstr"), *both("auth", "test"),
        mode("auth_errnone"), *both("auth", "test"),
        mode("jsonlist"), *both("auth", "test"), mode("jsonnull"), *both("auth", "test"),
        mode("jsonstr"), *both("auth", "test"),
    ]),
    ("files upload more", [at(),
        ("sh", "mkdir -p sub; printf 'hola' > sub/a.txt; ln -s sub/a.txt link.txt; printf 'til' > '~'; printf 'no' > noleer.txt; chmod 000 noleer.txt"),
        *both("files", "upload", "sub/a.txt"), *both("files", "upload", "sub/../sub/a.txt"),
        *both("files", "upload", "./sub/a.txt"), *both("files", "upload", "link.txt"),
        *both("files", "upload", "~"), *both("files", "upload", "/dev/null"),
        *both("files", "upload", "sub"), *both("files", "upload", "noleer.txt"),
        ("sh", "chmod 644 noleer.txt"),
    ]),
    ("numbers plain and json", [at(),
        *both("devices", "list", "--limit", "9223372036854775807", "--offset", "-9223372036854775808"),
        *both("devices", "list", "--limit", "999999999999999999999999999999999999999999999"),
        *both("devices", "list", "--limit", "00012", "--offset", "+5"),
        *both("devices", "list", "--limit", "-5", "--offset", "-1"),
        *both("session", "history", "-n", "999999999999999999999999"),
        *both("session", "history", "-n", "-999999999999999999999999"),
        *both("remote-access", "create", "--device", "d", "--port", "999999999999999999999999"),
        *both("remote-access", "create", "--device", "d", "--port", "-3"),
        *both("devices", "list", "--limit", "9" * 4300 + "0"),
    ]),
    ("json data bodies", [at(),
        *[step for d in ["", " ", "{", "not json", "[1,]", "NaN", "Infinity", "-Infinity", "1e999",
            "null", "true", "false", "0", '"str"', "[]", "{}", '[1, "ñ", null]', '{"a":1,"a":2}',
            '{"n": 123456789012345678901234567890}', '{"f": 1.0}', '{"nested": {"x": [true, false]}}',
            '{"n": ' + "9" * 4301 + "}", "9" * 4301]
            for step in both("alerts", "configs", "create", "--data", d)],
    ]),
    ("non-utf8 environment", [at(),
        ("env", {"RMS_API_TOKEN": "tok\udcff", "RMS_API_BASE": BASE}), *both("devices", "list"),
        ("env", {"RMS_API_TOKEN": "tok€", "RMS_API_BASE": BASE}), *both("devices", "list"),
        ("env", {"RMS_API_TOKEN": "test-token-123", "RMS_API_BASE": BASE + "/\udcff"}), *both("devices", "list"),
        ("env", {"RMS_API_TOKEN": "test-token-123", "RMS_API_BASE": BASE + "/\udcff/"}), *both("devices", "list"),
        ("env", {"RMS_API_TOKEN": "tok\udcff", "RMS_API_BASE": BASE}), *both("auth", "status"),
        ("env", {"RMS_API_TOKEN": "tok€", "RMS_API_BASE": BASE}), *both("auth", "status"),
    ]),
]

D4301 = "9" * 4301

def lone_surrogate_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2 or pf != bf: return False
    (pa0, pc0, po0, pe0), (ba0, bc0, bo0, be0) = pl[0], bl[0]
    if pa0 != ba0 or pc0 != 1 or bc0 != 0 or be0 != "": return False
    if not po0.startswith("Created alert configuration") or "body:" not in po0: return False
    if "      s:" in po0: return False
    if "surrogates not allowed" not in pe0: return False
    if not bo0.startswith("Created alert configuration") or "\ufffd" not in bo0: return False
    (pa1, pc1, po1, pe1), (ba1, bc1, bo1, be1) = pl[1], bl[1]
    if pa1 != ba1 or pc1 != 0 or bc1 != 0 or pe1 != be1: return False
    if '"s": "\\ud800"' not in po1 or '"s": "\\ufffd"' not in bo1: return False
    return True

def token_control_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 6 or pf != bf: return False
    for i, (plog, blog) in enumerate(zip(pl, bl)):
        pa, pc, po, pe = plog
        ba, bc, bo, be = blog
        if pa != ba: return False
        if i in (2, 3):
            if pc != bc or po != bo or pe != be: return False
            continue
        if pc != 1 or bc != 1: return False
        if "Invalid header value" not in (bo + be): return False
        for secret in ("tok\nabc", "tok\rabc", "Bearer "):
            if secret in bo or secret in be: return False
    return True

def latin1_token_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2 or pf != bf: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != 0 or bc != 0 or pe != "" or be != "": return False
        if "Bearer" not in bo: return False
        if "tokñ" in po or "tokñ" in bo: return False
    if bl[0][2] == pl[0][2]: return False
    return True

def home_empty_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 10: return False
    for i in range(6):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or bc != 1: return False
        if i % 2 == 0:
            if bo != "" or be != "Error: HOME is not set and no home directory is available\n": return False
        else:
            try: env = json.loads(bo)
            except Exception: return False
            if be != "" or env != {"error": "HOME is not set and no home directory is available", "type": "RuntimeError"}: return False
        if pc != 0: return False
    for i in range(6, 10):
        if pl[i] != bl[i]: return False
    for k in bf:
        if "/.config/" in k or "/.cli-anything-rms/" in k: return False
    return True

HOME_UNSET_SRC = r'''import json, os, subprocess, sys
from pathlib import Path
work = Path.cwd()
fake = Path(os.environ["TMPDIR"]) / "fake-passwd-home"
fake.mkdir(parents=True, exist_ok=True)
def py_cmd(args):
    code = chr(10).join([
        "import os, pwd, sys",
        "fake = os.environ.pop('FAKE_HOME')",
        "import pwd as _pwd",
        "def getpwuid(uid):",
        "    return _pwd.struct_passwd(('u','x',uid,uid,'',fake,'/bin/sh'))",
        "pwd.getpwuid = getpwuid",
        "sys.argv = ['cli-anything-rms'] + sys.argv[1:]",
        "from cli_anything.rms.rms_cli import main",
        "main()",
    ])
    return [sys.executable, "-c", code, *args]
res = {}
def run(label, args):
    e = dict(os.environ)
    e.pop("HOME", None)
    if os.environ.get("PYTHONPATH"):
        e["FAKE_HOME"] = str(fake)
        cmd = py_cmd(args)
    else:
        cmd = [__RUN__, *args]
    p = subprocess.run(cmd, cwd=work, env=e, capture_output=True)
    res[label] = {"rc": p.returncode,
                  "out": p.stdout.decode("utf8", "replace").replace(str(fake), "<FAKE>"),
                  "err": p.stderr.decode("utf8", "replace").replace(str(fake), "<FAKE>")}
for label, args in [("path", ["config", "path"]), ("pathjson", ["--json", "config", "path"]),
                    ("get", ["config", "get"]), ("set", ["config", "set", "default_limit", "5"]),
                    ("device", ["devices", "get", "dev-1"]), ("status", ["session", "status"]),
                    ("list", ["devices", "list"])]:
    run(label, args)
res["fake_files"] = sorted(str(x.relative_to(fake)) for x in fake.rglob("*") if x.is_file())
res["work_files"] = sorted(str(x.relative_to(work)) for x in work.rglob("*") if x.is_file())
Path("home-unset.json").write_text(json.dumps(res, indent=2, sort_keys=True))
'''.replace("__RUN__", repr(str(RUN)))

def home_unset_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    def load(files):
        for k, v in files.items():
            if k.endswith("/home-unset.json"):
                return json.loads(v)
        return None
    pr, br = load(pf), load(bf)
    if pr is None or br is None: return False
    nl = chr(10)
    message = "HOME is not set and no home directory is available"
    if br["fake_files"] != []: return False
    if sorted(br["work_files"]) != ["unset_home.py"]: return False
    if not pr["fake_files"]: return False
    for key in ("path", "get", "set", "device", "status"):
        if br[key] != {"rc": 1, "out": "", "err": "Error: " + message + nl}: return False
        if pr[key]["rc"] != 0: return False
    if br["pathjson"]["rc"] != 1 or br["pathjson"]["err"] != "": return False
    if json.loads(br["pathjson"]["out"]) != {"error": message, "type": "RuntimeError"}: return False
    if pr["pathjson"]["rc"] != 0: return False
    if br["list"]["rc"] != 0 or pr["list"]["rc"] != 0: return False
    if br["list"]["out"] != pr["list"]["out"]: return False
    return True

CASES += [
    ("json data with lone surrogate", [at(), *both("alerts", "configs", "create", "--data", r'{"s": "\ud800"}')]),
    ("int option digit limits", [at(), at(token=""),
        *both("devices", "list", "--limit", D4301),
        *both("location", "history", "d", "--offset", D4301),
        *both("session", "history", "-n", D4301),
        *both("remote-access", "create", "--device", "d", "--port", D4301),
        *both("smtp", "create", "--host", "h", "--port", D4301),
        *both("smtp", "update", "1", "--port", D4301),
        *both("devices", "list", "--limit", "x"),
    ]),
    ("error order", [at(token=""),
        *both("alerts", "configs", "create", "--data", "{"),
        *both("alerts", "configs", "update", "1", "--data", "{"),
        *both("configs", "update", "1", "--data", "{"),
        *both("reports", "templates", "create", "--data", "{"),
        *both("reports", "templates", "update", "1", "--data", "{"),
        *both("companies", "update", "1"), *both("companies", "update", "1", "--name", "x"),
        *both("users", "update", "1"), *both("users", "update", "1", "--role", "viewer"),
        *both("tags", "update", "1"), *both("tags", "update", "1", "--name", "x"),
        *both("hotspots", "update", "1"), *both("hotspots", "update", "1", "--name", "x"),
        *both("smtp", "update", "1"), *both("smtp", "update", "1", "--host", "h"),
        *both("smtp", "create", "--host", "h"),
        *both("smtp", "create", "--host", "h", "--password-stdin"),
        *both("smtp", "update", "1", "--password-stdin"),
        *both("passwords", "update", "d1"),
        *both("passwords", "update", "d1", "--password-stdin"),
        *both("passwords", "update", "d1", "--password", "x"),
        ("stdin", "pw\n"),
        *both("smtp", "create", "--host", "h", "--password-stdin"),
        *both("smtp", "update", "1", "--password-stdin"),
        *both("passwords", "update", "d1", "--password-stdin"),
        ("stdin", None),
        *both("devices", "list", "--limit", "x"), *both("nope"),
        ("write", "../home/.cli-anything-rms/session.json", "{"),
        *both("devices", "get", "dev-1"),
    ]),
    ("response edges", [at(),
        mode("hugeint"), *both("companies", "get", "x"),
        mode("hugeint_error"), *both("companies", "get", "x"),
        mode("bomjson"), *both("companies", "get", "x"),
        mode("latinjson"), *both("companies", "get", "x"),
        mode("utf8json"), *both("companies", "get", "x"),
    ]),
    ("cross-server redirect", [at(),
        mode("redir"), *both("devices", "list"),
        mode(f"redirto-{OTHER_PORT}"), *both("devices", "list"),
        *both("--token", "test-token-123", "devices", "get", "d-1"),
    ]),
    ("redirect loop", [at(), mode("redirloop"), *both("devices", "list")]),
    ("token control characters", [at(),
        ("env", {"RMS_API_TOKEN": "tok\nabc", "RMS_API_BASE": BASE}), *both("devices", "list"), *both("auth", "status"),
        ("env", {"RMS_API_TOKEN": "tok\rabc", "RMS_API_BASE": BASE}), *both("devices", "list"),
    ]),
    ("latin-1 token header bytes", [at(token="tokñ"),
        ("env", {"RMS_API_TOKEN": "tokñ", "RMS_API_BASE": BASE}), *both("devices", "list"),
    ]),
    ("HOME empty is refused for home files", [at(),
        ("env", {"HOME": ""}),
        *both("config", "path"), *both("config", "get"), *both("session", "status"),
        *both("auth", "status"), *both("devices", "list"),
    ]),
    ("HOME unset never uses the account or current folder", [
        ("write", "unset_home.py", HOME_UNSET_SRC),
        ("sh", shlex.quote(sys.executable) + " unset_home.py"),
    ]),
    ("config directory and invalid utf8", [at(),
        ("sh", "mkdir -p ../home/.config/cli-anything-rms/config.json"),
        *both("config", "get"), *both("config", "get", "x"), *both("config", "delete", "x"), *both("config", "path"),
        *both("config", "set", "default_limit", "5"),
        ("sh", "rmdir ../home/.config/cli-anything-rms/config.json"),
        ("write", "../home/.config/cli-anything-rms/config.json", b'{"x": "\xff"}'),
        *both("config", "get"), *both("config", "get", "x"), *both("config", "delete", "x"), *both("config", "set", "x", "y"),
        ("env", {"RMS_API_TOKEN": ""}), *both("devices", "list"),
    ]),
]

def home_bytes_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 6 or len(bl) != 6 or pf != bf: return False
    for i in range(6):
        pa, pc, po, pe = pl[i]; ba, bc, bo, be = bl[i]
        if pa != ba or bc != 1: return False
        if i % 2 == 0:
            if bo != "" or be != "Error: HOME is not valid UTF-8\n": return False
        else:
            if be != "": return False
            try: env = json.loads(bo)
            except Exception: return False
            if env != {"error": "HOME is not valid UTF-8", "type": "RuntimeError"}: return False
    if pl == bl: return False
    return True

CASES += [
    ("HOME with invalid UTF-8", [at(),
        ("env", {"HOME": "h\udcff", "RMS_API_BASE": BASE}),
        *both("config", "path"), *both("config", "get"), *both("session", "status"),
    ]),
]

def base_credentials_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(pl) != 10 or pf != bf: return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or pc != 1 or bc != 1: return False
        if "hunter2" in bo + be: return False
        if i % 2 == 0:
            if bo != "" or not (be.startswith("Error: ") or be.startswith("CRASH ")): return False
        else:
            if bo == "" and be.startswith("CRASH "): continue
            if be != "": return False
            try: env = json.loads(bo)
            except Exception: return False
            if "error" not in env or "hunter2" in env["error"]: return False
    if pl == bl: return False
    return True

CASES += [
    ("help everywhere all commands", ALL_HELP),
    ("all list options", [at()] + [step for c in LIST_COMMANDS for step in both(*(c + ["--limit", "5", "--offset", "2"]))]),
    ("session symlink writes through", [at(),
        ("sh", "mkdir -p ../home/.cli-anything-rms; printf '%s' '{\"history\": [], \"preferences\": {\"a\": 1}}' > ../home/session-target.json; ln -s ../session-target.json ../home/.cli-anything-rms/session.json"),
        *both("devices", "get", "dev-1"), *both("session", "status"),
    ]),
    ("base URL credentials in errors", [at(),
        ("env", {"RMS_API_BASE": "user:hunter2@127.0.0.1:1"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://user:hunter2@:1"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://user:hunter2@127.0.0.1:99999"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://user:hunter2@127.0.0.1:1"}), *both("devices", "list"),
        ("env", {"RMS_API_BASE": "http://user:hunter2@bad host/"}), *both("devices", "list"),
    ]),
]

def config_hardlink_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2: return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or pc != 0 or bc != 0 or po != bo or pe != be: return False
        if i == 0 and not po.startswith("Set default_limit = 5"): return False
        if i == 1 and json.loads(po).get("value") != "5": return False
    pt = _file(pf, "/home/target.json"); bt = _file(bf, "/home/target.json")
    pc = _file(pf, "/home/.config/cli-anything-rms/config.json"); bc = _file(bf, "/home/.config/cli-anything-rms/config.json")
    if None in (pt, bt, pc, bc): return False
    if json.loads(pt).get("default_limit") != "5": return False
    if json.loads(bt).get("default_limit") is not None: return False
    if json.loads(pc).get("default_limit") != "5" or json.loads(bc).get("default_limit") != "5": return False
    return pt != bt

CASES += [
    ("password stdin edge", [at(),
        ("stdin", b"\xff\n"), *both("passwords", "update", "d", "--password-stdin"),
        ("stdin", None), *both("passwords", "update", "d", "--password-stdin"),
        ("stdin", "sin salto"), *both("passwords", "update", "d", "--password-stdin"),
        ("stdin", "\r\n"), *both("passwords", "update", "d", "--password-stdin"),
        ("stdin", "a\rb\n"), *both("passwords", "update", "d", "--password-stdin"),
        ("stdin", None),
    ]),
    ("config hard link is replaced whole", [at(),
        ("sh", "mkdir -p ../home/.config/cli-anything-rms; printf '%s' '{\"a\": 1}' > ../home/target.json; ln ../home/target.json ../home/.config/cli-anything-rms/config.json"),
        *both("config", "set", "default_limit", "5"),
    ]),
]

def non_utf8_arg_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf: return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or be != "": return False
    if json.loads(po)["meta"]["request"]["path"] != "/companies/id%ED%B3%BF": return False
    if json.loads(bo)["meta"]["request"]["path"] != "/companies/id%EF%BF%BD": return False
    return True

CASES += [
    ("non-UTF-8 argument bytes", [at(), ["--json", "companies", "get", "id\udcff"]]),
]


EMPTY_ID_COMMANDS = [
    ["devices", "delete", ""], ["companies", "delete", ""], ["users", "delete", ""],
    ["tags", "delete", ""], ["alerts", "delete", ""], ["alerts", "configs", "delete", ""],
    ["remote-access", "delete", ""], ["logs", "delete", ""], ["files", "delete", ""],
    ["reports", "delete", ""], ["reports", "templates", "delete", ""], ["hotspots", "delete", ""],
    ["smtp", "delete", ""],
    ["devices", "get", ""], ["companies", "get", ""], ["users", "get", ""], ["tags", "get", ""],
    ["alerts", "get", ""], ["alerts", "configs", "get", ""], ["configs", "get", ""],
    ["remote-access", "get", ""], ["logs", "get", ""], ["location", "get", ""],
    ["location", "history", ""], ["files", "get", ""], ["reports", "get", ""],
    ["reports", "templates", "get", ""], ["hotspots", "get", ""], ["passwords", "get", ""],
    ["smtp", "get", ""],
    ["devices", "update", ""], ["companies", "update", "", "--name", "x"],
    ["users", "update", "", "--role", "viewer"], ["tags", "update", "", "--name", "x"],
    ["alerts", "configs", "update", "", "--data", '{"x": 1}'],
    ["configs", "update", "", "--data", '{"x": 1}'],
    ["reports", "templates", "update", "", "--data", '{"x": 1}'],
    ["hotspots", "update", "", "--name", "x"], ["passwords", "update", "", "--password", "x"],
    ["smtp", "update", "", "--host", "h"],
]

def empty_id_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(bl) != len(EMPTY_ID_COMMANDS) + 1: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba: return False
        if "--json" in ba:
            if bc != 1 or be != "": return False
            try: env = json.loads(bo)
            except Exception: return False
            if env != {"error": "Resource id must not be empty", "type": "ValueError"}: return False
            if "meta" in bo: return False
        else:
            if bc != 1 or bo != "" or be != "Error: Resource id must not be empty\n": return False
    for k in bf:
        if ".cli-anything-rms/" in k or ".config/cli-anything-rms" in k: return False
    return True

CASES += [
    ("empty resource ids", [at(), *[["--json", *c] for c in EMPTY_ID_COMMANDS], ["devices", "delete", ""]]),
]

PRIVATE_SAVE_SRC = r"""import json, os, re, shutil, stat, subprocess, sys
from pathlib import Path
RUN = __RUN__
WORK = Path.cwd()
if not sys.platform.startswith("linux") or not shutil.which("strace"):
    Path("private-save.json").write_text(json.dumps({"skipped": "no strace on Linux"}))
    raise SystemExit(0)
HOME = Path(os.environ["HOME"])
SYSCALLS = "open,openat,creat,chmod,fchmod,rename,renameat,renameat2"
def trace(args, marker, target):
    p = subprocess.run(["strace", "-f", "-e", "trace=" + SYSCALLS, "-s", "400", RUN, *args],
                       cwd=WORK, env=dict(os.environ), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       preexec_fn=lambda: os.umask(0o002), timeout=40)
    modes = []
    for line in p.stderr.decode("utf8", "replace").splitlines():
        m = re.search(r"\b(openat|open|creat)\((.*)\)\s+= ", line)
        if not m: continue
        call = m.group(2)
        pm = re.search(r'"([^"]*)"', call)
        if not pm or marker not in pm.group(1): continue
        if m.group(1) == "creat":
            mm = re.search(r",\s*([0-7]{3,5})\s*$", call)
            if mm: modes.append(int(mm.group(1), 8))
        elif "O_CREAT" in call:
            mm = re.findall(r"\b([0-7]{3,5})\b", call.split(",")[-1])
            if mm: modes.append(int(mm[-1], 8))
    final = None
    try: final = format(stat.S_IMODE(os.stat(HOME / target).st_mode), "o")
    except OSError: pass
    return {"rc": p.returncode, "creates": sorted(set(format(x, "o") for x in modes)),
            "private": bool(modes) and all(x & 0o077 == 0 for x in modes), "final": final}
res = {
    "config": trace(["config", "set", "api_token", "tok-private-123456"], "/.config/cli-anything-rms/", ".config/cli-anything-rms/config.json"),
    "session": trace(["session", "clear"], "/.cli-anything-rms/", ".cli-anything-rms/session.json"),
}
Path("private-save.json").write_text(json.dumps(res, indent=2, sort_keys=True))
""".replace("__RUN__", repr(str(RUN)))

def private_save_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pl != bl: return False
    pk, bk = "<WORK>/private-save.json", "<WORK>/private-save.json"
    if pk not in pf or bk not in bf: return False
    pr, br = json.loads(pf[pk]), json.loads(bf[bk])
    if br.get("skipped") or pr.get("skipped"): return br.get("skipped") == pr.get("skipped")
    for side in ("config", "session"):
        b = br.get(side, {})
        if b.get("rc") != 0 or not b.get("private") or b.get("final") != "600": return False
        if not b.get("creates") or any(m != "600" for m in b["creates"]): return False
    if pr == br: return False
    op = {k: v for k, v in pf.items() if k != pk}
    ob = {k: v for k, v in bf.items() if k != bk}
    return op == ob

CASES += [
    ("private state files are created 0600", [
        ("write", "private-save.py", PRIVATE_SAVE_SRC),
        ("sh", shlex.quote(sys.executable) + " private-save.py"),
    ]),
]

def base_auth_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or len(bl) != 2 or pf != bf: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or bc != 0 or be != "": return False
        if "Bearer" not in bo or "Basic" in bo or "hunter2" in bo + be: return False
    return pl != bl

CASES += [
    ("base URL credentials auth", [at(base=f"http://user:hunter2@127.0.0.1:{PORT}"), *both("devices", "list")]),
]

ACCEPTED = {
    "interactive mode": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-rms")),
    "--describe": ("Blood answers its own description; Python has no such option", answers_describe("cli-anything-rms")),
    "ids in paths": ("ids are escaped as one path segment", ids_in_paths),
    "cut and reset responses": ("Blood reports net's detail for a reply cut after sending; it never says it could not connect", cut_wording),
    "config broken JSON is not overwritten": ("Blood refuses to save over a config file it cannot read or parse; Python overwrites it", config_not_overwritten),
    "session broken is not overwritten": ("Blood refuses to save over a damaged session file before the request; Python overwrites it", session_not_overwritten),
    "json data with lone surrogate": ("kit.loads turns a lone surrogate escape into U+FFFD", lone_surrogate_check),
    "token control characters": ("Blood refuses control characters in the Authorization header without repeating the token", token_control_check),
    "latin-1 token header bytes": ("net sends headers as UTF-8; a token with non-ASCII Latin-1 bytes reaches the server as other bytes, never in output", latin1_token_check),
    "HOME empty is refused for home files": ("Blood refuses HOME empty instead of using / or the current folder", home_empty_check),
    "HOME unset never uses the account or current folder": ("Blood refuses HOME unset; Python uses the account home (faked in the case)", home_unset_check),
    "HOME with invalid UTF-8": ("Blood refuses HOME with invalid UTF-8 bytes instead of using them", home_bytes_check),
    "base URL credentials in errors": ("Blood reports a URL without its userinfo in parse errors", base_credentials_check),
    "config hard link is replaced whole": ("kit.save_project replaces the file whole, breaking a hard link; Python writes through the shared inode", config_hardlink_check),
    "non-UTF-8 argument bytes": ("kit decodes arguments lossily, so a non-UTF-8 byte in an id is sent as U+FFFD percent-encoded", non_utf8_arg_check),
    "empty resource ids": ("Blood refuses an empty resource id before any request", empty_id_check),
    "base URL credentials auth": ("Blood sends the API token as Bearer and never the URL credentials", base_auth_check),
    "private state files are created 0600": ("Blood creates new config and session files 0600 from creation", private_save_check),
}

IO = {
    "plain": ["devices", "list"],
    "json": ["--json", "devices", "list"],
    "bad": ["nope"],
    "env": ENV,
    "own": [
        {"name": "missing token stderr /dev/full", "args": ["devices", "list"], "env": {"RMS_API_TOKEN": "", "RMS_API_BASE": BASE}, "err": "full", "exit": 120},
        {"name": "missing token stderr closed pipe", "args": ["devices", "list"], "env": {"RMS_API_TOKEN": "", "RMS_API_BASE": BASE}, "err": "closed", "exit": 120},
        {"name": "missing token json stdout /dev/full", "args": ["--json", "devices", "list"], "env": {"RMS_API_TOKEN": "", "RMS_API_BASE": BASE}, "out": "full", "exit": 120},
        {"name": "missing token json stdout closed pipe", "args": ["--json", "devices", "list"], "env": {"RMS_API_TOKEN": "", "RMS_API_BASE": BASE}, "out": "closed", "exit": 1},
        {"name": "connection error stderr /dev/full", "args": ["devices", "list"], "env": {"RMS_API_TOKEN": "t", "RMS_API_BASE": "http://127.0.0.1:1"}, "err": "full", "exit": 120},
        {"name": "connection error stderr closed pipe", "args": ["devices", "list"], "env": {"RMS_API_TOKEN": "t", "RMS_API_BASE": "http://127.0.0.1:1"}, "err": "closed", "exit": 120},
    ],
}
