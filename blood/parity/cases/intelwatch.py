"""Every argument goes to `npx intelwatch`, which here is parity/fake_intelwatch.py, found as `npx` in PATH."""
import atexit, json, pathlib, shutil, sys, tempfile
from tmpdir import mkdtemp

BIN = pathlib.Path(mkdtemp("fake-intelwatch-"))
atexit.register(shutil.rmtree, BIN)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_intelwatch.py"
(BIN / "npx").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{FAKE}" "$@"\n')
(BIN / "npx").chmod(0o755)
# Two folders with something called npx that can't be run.
for name, make in (("denied", lambda p: p.write_text("#!/bin/sh\nexit 0\n")), ("folder", lambda p: p.mkdir())):
    (BIN / name).mkdir()
    make(BIN / name / "npx")
# An empty folder for PATHs where npx must not be found: /usr/bin and /bin can have the machine's own.
EMPTY = BIN / "empty"
EMPTY.mkdir()
OK = BIN / "ok"; OK.mkdir()
(OK / "npx").write_text('#!/bin/sh\necho ok\n')
(OK / "npx").chmod(0o755)
OK_PATH = f"{OK}:/usr/bin:/bin"
PATH = f"{BIN}:/usr/bin:/bin"
ENV = {"IW_CASE": "ñ 🗺️"}

CASES = [
    ("help", [["--help"], ["--query", "x", "--help"], ["--json", "--help"], ["--help", "--json"], ["--", "--help"], ["a", "--", "--help"]]),
    ("help errors", [["--help=x"], ["--help="], ["--help=true"], ["--HELP"], ["-h"]]),
    ("every argument goes to npx", [
        [], ["--query", "recognity", "--format", "json"], ["--domain", "recognity.fr", "--format", "json"],
        ["--json"], ["--json=true"], ["-h"], ["-x"], ["-abc"], ["-abc", "v"], ["--query=recognity"], ["--query", "-x"], ["--query"],
        ["--"], ["--", "--"], ["a", "--", "b"], ["--", "-", ""], ["-"], ["--version"], ["--describe", "x"],
        ["ñ 🗺️", "a b", "it's", '"q"', "$HOME", "`x`", "\n", "\t", ""], ["a", "b"], ["--query", "ñ", "--format", "json"],
    ]),
    ("streams, env and files", [
        ["--stderr"], ["--both"], ["--ansi"], ["--big", "1000"], ["--cwd"], ["--env"],
        ["--write", "out.txt", "hola ñ\nlinea 2"], ["--write", "sub/dir/f.txt", "x"],
    ]),
    ("stdin is inherited", [
        ("stdin", "hola ñ\nsegunda línea 🗺️\n"), ["--query", "x"], ["--json"],
        ("stdin", ""), ["--query", "y"],
        ("stdin", None), ["--query", "z"],
    ]),
    ("a walk of several steps", [
        ["--list"], ["--add", "primera"], ["--list"], ["--add", "segunda ñ 🗺️"], ["--add", ""], ["--list"],
    ]),
    ("broken notes", [
        ("write", "notes.json", "{"), ["--list"], ["--add", "x"],
        ("write", "notes.json", '{"a": 1}'), ["--list"], ["--add", "x"],
    ]),
    ("exit codes", [["--exit", str(n)] for n in (0, 1, 2, 42, 125, 126, 127, 128, 200, 255)]
        + [["--exit", "-1"], ["--exit", "300"], ["--exit", "x"], ["--exit"], ["--exit", "1.5"]]),
    ("signals", [["--signal", str(s)] for s in (1, 2, 13, 15)]),
    ("without npx", [
        ("env", {"PATH": str(EMPTY)}), [], ["--query", "x"], ["--json"], ["--help"], ["--help=x"],
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{EMPTY}"}), ["--query", "x"],
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{BIN}"}), ["--query", "x"], ["--help"],
        ("env", {"PATH": f"{BIN}/folder"}), ["--query", "x"],
        ("env", {"PATH": f"{BIN}/denied"}), ["--query", "x"],
        ("env", {"PATH": ""}), ["--query", "x"],
    ]),
    ("--describe", [["--describe"]]),
]

def only_describe(python, blood):
    """Python sent `--describe` to npx; Blood answered its own description and didn't run npx."""
    (plog, pfiles), (blog, bfiles) = python, blood
    if len(plog) != 1 or len(blog) != 1 or pfiles != bfiles:
        return False
    (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) = plog[0], blog[0]
    if pargs != ["--describe"] or bargs != ["--describe"] or pcode != 0 or bcode != 0 or berr != "":
        return False
    try:
        sent = json.loads(pout.splitlines()[0].removeprefix("argv: "))
        answer = json.loads(bout)
    except ValueError:
        return False
    return sent == ["--describe"] and perr == "" and answer.get("mechanism") == "--describe" \
        and answer.get("distribution") == "cli-anything-intelwatch" and [c["path"] for c in answer.get("commands", [])] == [""]

ACCEPTED = {
    "--describe": ("Blood answers --describe with its own description; Python forwards it to npx", only_describe),
}

IO = {
    # It forwards stdout and stderr from npx instead of writing them itself: no generic plain/json runs.
    "own": [
        {"name": "forwards plain", "args": ["--query", "x"], "env": {"PATH": OK_PATH}, "exit": 0, "output": "ok\n"},
        {"name": "forwards --json", "args": ["--json", "--query", "x"], "env": {"PATH": OK_PATH}, "exit": 0, "output": "ok\n"},
        {"name": "missing npx normal", "args": ["--query", "x"], "env": {"PATH": "/nonexistent"}, "exit": 1, "contains": "Error: 'npx' command not found"},
        {"name": "missing npx stderr /dev/full", "args": ["--query", "x"], "env": {"PATH": "/nonexistent"}, "err": "full", "exit": 120},
        {"name": "missing npx stdout /dev/full", "args": ["--query", "x"], "env": {"PATH": "/nonexistent"}, "out": "full", "exit": 1},
        {"name": "missing npx stderr closed pipe", "args": ["--query", "x"], "env": {"PATH": "/nonexistent"}, "err": "closed", "exit": 120},
        {"name": "usage error normal", "args": ["--help=x"], "exit": 2},
        {"name": "usage error stderr /dev/full", "args": ["--help=x"], "err": "full", "exit": 120},
        {"name": "usage error stderr closed pipe", "args": ["--help=x"], "err": "closed", "exit": 120},
    ],
}
