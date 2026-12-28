"""Every command against parity/fake_dify_workflow.py, found as `dify-workflow` on PATH.
$HOME/wire.log holds the arguments each version sent to it, so parity.py compares both the output and what was forwarded.
"""
import atexit, json, pathlib, shutil, sys, tempfile

BIN = pathlib.Path(tempfile.mkdtemp(prefix="fake-dify-", dir="/tmp"))
atexit.register(shutil.rmtree, BIN)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_dify_workflow.py"
(BIN / "dify-workflow").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{FAKE}" "$@"\n')
(BIN / "dify-workflow").chmod(0o755)
# Folders with something called dify-workflow that can't be run.
for name, make in (("denied", lambda p: p.write_text("#!/bin/sh\nexit 0\n")), ("folder", lambda p: p.mkdir())):
    (BIN / name).mkdir()
    make(BIN / name / "dify-workflow")
EMPTY = BIN / "empty"
EMPTY.mkdir()
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-dify-workflow"
RUN = BIN / "run-dify"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-dify-workflow'; from cli_anything.dify_workflow.dify_workflow_cli import main; main()" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
PATH = f"{BIN}:/usr/bin:/bin"
NO_UPSTREAM = f"{EMPTY}:/usr/bin:/bin"
FAKE_MODULE = """import json, os, sys
from pathlib import Path
FAKE = json.loads(Path("fake.json").read_text()) if Path("fake.json").exists() else {}
HOME = Path(os.environ["HOME"])
with open(HOME / "wire.log", "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\\n")
def payload(name):
    if name + "_hex" in FAKE:
        return bytes.fromhex(FAKE[name + "_hex"])
    return FAKE.get(name, "").encode("utf-8")
sys.stdout.buffer.write(payload("stdout"))
sys.stdout.buffer.flush()
sys.stderr.buffer.write(payload("stderr"))
sys.stderr.buffer.flush()
sys.exit(int(FAKE.get("code", 0)))
"""

both = lambda *a: [list(a), [*a, "--json"]]
fake = lambda **k: ("write", "fake.json", json.dumps(k))

ALL = [
    ("checklist", "w.yaml"), ("create", "-o", "app.yaml", "--template", "llm"), ("diff", "a.yaml", "b.yaml"),
    ("export", "w.yaml", "-o", "out.json"), ("guide",), ("import", "in.yaml", "-o", "out.yaml"), ("inspect", "w.yaml"),
    ("layout", "w.yaml"), ("list-node-types",), ("validate", "w.yaml"), ("inspect",),
    ("edit", "add-node", "-f", "w.yaml", "--type", "code", "--title", "Proceso ñ"),
    ("edit", "remove-node", "-f", "w.yaml", "--id", "node-1"), ("edit", "update-node", "-f", "w.yaml", "--id", "n", "--title", "otro"),
    ("edit", "add-edge", "-f", "w.yaml", "--from", "a", "--to", "b"), ("edit", "remove-edge", "-f", "w.yaml", "--id", "e"),
    ("edit", "set-title", "-f", "w.yaml", "--title", "Título 🗺️"),
    ("config", "set-model", "-f", "w.yaml", "--provider", "openai", "--model", "gpt"),
    ("config", "set-prompt", "-f", "w.yaml", "--prompt", "hola ñ"),
    ("config", "add-variable", "-f", "w.yaml", "--name", "x", "--value", "1"),
    ("config", "set-opening", "-f", "w.yaml", "--text", "hola"),
    ("config", "add-question", "-f", "w.yaml", "--text", "¿qué?"),
    ("config", "add-tool", "-f", "w.yaml", "--name", "t"),
    ("config", "remove-tool", "-f", "w.yaml", "--name", "t"),
]
ARGS = [
    ("inspect", "archivo con espacios.yaml", "--json"), ("inspect", "--foo", "a", "--bar", "b"), ("inspect", "a", "--foo", "b", "c"),
    ("inspect", "--", "-x", "--help", "y"), ("inspect", "--x=y", "z"), ("inspect", "-ab", "-c", "d"), ("inspect", "-ojson"),
    ("inspect", "--template=llm", "-j"), ("inspect", "-h"), ("inspect", "--version"), ("inspect", "--foo=bar=baz"),
    ("inspect", "--"), ("inspect", "--", "--"), ("inspect", ""), ("inspect", " línea\nnueva ", "--", ""),
    ("inspect", "é\u0301", "日本語"), ("edit", "add-node", "-f", "w.yaml", "--title", "ñ 🗺️ \"q\" 's' $HOME"),
    ("config", "set-prompt", "-f", "w.yaml", "--prompt", ""), ("edit", "add-node", "--", "--help"),
    ("config", "add-variable", "-f", "w.yaml", "--name", "", "--value", "-1.5"),
    ("inspect", "caf\udce9.yaml", "ñ"),
]
OUTPUTS = [
    ({}, ["inspect", "vacio"]),
    ({"stdout": "\n\n \t\u00a0\u2028"}, ["inspect", "blanco"]),
    ({"stdout": "hola"}, ["inspect", "sin-salto"]),
    ({"stdout": "hola\n"}, ["inspect", "salto"]),
    ({"stdout": "hola\n\n\n"}, ["inspect", "saltos"]),
    ({"stdout": "  hola  \n"}, ["inspect", "espacios"]),
    ({"stdout": "a\r\nb\r\nc\r"}, ["inspect", "crlf"]),
    ({"stdout": "\x1b[31mrojo\x1b[0m\n"}, ["inspect", "ansi"]),
    ({"stdout_hex": b"ok \xff\xfe \xe2\x82 end\n".hex()}, ["inspect", "invalido"]),
    ({"stdout_hex": b"\x00a\x00\n".hex()}, ["inspect", "nul"]),
    ({"stdout": "ñandú 🗺️\nsegunda\n"}, ["inspect", "unicode"]),
    ({"stdout": "fila ñ\n" * 500}, ["inspect", "largo"]),
]
FAILURES = [
    ({"code": 3, "stderr": "boom ñ\n", "stdout": "parcial\n"}, ["inspect", "f1"]),
    ({"code": 1, "stdout": "solo stdout\n"}, ["inspect", "f2"]),
    ({"code": 2}, ["inspect", "f3"]),
    ({"code": 5, "stderr": "  \n\u00a0", "stdout": "ignorado"}, ["inspect", "f4"]),
    ({"code": 1, "stderr": "err\nline2\n"}, ["inspect", "f5"]),
    ({"code": 1, "stderr": "\x1b[31mrojo\x1b[0m\n"}, ["inspect", "f6"]),
    ({"code": 1, "stderr": "x" * 400 + "\n"}, ["inspect", "f7"]),
    ({"signal": 15, "stderr": "muerto\n"}, ["inspect", "f8"]),
    ({"signal": 9, "stdout": "x\n"}, ["inspect", "f9"]),
]

CASES = [
    ("help everywhere", [["--help"], ["config", "--help"], ["edit", "--help"], ["--help", "inspect"], ["inspect", "--help", "file"],
        ["inspect", "--foo", "--help"], ["--version"], ["--version", "inspect", "file"], ["--version", "inspect", "--help"]]
        + [[*a[:2], "--help"] for a in ALL] + [[a[0], "--help"] for a in ALL if len(a) == 1]),
    ("usage errors", [["nope"], ["config"], ["edit"], ["config", "nope"], ["edit", "nope"], ["--foo"], ["-x"], ["--json"],
        ["--json", "inspect", "x"], ["--version=1"], ["-h"], ["--", "inspect", "x"], ["", "x"]]),
    ("every command", [step for a in ALL for step in both(*a)]),
    ("arguments forwarded", [step for a in ARGS for step in both(*a)]),
    ("output shapes", [step for k, a in OUTPUTS for step in (fake(**k), *both(*a))]),
    ("failures", [step for k, a in FAILURES for step in [fake(**k), ["inspect", a[1]], ["inspect", a[1], "--json"]]]),
    ("without upstream", [("env", {"PATH": NO_UPSTREAM}), ["inspect", "x"], ["inspect", "x", "--json"],
        ["edit", "add-node", "-f", "w.yaml"], ["--help"], ["--version"], ["config"], ["nope"]]),
    ("python module fallback", [("env", {"PATH": NO_UPSTREAM}),
        ("write", "dify_workflow/__init__.py", ""), ("write", "dify_workflow/cli.py", FAKE_MODULE),
        fake(stdout="desde modulo ñ\n"), ["inspect", "x", "--json"], ["edit", "add-node", "-f", "w.yaml", "-j"],
        fake(code=4, stderr="falla modulo\n"), ["validate", "w.yaml"]]),
    ("upstream lookup", [("write", "fake.json", "{}"),
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{BIN}:/usr/bin:/bin"}), ["inspect", "lookup"],
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{EMPTY}:/usr/bin:/bin"}), ["inspect", "lookup"]]),
]

CASES.append(("stderr on success is dropped", [fake(stdout="ok\n", stderr="aviso ñ\n"), ["inspect", "w1"],
    fake(stderr="solo aviso\n"), ["validate", "w2"], fake(stdout="salida\n", stderr="warn1\nwarn2\n"), ["guide", "--json"]]))
PIPE = ("sh", f'printf %s \'{{"title":"desde stdin"}}\' | "{RUN}" edit update-node -f w.yaml --id code1 --data-file /dev/stdin > out.txt 2> err.txt; echo $? > rc.txt')
CASES.append(("stdin is inherited", [fake(stdin=True, stdout="listo\n"), PIPE]))
CTRL = r"""import os, signal, subprocess, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
proc = subprocess.Popen([__RUN__, "inspect", "x"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 5
while not Path("started").exists() and time.time() < deadline:
    time.sleep(0.02)
time.sleep(0.2)
pid = int(Path("started").read_text())
os.killpg(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=5)
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
    out += b"<TIMEOUT>"
alive = True
fin = time.time() + 2
while time.time() < fin:
    try:
        os.kill(pid, 0)
        time.sleep(0.02)
    except ProcessLookupError:
        alive = False
        break
if alive:
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        alive = False
for name in ("started",):
    try:
        Path(name).unlink()
    except FileNotFoundError:
        pass
Path("result.txt").write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\nalive_child={alive}\n")
""".replace("__RUN__", repr(str(RUN)))
CASES.append(("ctrl-c aborts and kills upstream", [("write", "ctrl.py", CTRL),
    fake(sleep=30, ignore_sigint=True, marker="started"), ("sh", "python3 ctrl.py")]))
