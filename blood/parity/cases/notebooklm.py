"""Every command against parity/fake_notebooklm.py, found as notebooklm on PATH.
$HOME/wire.log holds the arguments each version sent to it, and $HOME/.cli-anything-notebooklm/session.json is
compared as a file, so parity.py checks both the output and what was forwarded and saved."""
import atexit, json, pathlib, shutil, sys
from tmpdir import mkdtemp
from _checks import answers_describe

ENV = {"PYTHONSAFEPATH": "1"}
BIN = pathlib.Path(mkdtemp("fake-notebooklm-"))
atexit.register(shutil.rmtree, BIN)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_notebooklm.py"
(BIN / "notebooklm").write_text(f'#!{sys.executable} -I\nimport runpy\nrunpy.run_path({str(FAKE)!r}, run_name="__main__")\n')
(BIN / "notebooklm").chmod(0o755)
EMPTY = BIN / "empty"
EMPTY.mkdir()
PATH = f"{BIN}:{EMPTY}"
ENV["PATH"] = PATH
# Folders with something called notebooklm that can't be run or isn't executable.
for name, make in (("denied", lambda p: p.write_text("#!/bin/sh\nexit 0\n")),
                   ("folder", lambda p: p.mkdir()),
                   ("emptyfile", lambda p: p.write_text(""))):
    (BIN / name).mkdir()
    make(BIN / name / "notebooklm")
    if name != "denied":
        (BIN / name / "notebooklm").chmod(0o755)
NOEXEC = BIN / "noexec"
NOEXEC.mkdir()
(NOEXEC / "notebooklm").write_text("#!/nonexistent/interpreter\n")
(NOEXEC / "notebooklm").chmod(0o644)

def fake(**kwargs):
    return ("write", "fake.json", json.dumps(kwargs))

def jfake(**kwargs):
    payload = {"title": "Cuaderno ñ 🗺️", "count": 2, "items": ["a", "b"], "ok": True}
    return fake(stdout="  resultado ñ 🗺️  \n", stdout_json=json.dumps(payload), **kwargs)

CMD_STEPS = [fake(**c) if isinstance(c, dict) else c for c in []]

COMMANDS = [
    ("auth status", ["auth", "status"], True, False),
    ("auth login", ["auth", "login"], False, False),
    ("auth check", ["auth", "check"], True, False),
    ("notebook list", ["notebook", "list"], True, False),
    ("notebook create", ["notebook", "create", "Mi cuaderno ñ 🗺️"], True, False),
    ("notebook summary", ["notebook", "summary"], False, True),
    ("source list", ["source", "list"], True, True),
    ("source add-url", ["source", "add-url", "https://example.com/a?b=1&c=ñ"], True, True),
    ("chat ask", ["chat", "ask", "¿Qué dice? ñ 🗺️"], True, True),
    ("chat history", ["chat", "history"], True, True),
    ("artifact list", ["artifact", "list"], True, True),
    ("artifact generate-report", ["artifact", "generate-report"], True, True),
    ("download report", ["download", "report", "out/report.md"], True, True),
    ("share status", ["share", "status"], True, True),
]

CASES = []
CASES.append(("help and usage", [
    ["--help"], ["auth", "--help"], ["source", "add-url", "--help"], ["download", "report", "--help"],
    ["--json", "--help"], ["--help", "--json"], ["--HELP"], ["-h"], ["nope"], ["--json", "nope"],
    ["--json", "auth"], ["auth", "nope"], ["source"], ["artifact"], ["download"], ["notebook", "create"],
    ["chat", "ask"], ["source", "add-url"], ["download", "report"], ["auth", "status", "--json"],
    ["auth", "status", "extra"], ["--notebook"], ["--json=x"], ["--notebook=x", "auth", "status"],
]))

for title, argv, json_ok, has_nb in COMMANDS:
    steps = [jfake()]
    if has_nb:
        steps += [("write", ".cli-anything-notebooklm/session.json", json.dumps({"active_notebook": "nb-active"}))]
    steps.append(argv)
    steps.append(["--json", *argv])
    if not json_ok:
        steps.append(["--json", *argv])
    CASES.append((f"{title} plain and json", steps))

CASES.append(("options and notebook ids", [
    jfake(),
    ["--notebook", "root-a", "source", "list"],
    ["source", "list", "--notebook", "sub-b"],
    ["--notebook", "root-a", "source", "list", "--notebook", "sub-b"],
    ["--notebook", "", "source", "list"],
    ["source", "list", "--notebook", ""],
    ["--notebook", "x", "auth", "status"],
    ["--notebook", "y", "notebook", "create", "n"],
    ["chat", "ask", "--notebook", "z", "pregunta"],
    ["chat", "ask", "pregunta", "--notebook", "z"],
    ["source", "add-url", "--notebook", "z", "https://x"],
    ["download", "report", "--notebook", "z", "f.md"],
    ["--notebook", "último", "artifact", "list"],
    ["share", "status", "--notebook=igual"],
]))
CASES.append(("session file states", [
    jfake(),
    ("write", ".cli-anything-notebooklm/session.json", "{"), ["source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", ""), ["source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", '{"active_notebook": null, "otro": 1}'), ["source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", '{"active_notebook": ""}'), ["source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", '{"active_notebook": 5}'), ["source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", '{"active_notebook": 5}'), ["--json", "source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", '[]'), ["source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", '[]'), ["--json", "source", "list"],
    ("write", ".cli-anything-notebooklm/session.json", '[]'), ["--notebook", "x", "auth", "status"],
    ("write", ".cli-anything-notebooklm/session.json", '{"active_notebook": "a"}'), ["--notebook", "b", "share", "status"],
]))
CASES.append(("errors from the program", [
    fake(stderr="aviso: algo ñ 🗺️\n", code=5), ["auth", "status"],
    fake(stderr="aviso: algo ñ 🗺️\n", code=5), ["--json", "auth", "status"],
    fake(stdout="salió por stdout\n", code=2), ["source", "list"],
    fake(stdout="", stderr="", code=1), ["--json", "share", "status"],
    fake(stderr="   ", code=3), ["chat", "history"],
    fake(stdout="ok\n", stderr="warning\n", code=0), ["auth", "check"],
    fake(stdout="  \n"), ["auth", "check"],
    fake(stdout=""), ["auth", "check"],
    fake(stdout="{\"a\": 1}"), ["auth", "check"],
    fake(stdout_json="[1, 2, {\"ñ\": true}, null, 1.5]"), ["--json", "auth", "check"],
    fake(stdout_json="\"texto\""), ["--json", "auth", "check"],
    fake(stdout_json="5"), ["--json", "auth", "check"],
    fake(stdout_json="true"), ["--json", "auth", "check"],
    fake(stdout_json="null"), ["--json", "auth", "check"],
    fake(stdout=""), ["--json", "auth", "check"],
    fake(stdout="   "), ["--json", "auth", "check"],
    fake(stdout="{"), ["--json", "auth", "check"],
    fake(stdout="{\"a\": }"), ["--json", "auth", "check"],
    fake(stdout="NaN"), ["--json", "auth", "check"],
    fake(stdout="{\"x\": 1} extra"), ["--json", "auth", "check"],
    fake(stdout="\x1b[32mverde ñ\x1b[0m\n"), ["auth", "check"],
    fake(stderr="\x1b[31mrojo\x1b[0m\n", code=1), ["auth", "check"],
]))
CASES.append(("error redaction", [
    fake(stderr="Error en /Users/ana/.notebooklm/storage_state.json y /home/bob/.notebooklm/storage_state.json\n", code=1), ["auth", "check"],
    fake(stderr="C:\\\\Users\\\\ana\\\\.notebooklm\\\\storage_state.json\n", code=1), ["auth", "check"],
    fake(stderr="/tmp/storage_state.json y storage_state.json\n", code=1), ["auth", "check"],
    fake(stdout="copia /Users/ana/.notebooklm/storage_state.json\n", code=2), ["auth", "check"],
    fake(stderr="storage_state.json /Users/ana/.notebooklm/storage_state.json /home/x y/.notebooklm/storage_state.json\n", code=1), ["--json", "auth", "check"],
]))
CASES.append(("program missing or not runnable", [
    ("env", {"PATH": str(EMPTY)}), ["auth", "status"], ["--json", "auth", "status"],
    ["--json", "auth", "login"], ["--json", "notebook", "summary"],
    ("env", {"PATH": ""}), ["auth", "status"],
    ("env", {"PATH": f"{BIN}/denied"}), ["auth", "status"],
    ("env", {"PATH": f"{BIN}/folder"}), ["auth", "status"],
    ("env", {"PATH": str(NOEXEC)}), ["auth", "status"],
    ("env", {"PATH": f"{BIN}/emptyfile"}), ["auth", "status"],
    ("env", {"PATH": f"{BIN}/denied:{BIN}/folder:{BIN}"}), ["auth", "status"],
    ("env", {"PATH": f"{BIN}/folder:{BIN}"}), ["auth", "status"],
    ("env", {"PATH": f"{BIN}/denied:{BIN}"}), ["auth", "status"],
    ("env", {"PATH": f"{BIN}/emptyfile:{BIN}"}), ["auth", "status"],
]))
CASES.append(("broken output encoding", [
    fake(stdout_hex="61ff"), ["auth", "check"],
    fake(stdout_hex="61ff"), ["--json", "auth", "check"],
    fake(stderr_hex="62fe", code=2), ["auth", "check"],
    fake(stderr_hex="62fe", code=2), ["--json", "auth", "check"],
    fake(stdout_hex="61c3"), ["auth", "check"],
    fake(stdout_hex="c328"), ["auth", "check"],
    fake(stdout_hex="6f75740a", stderr_hex="ff", code=0), ["--json", "auth", "check"],
    fake(stdout_hex="61ff", stderr_hex="62fe", code=2), ["auth", "check"],
]))
CASES.append(("stdin and environment", [
    ("stdin", "hola ñ\nsegunda línea 🗺️\n"), fake(stdin=True), ["chat", "ask", "pregunta"],
    ("stdin", ""), fake(stdin=True), ["auth", "status"],
    ("stdin", None), fake(), ["auth", "status"],
    ("env", {"NOTEBOOKLM_ENV_WEIRD": "caf\udce9", "NOTEBOOKLM_ENV_\udcffNAME": "valor"}),
    fake(env_dump="env-hex.txt"), ["source", "list"],
    ("sh", f'"{sys.executable}" -c "from pathlib import Path; t=Path(\'env-hex.txt\').read_text(); assert \'4e4f5445424f4f4b4c4d5f454e565f57454952443d636166e9\' in t and \'4e4f5445424f4f4b4c4d5f454e565fff4e414d453d76616c6f72\' in t, t"'),
]))
CASES.append(("raw arguments reach the program", [
    fake(),
    ["download", "report", "caf\udce9.md"],
    ["source", "add-url", "https://x/\udcff"],
    ["chat", "ask", "caf\udce9"],
    ["source", "list", "--notebook", "nb-\udce9"],
    ["download", "report", "out-\udce9.md", "--notebook", "nb-\udce9"],
    ["--notebook", "root-ok", "source", "list", "--notebook", "sub-\udce9"],
]))
CASES.append(("interactive placeholder", [[], ["--json"], ["repl"], ["--notebook", "x"]]))
CASES.append(("--describe", [["--describe"]]))

def placeholder_not_ported(prog):
    banner = f"{prog} v0.1.0\nExperimental harness scaffold. Use --help to inspect command groups.\n"
    refusal = f"Error: interactive mode is not available in this build. Run '{prog} --help' for the commands.\n"
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        if pf != bf or len(pl) != len(bl): return False
        for (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) in zip(pl, bl):
            if pargs != bargs or pcode != 0 or pout != banner or perr != "": return False
            if bcode != 2 or bout != "": return False
            if pargs == ["repl"]:
                if "No such command 'repl'" not in berr: return False
            elif berr != refusal: return False
        return True
    return check

DESCRIBE_COMMANDS = [
    "artifact generate-report", "artifact list", "auth check", "auth login", "auth status",
    "chat ask", "chat history", "download report", "notebook create", "notebook list",
    "notebook summary", "share status", "source add-url", "source list",
]

ACCEPTED = {
    "interactive placeholder": ("Blood refuses the placeholder REPL and has no repl command", placeholder_not_ported("cli-anything-notebooklm")),
    "--describe": ("Blood answers its own description; Python has no such option", answers_describe("cli-anything-notebooklm", DESCRIBE_COMMANDS)),
}

OK = pathlib.Path(mkdtemp("fake-notebooklm-ok-"))
atexit.register(shutil.rmtree, OK)
(OK / "notebooklm").write_text(f'#!{sys.executable} -I\nimport json, sys\nif "--json" in sys.argv[1:]: print(json.dumps({{"ok": True}}))\nelse: print("hola")\n')
(OK / "notebooklm").chmod(0o755)
IO = {
    "own": [
        {"name": "plain normal", "args": ["auth", "status"], "env": {"PATH": str(OK)}, "exit": 0, "output": "hola\n"},
        {"name": "json normal", "args": ["--json", "auth", "status"], "env": {"PATH": str(OK)}, "exit": 0, "output": "{\n  \"ok\": true\n}\n"},
        {"name": "plain stdout /dev/full", "args": ["auth", "status"], "env": {"PATH": str(OK)}, "out": "full", "exit": 120},
        {"name": "plain stdout closed pipe", "args": ["auth", "status"], "env": {"PATH": str(OK)}, "out": "closed", "exit": 1},
        {"name": "json stdout /dev/full", "args": ["--json", "auth", "status"], "env": {"PATH": str(OK)}, "out": "full", "exit": 120},
        {"name": "json stdout closed pipe", "args": ["--json", "auth", "status"], "env": {"PATH": str(OK)}, "out": "closed", "exit": 1},
        {"name": "error stderr normal", "args": ["auth", "status"], "env": {"PATH": str(EMPTY)}, "exit": 1, "contains": "Error: notebooklm command not found"},
        {"name": "error stderr /dev/full", "args": ["auth", "status"], "env": {"PATH": str(EMPTY)}, "err": "full", "exit": 120},
        {"name": "error stderr closed pipe", "args": ["auth", "status"], "env": {"PATH": str(EMPTY)}, "err": "closed", "exit": 120},
        {"name": "error json stdout /dev/full", "args": ["--json", "auth", "status"], "env": {"PATH": str(EMPTY)}, "out": "full", "exit": 120},
        {"name": "error json stdout closed pipe", "args": ["--json", "auth", "status"], "env": {"PATH": str(EMPTY)}, "out": "closed", "exit": 1},
    ],
}
