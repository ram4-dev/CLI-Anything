"""Every command against parity/fake_notebooklm.py, found as notebooklm on PATH.
$HOME/wire.log holds the arguments each version sent to it, and $HOME/.cli-anything-notebooklm/session.json is
compared as a file, so parity.py checks both the output and what was forwarded and saved."""
import atexit, base64, json, pathlib, shutil, sys
from tmpdir import mkdtemp
from _checks import answers_describe

ENV = {"PYTHONSAFEPATH": "1"}
BIN = pathlib.Path(mkdtemp("fake-notebooklm-"))
atexit.register(shutil.rmtree, BIN)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_notebooklm.py"
(BIN / "notebooklm").write_text(f'#!{sys.executable} -I\nimport runpy\nrunpy.run_path({str(FAKE)!r}, run_name="__main__")\n')
(BIN / "notebooklm").chmod(0o755)
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-notebooklm"
RUN = BIN / "run-notebooklm"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-notebooklm'; from cli_anything.notebooklm.notebooklm_cli import main; main()" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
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

HOME_SRC = r"""import json, os, subprocess, sys
from pathlib import Path
mode, outname = sys.argv[1], sys.argv[2]
work = Path.cwd()
planted = work / ".cli-anything-notebooklm" / "session.json"
planted.parent.mkdir(parents=True, exist_ok=True)
planted.write_text('{"active_notebook": "plantado"}')
tmp = Path(os.environ["TMPDIR"])
fake_home = tmp / "user-home"
fake_home.mkdir(exist_ok=True)
rel_home = work / "relhome"
nonutf_home = Path(os.fsdecode(str(tmp).encode() + b"/h-\xff"))
args = ["--notebook", "mio", "--json", "auth", "login"]
env = dict(os.environ)
if mode == "unset":
    env.pop("HOME", None)
elif mode == "relative":
    env["HOME"] = "relhome"
elif mode == "nonutf8":
    env["HOME"] = os.fsdecode(str(tmp).encode() + b"/h-\xff")
else:
    raise SystemExit("unknown mode")
if os.environ.get("PYTHONPATH"):
    code = (
        "import os, pwd, sys\n"
        "fake = os.environ.pop('FAKE_PASSWD_HOME')\n"
        "def getpwuid(uid):\n"
        "    return pwd.struct_passwd(('u','x',uid,uid,'',fake,'/bin/sh'))\n"
        "pwd.getpwuid = getpwuid\n"
        "sys.argv = ['cli-anything-notebooklm'] + sys.argv[1:]\n"
        "from cli_anything.notebooklm.notebooklm_cli import main\n"
        "main()\n"
    )
    env["FAKE_PASSWD_HOME"] = str(fake_home)
    cmd = [sys.executable, "-c", code, *args]
else:
    cmd = [__RUN__, *args]
p = subprocess.run(cmd, cwd=work, env=env, capture_output=True)
err = p.stderr.decode("utf8", "replace")
if "Traceback (most recent call last)" in err:
    err = "CRASH " + err.strip().split("\n")[-1] + "\n"
def read(p):
    return p.read_text() if p.exists() else None
res = {
  "rc": p.returncode,
  "out": p.stdout.decode("utf8", "replace"),
  "err": err,
  "planted": planted.read_text(),
  "fake_home_session": read(fake_home / ".cli-anything-notebooklm" / "session.json"),
  "rel_home_session": read(rel_home / ".cli-anything-notebooklm" / "session.json"),
  "nonutf_home_session": read(nonutf_home / ".cli-anything-notebooklm" / "session.json"),
  "work_entries": sorted(str(x.relative_to(work)) for x in work.rglob("*")),
}
Path(outname).write_text(json.dumps(res, indent=2, sort_keys=True))
"""
HOME_HELPERS = {m: HOME_SRC.replace("__RUN__", repr(str(RUN))) for m in ("unset", "relative", "nonutf8")}
HOME_SESSION = '{\n  "active_notebook": "mio"\n}'
LOGIN_JSON_ERROR = '{"error": "JSON output is not supported for command: login", "type": "RuntimeError"}\n'

def read_result(files, name):
    for k, v in files.items():
        if k.endswith("/" + name):
            return json.loads(v)
    return None

def home_check(mode, message, session_key):
    def check(python, blood):
        (_, pf), (_, bf) = python, blood
        pr = read_result(pf, f"home-{mode}.json"); br = read_result(bf, f"home-{mode}.json")
        if pr is None or br is None: return False
        if pr["planted"] != '{"active_notebook": "plantado"}' or br["planted"] != '{"active_notebook": "plantado"}': return False
        if pr["rc"] != 1 or pr["out"] != LOGIN_JSON_ERROR or pr["err"] != "": return False
        if pr[session_key] != HOME_SESSION: return False
        if br["rc"] != 1 or br["out"] != "" or br["err"] != "CRASH RuntimeError: " + message + "\n": return False
        if br[session_key] is not None: return False
        if set(bf) - set(pf): return False
        extra = set(pf) - set(bf)
        if len(extra) != 1 or not next(iter(extra)).endswith("/.cli-anything-notebooklm/session.json"): return False
        return True
    return check

def fake(**kwargs):
    return ("write", "fake.json", json.dumps(kwargs))

def session_step(text):
    b64 = base64.b64encode(text.encode()).decode()
    code = ("import base64, os, pathlib; "
            "p = pathlib.Path(os.environ['HOME']) / '.cli-anything-notebooklm' / 'session.json'; "
            "p.parent.mkdir(parents=True, exist_ok=True); "
            f"p.write_bytes(base64.b64decode('{b64}'))")
    return ("sh", f'"{sys.executable}" -c "{code}"')

def jfake(**kwargs):
    payload = {"title": "Cuaderno ñ 🗺️", "count": 2, "items": ["a", "b"], "ok": True}
    return fake(stdout="  resultado ñ 🗺️  \n", stdout_json=json.dumps(payload), **kwargs)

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
        steps += [session_step(json.dumps({"active_notebook": "nb-active"}))]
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
    session_step("{"), ["source", "list"],
    session_step(""), ["source", "list"],
    session_step('{"active_notebook": null, "otro": 1}'), ["source", "list"],
    session_step('{"active_notebook": ""}'), ["source", "list"],
    session_step('{"active_notebook": 5}'), ["source", "list"],
    session_step('{"active_notebook": 5}'), ["--json", "source", "list"],
    session_step('[]'), ["source", "list"],
    session_step('[]'), ["--json", "source", "list"],
    session_step('[]'), ["--notebook", "x", "auth", "status"],
    session_step('{"active_notebook": "a"}'), ["--notebook", "b", "share", "status"],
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
    fake(stdout="a\x1b\x1b[0m[31mX\n"), ["auth", "check"],
    fake(stdout="\x1b\x1b[1m\x1b[0mX\n"), ["--json", "auth", "check"],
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
CASES.append(("raw root --notebook reaches the program and session file", [
    fake(),
    ["--notebook", "nb-\udce9", "source", "list"],
    ["--json", "--notebook", "nb-\udce9", "source", "list"],
    ["--notebook", "ñ\udce9🗺️", "source", "list"],
    ["--notebook", "\udcff\udcfe", "source", "list"],
    ["--notebook", "nb-\udced\udca0\udc80", "source", "list"],
    ["--notebook", "nb-\udcc0\udc80", "source", "list"],
    ["--notebook=ca\udce9", "source", "list"],
    ["--notebook", "uno-\udce9", "--notebook", "dos-\udcff", "source", "list"],
    ["--notebook", "nb-\udce9", "source", "list", "--notebook", "sub-\udce9"],
    ["--notebook", "sub-\udce9", "chat", "ask", "Q"],
]))
CASES.append(("session active notebook with raw-byte surrogates", [
    jfake(),
    session_step('{"active_notebook": "nb-\\udce9"}'), ["source", "list"],
    ["--json", "source", "list"],
    session_step('{"active_notebook": "a\\udc80b"}'), ["source", "list"],
    ["--notebook", "nuevo", "auth", "status"],
]))
CASES.append(("session other keys keep lone surrogates when saving", [
    session_step('{"active_notebook": "viejo", "x": "b\\udce9b", "\\udcff": "c\\ud800d", "ok": "ñ 🗺️"}'),
    ["--notebook", "nuevo", "auth", "status"],
    ["--json", "auth", "status"],
]))
CASES.append(("dashes, interspersed options and command-like values", [
    jfake(),
    # -- in the root
    ["--", "chat", "ask", "Q"],
    ["--json", "--", "chat", "ask", "Q"],
    ["--notebook", "root-a", "--", "chat", "ask", "Q"],
    ["--", "notebook", "create", "nombre"],
    ["--json", "--", "download", "report", "out.md"],
    # -- between group and subcommand
    ["chat", "--", "ask", "Q"],
    ["--json", "chat", "--", "ask", "Q"],
    ["download", "--", "report", "out.md"],
    ["source", "--", "add-url", "https://x"],
    ["notebook", "--", "create", "nombre"],
    ["source", "--", "list", "--notebook", "nb1"],
    ["chat", "--", "history", "--notebook", "nb2"],
    ["artifact", "--", "list", "--notebook", "nb3"],
    ["artifact", "--", "generate-report", "--notebook", "nb4"],
    ["download", "--", "report", "--notebook", "nb5", "out.md"],
    ["share", "--", "status", "--notebook", "nb6"],
    ["--notebook", "root-a", "chat", "--", "ask", "--notebook", "sub-b", "Q"],
    # -- after the leaf command
    ["chat", "ask", "--", "Q"],
    ["chat", "ask", "--notebook", "z", "--", "Q"],
    ["source", "add-url", "--notebook", "z", "--", "https://x"],
    ["download", "report", "--", "out.md"],
    ["chat", "ask", "--", "--notebook"],
    ["chat", "ask", "--", "ask"],
    # options interspersed
    ["chat", "ask", "--notebook", "z", "Q"],
    ["chat", "ask", "Q", "--notebook", "z"],
    ["chat", "ask", "--notebook=z", "Q"],
    ["chat", "ask", "Q", "--notebook=z"],
    ["--notebook", "root-a", "source", "list", "--notebook", "sub-b"],
    ["--json", "chat", "ask", "Q", "--notebook", "z"],
    ["--json", "source", "add-url", "--notebook", "z", "https://x"],
    ["--json", "download", "report", "out.md", "--notebook=z"],
    # a value equal to the command word
    ["notebook", "create", "create"],
    ["source", "add-url", "add-url"],
    ["chat", "ask", "ask"],
    ["download", "report", "report"],
    ["--json", "chat", "ask", "ask"],
    # option value equal to a command word and to --
    ["chat", "ask", "--notebook", "ask", "Q"],
    ["chat", "ask", "--notebook", "--", "--", "Q"],
    ["chat", "ask", "--notebook=ask", "Q"],
]))
CASES.append(("raw bytes with dashes and interspersed options", [
    jfake(),
    ["chat", "--", "ask", "caf\udce9"],
    ["--json", "chat", "--", "ask", "caf\udce9"],
    ["download", "--", "report", "out-\udce9.md"],
    ["source", "--", "add-url", "https://x/\udcff"],
    ["notebook", "--", "create", "n-\udce9"],
    ["chat", "ask", "--", "Q\udcff"],
    ["chat", "ask", "--notebook", "nb-\udce9", "Q"],
    ["chat", "--", "ask", "--notebook", "nb-\udcff", "Q"],
    ["chat", "ask", "--notebook=ca\udce9", "Q"],
    ["--json", "source", "list", "--notebook", "nb-\udce9"],
    ["--json", "chat", "ask", "Q\udce9", "--notebook", "nb-\udcff"],
    ["--notebook", "root-ok", "chat", "--", "ask", "caf\udce9"],
    ["--notebook", "root-ok", "chat", "ask", "--notebook", "nb-\udce9", "Q"],
    ["chat", "--", "ask", "--", "ask-\udce9"],
]))
CASES.append(("session active notebook with a lone surrogate", [
    jfake(),
    session_step('{"active_notebook": "\\ud800"}'),
    ["source", "list"],
    ["--json", "source", "list"],
    ["chat", "ask", "Q"],
    ["notebook", "summary"],
    ["chat", "ask", "Q", "--notebook", "explicito"],
    session_step('{"active_notebook": "a\\ud800b"}'),
    ["source", "list"],
    ["--json", "chat", "ask", "Q"],
    session_step('{"active_notebook": "caf\\ufffd"}'),
    ["source", "list"],
    ["--json", "source", "list"],
    session_step('{"active_notebook": "\\ud800"}'),
    ["--notebook", "bueno", "auth", "status"],
]))
CTRL_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
mode = sys.argv[3] if len(sys.argv) > 3 else "default"
cleanup = sys.argv[4] if len(sys.argv) > 4 else ""
def init_sigint():
    signal.signal(signal.SIGINT, signal.SIG_IGN if mode == "ignore" else signal.SIG_DFL)
marker, outname = sys.argv[1], sys.argv[2]
proc = subprocess.Popen([__RUN__, *__ARGS__], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=init_sigint)
deadline = time.time() + 5
while not Path(marker).exists() and time.time() < deadline:
    time.sleep(0.02)
time.sleep(0.2)
pid = int(Path(marker).read_text())
os.killpg(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=5)
except subprocess.TimeoutExpired:
    os.kill(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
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
Path(outname).write_text(f"rc={proc.returncode}\nout={out.decode('utf8','replace')!r}\nerr={err.decode('utf8','replace')!r}\nalive_child={alive}\ncleaned={Path(cleanup).exists() if cleanup else False}\n")
try:
    Path(marker).unlink()
except FileNotFoundError:
    pass
"""
CTRL = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", "['auth', 'status']")
CTRL_RAW = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", "['download', 'report', os.fsdecode(b'caf\\xe9.md')]")
SESS_READ_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
def dfl():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
outname = sys.argv[1]
sess = Path(os.environ["HOME"]) / ".cli-anything-notebooklm" / "session.json"
def run(args, label):
    sess.parent.mkdir(parents=True, exist_ok=True)
    if sess.exists() or sess.is_symlink():
        sess.unlink()
    os.mkfifo(sess)
    proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=dfl)
    time.sleep(1.5)
    os.killpg(proc.pid, signal.SIGINT)
    try:
        out, err = proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, err = proc.communicate()
    sess.unlink()
    return (label, proc.returncode, out.decode("utf8", "replace"), err.decode("utf8", "replace"))
lines = [run(["source", "list"], "plain"), run(["--json", "source", "list"], "json")]
Path(outname).write_text("\n".join(repr(x) for x in lines) + "\n")
"""
SESS_READ = SESS_READ_SRC.replace("__RUN__", repr(str(RUN)))
SESS_SAVE_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
def dfl():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
outname = sys.argv[1]
home = Path(os.environ["HOME"])
d = home / ".cli-anything-notebooklm"
sess = d / "session.json"
d.mkdir(parents=True, exist_ok=True)
sess.write_text('{"active_notebook": "viejo", "pad": "' + "x" * 5000000 + '"}')
initial = sess.stat().st_size
proc = subprocess.Popen([__RUN__, "--notebook", "nuevo", "auth", "status"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=dfl)
deadline = time.time() + 15
started = False
while time.time() < deadline:
    entries = list(d.iterdir())
    hit = False
    for e in entries:
        if not e.is_file():
            continue
        size = e.stat().st_size
        if e.name == "session.json" and size == initial:
            continue
        if size > initial // 2:
            hit = True
    if hit:
        started = True
        break
    time.sleep(0.0002)
if started:
    os.killpg(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=20)
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
left = sorted(p.name for p in d.iterdir() if p.name != "session.json")
Path(outname).write_text(f"started={started}\nrc={proc.returncode}\nout={out.decode('utf8', 'replace')!r}\nerr={err.decode('utf8', 'replace')!r}\nleft={left}\n")
"""
SESS_SAVE = SESS_SAVE_SRC.replace("__RUN__", repr(str(RUN)))
TERM_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
sig = int(sys.argv[1])
marker = sys.argv[2]
outname = sys.argv[3]
proc = subprocess.Popen([__RUN__, *__ARGS__], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 5
while not Path(marker).exists() and time.time() < deadline:
    time.sleep(0.02)
time.sleep(0.2)
pid = int(Path(marker).read_text())
os.kill(proc.pid, sig)
try:
    proc.wait(timeout=5)
except subprocess.TimeoutExpired:
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait()
try:
    os.kill(pid, signal.SIGKILL)
except ProcessLookupError:
    pass
fin = time.time() + 2
while time.time() < fin:
    try:
        os.kill(pid, 0)
        time.sleep(0.02)
    except ProcessLookupError:
        break
left = sorted(p.name for p in Path(os.environ["TMPDIR"]).glob("cli-anything-notebooklm-*.err"))
Path(outname).write_text(f"rc={proc.returncode}\nleft={left}\n")
try:
    Path(marker).unlink()
except FileNotFoundError:
    pass
"""
TERM = TERM_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", "['auth', 'status']")

SLOW_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
outname = sys.argv[1]
proc = subprocess.Popen([__RUN__, *__ARGS__], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
seen = b""
fd = proc.stdout.fileno()
while len(seen) < 200:
    b = os.read(fd, 1)
    if not b: break
    seen += b
    time.sleep(0.001)
os.killpg(proc.pid, signal.SIGINT)
while True:
    chunk = os.read(fd, 65536)
    if not chunk: break
    seen += chunk
err = proc.stderr.read()
try:
    rc = proc.wait(timeout=5)
except subprocess.TimeoutExpired:
    os.kill(proc.pid, signal.SIGKILL)
    rc = proc.wait()
Path(outname).write_text(f"rc={rc}\nhead={seen[:20]!r}\nerr={err.decode('utf8','replace')!r}\nsome={len(seen) > 200}\n")
"""
SLOW = SLOW_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", "['chat', 'history']")
HUGE = "x" * 500000
CASES.append(("ctrl-c while printing a large output to a slow reader", [
    ("write", "slow.py", SLOW),
    fake(stdout=HUGE), ("sh", f'"{sys.executable}" slow.py slow.txt'),
]))
CASES.append(("slow, big, closed stdout and signal exit", [
    fake(sleep=0.2, stdout="lento ñ\n"), ["auth", "status"],
    fake(stdout="".join(f"linea {i} ñ 🗺️\n" for i in range(200))), ["chat", "history"],
    fake(stdout="ok\n", stderr="aviso ignorado\n".replace("\\n", "\n") + "x" * 5000, code=0), ["auth", "status"],
    fake(stdout="algo\n", close_stdout=True), ["auth", "status"],
    fake(stdout="algo\n", close_stdout=True), ["--json", "auth", "status"],
    fake(stdout="parcial\n", stderr="morí\n", signal=15), ["auth", "status"],
    fake(stdout="parcial\n", stderr="morí\n", signal=15), ["--json", "auth", "status"],
    fake(stdout="fondo\n", bg_stdout=0.3), ["auth", "status"],
]))
CASES.append(("ctrl-c aborts and kills the program", [
    ("write", "ctrl.py", CTRL),
    fake(sleep=30, die_sigint=True, marker="started"), ("sh", f'"{sys.executable}" ctrl.py started die.txt'),
    fake(sleep=30, ignore_sigint=True, marker="started"), ("sh", f'"{sys.executable}" ctrl.py started ignore.txt'),
    fake(sleep=30, sigint_exit=0, marker="started"), ("sh", f'"{sys.executable}" ctrl.py started exit0.txt'),
    fake(sleep=30, sigint_cleanup=0.1, marker="started", cleanup_marker="cleaned"), ("sh", f'"{sys.executable}" ctrl.py started clean.txt default cleaned'),
]))
CASES.append(("ctrl-c ignored at startup is not watched", [
    ("write", "ctrl.py", CTRL),
    fake(sleep=0.5, stdout="ok\n", marker="started"), ("sh", f'"{sys.executable}" ctrl.py started ignored.txt ignore'),
]))
CASES.append(("ctrl-c with raw arguments", [
    ("write", "ctrl_raw.py", CTRL_RAW),
    fake(sleep=30, die_sigint=True, marker="started"), ("sh", f'"{sys.executable}" ctrl_raw.py started die.txt'),
    fake(sleep=30, ignore_sigint=True, marker="started"), ("sh", f'"{sys.executable}" ctrl_raw.py started ignore.txt'),
]))
CASES.append(("ctrl-c after stdout closes", [
    ("write", "ctrl.py", CTRL),
    fake(sleep=30, ignore_sigint=True, close_stdout=True, marker="started"), ("sh", f'"{sys.executable}" ctrl.py started closed.txt'),
]))
CASES.append(("ctrl-c while reading session.json", [
    ("write", "sess_read.py", SESS_READ),
    ("sh", f'"{sys.executable}" sess_read.py sess_read.txt'),
]))
CASES.append(("ctrl-c while saving session.json finishes the save", [
    ("write", "sess_save.py", SESS_SAVE),
    ("sh", f'"{sys.executable}" sess_save.py sess_save.txt'),
]))
CASES.append(("terminate and hangup leave no stderr temp file", [
    ("write", "term.py", TERM),
    fake(sleep=30, marker="started-term"), ("sh", f'"{sys.executable}" term.py 15 started-term term.txt'),
    fake(sleep=30, marker="started-hup"), ("sh", f'"{sys.executable}" term.py 1 started-hup hup.txt'),
]))
SETUP = """import os, sys
from pathlib import Path
home = Path(os.environ["HOME"])
sess = home / ".cli-anything-notebooklm" / "session.json"
op = sys.argv[1]
def clear(p):
    if p.is_symlink() or p.is_file():
        p.unlink()
    elif p.is_dir():
        import shutil
        shutil.rmtree(p)
if op == "invalid_utf8":
    sess.parent.mkdir(parents=True, exist_ok=True)
    sess.write_bytes(b"\\xff\\xfe")
elif op == "session_dir":
    clear(sess)
    sess.mkdir(parents=True, exist_ok=True)
elif op == "parent_file":
    clear(sess)
    clear(sess.parent)
    sess.parent.write_text("x")
elif op == "parent_dir":
    clear(sess.parent)
    sess.parent.mkdir(parents=True, exist_ok=True)
elif op == "readonly_session":
    sess.parent.mkdir(parents=True, exist_ok=True)
    sess.write_text('{"active_notebook": "orig"}')
    sess.chmod(0o444)
elif op == "writable_session":
    sess.chmod(0o644)
elif op == "readonly_dir":
    clear(sess)
    sess.parent.chmod(0o555)
elif op == "writable_dir":
    sess.parent.chmod(0o755)
elif op == "symlink_session":
    sess.parent.chmod(0o755)
    clear(sess)
    target = home / "target.json"
    target.write_text("{}")
    sess.symlink_to(target)
else:
    raise SystemExit("unknown op")
"""
CASES.append(("session failures in HOME", [
    jfake(),
    ("write", "setup.py", SETUP),
    ("sh", f'"{sys.executable}" setup.py invalid_utf8'), ["source", "list"], ["--json", "source", "list"],
    ("sh", f'"{sys.executable}" setup.py session_dir'), ["source", "list"], ["--json", "source", "list"],
    ("sh", f'"{sys.executable}" setup.py parent_file'), ["source", "list"],
    ("sh", f'"{sys.executable}" setup.py parent_dir'),
    ("sh", f'"{sys.executable}" setup.py readonly_session'), ["source", "list"],
    ["--notebook", "nuevo", "auth", "status"], ["--json", "--notebook", "nuevo", "auth", "status"],
    ("sh", f'"{sys.executable}" setup.py writable_session'),
    ("sh", f'"{sys.executable}" setup.py readonly_dir'), ["--notebook", "x", "auth", "status"], ["source", "list"],
    ("sh", f'"{sys.executable}" setup.py symlink_session'), ["--notebook", "sym", "auth", "status"],
]))
CASES.append(("HOME empty is root, not the current folder", [
    ("write", ".cli-anything-notebooklm/session.json", '{"active_notebook": "plantado"}'),
    ("env", {"HOME": ""}),
    ["--notebook", "mio", "--json", "auth", "login"],
    ["source", "list"],
]))
for mode, title in (("unset", "HOME unset does not read or write the current folder"),
                    ("relative", "HOME relative does not read or write the current folder"),
                    ("nonutf8", "HOME not UTF-8 does not read or write the current folder")):
    CASES.append((title, [
        ("write", f"home_{mode}.py", HOME_HELPERS[mode]),
        ("sh", f'"{sys.executable}" home_{mode}.py {mode} home-{mode}.json'),
    ]))
CASES.append(("session active notebook with a NUL byte", [
    jfake(),
    session_step('{"active_notebook": "a\\u0000b"}'),
    ["source", "list"],
    ["--json", "source", "list"],
    ["chat", "ask", "Q"],
]))
CASES.append(("interactive placeholder", [[], ["--json"], ["repl"], ["--notebook", "x"]]))
CASES.append(("--describe", [["--describe"]]))

def nul_check(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl): return False
    for i, ((pargs, pcode, pout, perr), (bargs, bcode, bout, berr)) in enumerate(zip(pl, bl)):
        if pargs != bargs or pcode != 1 or bcode != 1: return False
        if i == 1:
            if pout != '{"error": "embedded null byte", "type": "ValueError"}\n' or perr != "": return False
            if not bout.startswith('{"error": "Invalid argument: '): return False
            if not bout.endswith('\", "type": "OSError"}\n'): return False
            if berr != "": return False
        else:
            if pout != "" or bout != "": return False
            if perr != "Error: embedded null byte\n": return False
            if not (berr.startswith("Error: Invalid argument: '") and berr.endswith("'\n")): return False
    return True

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
    "HOME unset does not read or write the current folder": ("Blood refuses without a home directory; Python uses the system user's home", home_check("unset", "HOME is not set and no home directory is available", "fake_home_session")),
    "HOME relative does not read or write the current folder": ("Blood refuses a relative HOME; Python uses it under the work folder", home_check("relative", "HOME must be an absolute path", "rel_home_session")),
    "HOME not UTF-8 does not read or write the current folder": ("Blood refuses a non-UTF-8 HOME; Python uses its bytes under the box", home_check("nonutf8", "HOME is not valid UTF-8", "nonutf_home_session")),
    "session active notebook with a NUL byte": ("Blood raises OSError for the NUL byte; Python raises ValueError", nul_check),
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
