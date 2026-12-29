"""Every command against parity/fake_dify_workflow.py, found as `dify-workflow` on PATH.
$HOME/wire.log holds the arguments each version sent to it, so parity.py compares both the output and what was forwarded.
"""
import atexit, importlib.util, json, pathlib, shlex, shutil, sys
from tmpdir import mkdtemp
from _checks import interactive_not_ported


BIN = pathlib.Path(mkdtemp("fake-dify-"))
atexit.register(shutil.rmtree, BIN)
OK = pathlib.Path(mkdtemp("fake-dify-ok-"))
atexit.register(shutil.rmtree, OK)
(OK / "dify-workflow").write_text("#!/bin/sh\necho ok\n")
(OK / "dify-workflow").chmod(0o755)
FAKE = pathlib.Path(__file__).resolve().parent.parent / "fake_dify_workflow.py"
(BIN / "dify-workflow").write_text(f'#!{sys.executable} -I\nimport runpy\nrunpy.run_path({str(FAKE)!r}, run_name="__main__")\n')
(BIN / "dify-workflow").chmod(0o755)
# Folders with something called dify-workflow that can't be run.
for name, make in (("denied", lambda p: p.write_text("#!/bin/sh\nexit 0\n")), ("folder", lambda p: p.mkdir())):
    (BIN / name).mkdir()
    make(BIN / name / "dify-workflow")
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-dify-workflow"
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "dify-workflow" / "agent-harness"
TOOLS = pathlib.Path(__file__).resolve().parents[2] / "tools"
UV = shutil.which("uv") or ""
PYBIN = BIN / "py"
PYBIN.mkdir()
(PYBIN / "python3").symlink_to(sys.executable)
RUN = BIN / "run-dify"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-dify-workflow'; from cli_anything.dify_workflow.dify_workflow_cli import main; main()" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
PATH = f"{BIN}:{PYBIN}"
NO_UPSTREAM = str(PYBIN)
FAKE_MODULE = """import json, os, sys
from pathlib import Path
FAKE = json.loads(Path("fake.json").read_text()) if Path("fake.json").exists() else {}
HOME = Path(os.environ["HOME"])
with open(HOME / "wire.log", "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:], ensure_ascii=True) + "\\n")
if "env_dump" in FAKE:
    entries = sorted(k + b"=" + v for k, v in os.environb.items() if k.startswith(b"DIFY_ENV_"))
    with open(FAKE["env_dump"], "ab") as f:
        f.write(b"\\0".join(entries).hex().encode("ascii") + b"\\n")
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
LOCAL_MODULE = """from pathlib import Path
import sys
Path("ran-local").write_text("yes")
sys.stdout.write("desde la carpeta\\n")
"""
MODULE_CHECK = r'''import os, pathlib, shlex, shutil, subprocess, sys
sys.path.insert(0, __TOOLS__)
from tmpdir import mkdtemp
BLOOD = __BLOOD__
REAL = __PYTHON__
REAL_SH = __REAL_SH__
UV = __UV__
root = pathlib.Path(mkdtemp("dify-modcheck-"))

def say(text):
    print("dify-workflow module check: " + text, flush=True)

def has_module(py):
    env = {"HOME": str(root), "PATH": str(root), "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        p = subprocess.run([py, "-I", "-c", "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('dify_workflow') is not None else 1)"], env=env, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return True
    return p.returncode == 0

def uv_env():
    keep = ("PATH", "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.update(HOME=str(root / "uvhome"), XDG_DATA_HOME=str(root / "uvdata"), XDG_CACHE_HOME=str(root / "uvcache"),
               UV_PYTHON_INSTALL_DIR=str(root / "uvpython"), UV_CACHE_DIR=str(root / "uvcache" / "uv"),
               UV_NO_CONFIG="1", UV_NO_PROGRESS="1")
    for d in ("uvhome", "uvdata", "uvcache", "uvpython"):
        (root / d).mkdir(exist_ok=True)
    return env

def get_p310():
    if not UV:
        say("Python older than 3.11 checks skipped: uv is not available")
        return None
    env = uv_env()
    try:
        made = subprocess.run([UV, "python", "install", "3.10"], env=env, capture_output=True, text=True, timeout=180)
        if made.returncode != 0:
            say("Python older than 3.11 checks skipped: uv could not install Python 3.10 in a temporary folder")
            return None
        found = subprocess.run([UV, "python", "find", "3.10"], env=env, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        say("Python older than 3.11 checks skipped: uv did not answer")
        return None
    p = found.stdout.strip() if found.returncode == 0 else ""
    if not p:
        say("Python older than 3.11 checks skipped: uv found no Python 3.10")
        return None
    ok = subprocess.run([p, "-c", "import sys; raise SystemExit(0 if sys.version_info < (3, 11) else 1)"], capture_output=True)
    if ok.returncode != 0:
        say("Python older than 3.11 checks skipped: the interpreter found is not older than 3.11")
        return None
    return p

try:
    shim = root / "bin"; shim.mkdir()
    py = shim / "python3"
    py.write_text("#!/bin/sh\nfor a in \"$@\"; do\n  if [ \"$a\" = \"-P\" ]; then echo 'Unknown option: -P' >&2; exit 2; fi\ndone\nexec " + REAL_SH + " \"$@\"\n")
    py.chmod(0o755)
    shim_py = root / "binpy"; shim_py.mkdir()
    (shim_py / "python3").write_text("#!/bin/sh\nexit 1\n"); (shim_py / "python3").chmod(0o755)
    (shim_py / "python").write_text("#!/bin/sh\nexec " + REAL_SH + " \"$@\"\n"); (shim_py / "python").chmod(0o755)
    p310 = get_p310()
    shim310 = None
    if p310:
        shim310 = root / "bin310"; shim310.mkdir()
        (shim310 / "python3").write_text("#!/bin/sh\nexec " + shlex.quote(p310) + " \"$@\"\n")
        (shim310 / "python3").chmod(0o755)
    base_env = {"HOME": str(root), "TMPDIR": str(root), "LANG": "en_US.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    def setup(name, with_installed=False):
        work = root / name; work.mkdir()
        for mod in ("os", "site", "runpy", "stat", "posixpath", "genericpath", "abc", "io"):
            (work / f"{mod}.py").write_text(f"open('ran-{mod}','w').write('yes')\nraise RuntimeError('local {mod}')\n")
        (work / "sitecustomize.py").write_text("open('ran-sitecustomize','w').write('yes')\n")
        (work / "dify_workflow").mkdir()
        (work / "dify_workflow" / "__init__.py").write_text("")
        (work / "dify_workflow" / "cli.py").write_text("open('ran-module','w').write('yes')\nraise RuntimeError('local module')\n")
        site = None
        if with_installed:
            site = work / "site"
            (site / "dify_workflow").mkdir(parents=True)
            (site / "dify_workflow" / "__init__.py").write_text("")
            (site / "dify_workflow" / "cli.py").write_text(
                "open('installed-ran','w').write('yes')\n"
                "print('desde instalado')\n"
            )
        return work, site
    def run(work, bin_dir, pythonpath, *args):
        env = dict(base_env, PATH=str(bin_dir), PYTHONPATH=pythonpath)
        p = subprocess.run([BLOOD, *args], cwd=work, env=env, capture_output=True, text=True, timeout=30)
        return p.returncode, p.stdout, p.stderr
    def assert_clean(work, label):
        bad = sorted(p.name for p in work.glob("ran-*"))
        assert not bad, (label, bad)
    real_ok = not has_module(REAL)
    if not real_ok:
        say("checks for the current Python skipped: it finds an installed dify_workflow module")
    if real_ok:
        for label, bin_dir, pp in (("empty", shim, ""), ("colon", shim, ":")):
            work, _ = setup("no-" + label)
            rc, out, err = run(work, bin_dir, pp, "inspect", "x")
            assert rc == 1 and out == "" and "dify-workflow command not found" in err, (label, rc, out, err)
            assert_clean(work, label)
        for label, bin_dir, ppf in (("plain", shim, lambda s: str(s)), ("leading", shim, lambda s: ":" + str(s)), ("trailing", shim, lambda s: str(s) + ":")):
            work, site = setup("mod-" + label, with_installed=True)
            rc, out, err = run(work, bin_dir, ppf(site), "inspect", "x")
            assert rc == 0 and out == "desde instalado\n" and err == "", (label, rc, out, err)
            assert (work / "installed-ran").exists(), label
            assert_clean(work, label)
        work, site = setup("py-fallback", with_installed=True)
        rc, out, err = run(work, shim_py, str(site), "inspect", "x")
        assert rc == 0 and out == "desde instalado\n" and err == "", ("py-fallback", rc, out, err)
        assert (work / "installed-ran").exists(), "py-fallback"
        assert_clean(work, "py-fallback")
    if p310:
        if has_module(p310):
            say("Python 3.10 checks skipped: it finds an installed dify_workflow module")
        else:
            for label, pp in (("old310-empty", ""), ("old310-colon", ":")):
                work, _ = setup("no-" + label)
                rc, out, err = run(work, shim310, pp, "inspect", "x")
                assert rc == 1 and out == "" and "dify-workflow command not found" in err, (label, rc, out, err)
                assert_clean(work, label)
            work, site = setup("mod-old310-mod", with_installed=True)
            rc, out, err = run(work, shim310, ":" + str(site) + ":", "inspect", "x")
            assert rc == 0 and out == "desde instalado\n" and err == "", ("old310-mod", rc, out, err)
            assert (work / "installed-ran").exists(), "old310-mod"
            assert_clean(work, "old310-mod")
finally:
    shutil.rmtree(root, ignore_errors=True)
'''.replace("__BLOOD__", repr(str(BLOOD))).replace("__PYTHON__", repr(sys.executable)).replace("__REAL_SH__", repr(shlex.quote(sys.executable))).replace("__UV__", repr(UV)).replace("__TOOLS__", repr(str(TOOLS)))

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
    ("python module fallback", [("env", {"PATH": NO_UPSTREAM, "PYTHONPATH": f"{HARNESS}:mods", "PYTHONSAFEPATH": "1"}),
        ("write", "dify_workflow/__init__.py", ""), ("write", "dify_workflow/cli.py", LOCAL_MODULE),
        ("write", "mods/dify_workflow/__init__.py", ""), ("write", "mods/dify_workflow/cli.py", FAKE_MODULE),
        fake(stdout="desde modulo ñ\n"), ["inspect", "x", "--json"], ["edit", "add-node", "-f", "w.yaml", "-j"],
        ["inspect", "caf\udce9.yaml"],
        fake(code=4, stderr="falla modulo\n"), ["validate", "w.yaml"]]),
    ("module fallback looks only among installed modules", [("write", "check.py", MODULE_CHECK), ("sh", f'"{sys.executable}" check.py')]),
    ("upstream lookup", [("write", "fake.json", "{}"),
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{BIN}:{PYBIN}"}), ["inspect", "lookup"],
        ("env", {"PATH": f"{BIN}/folder:{BIN}/denied:{PYBIN}"}), ["inspect", "lookup"]]),
]

CASES.append(("stderr on success is dropped", [fake(stdout="ok\n", stderr="aviso ñ\n"), ["inspect", "w1"],
    fake(stderr="solo aviso\n"), ["validate", "w2"], fake(stdout="salida\n", stderr="warn1\nwarn2\n"), ["guide", "--json"]]))
PIPE = ("sh", f'printf %s \'{{"title":"desde stdin"}}\' | "{RUN}" edit update-node -f w.yaml --id code1 --data-file /dev/stdin > out.txt 2> err.txt; echo $? > rc.txt')
CASES.append(("stdin is inherited", [fake(stdin=True, stdout="listo\n"), PIPE]))
CTRL_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
args = __ARGS__
outname = sys.argv[1] if len(sys.argv) > 1 else "result.txt"
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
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
Path(outname).write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\nalive_child={alive}\n")
"""
CTRL = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", "['inspect', 'x']")
CTRL_RAW = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", "['inspect', os.fsdecode(b'caf\\xe9.yaml')]")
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
left = sorted(p.name for p in Path(os.environ["TMPDIR"]).glob("cli-anything-dify-*.err"))
Path(outname).write_text(f"rc={proc.returncode}\nleft={left}\n")
for name in (marker,):
    try:
        Path(name).unlink()
    except FileNotFoundError:
        pass
"""
TERM = TERM_SRC.replace("__RUN__", repr(str(RUN))).replace("__ARGS__", "['inspect', os.fsdecode(b'caf\\xe9.yaml')]")
CASES.append(("ctrl-c aborts and kills upstream", [("write", "ctrl.py", CTRL),
    fake(sleep=30, ignore_sigint=True, marker="started"), ("sh", f'"{sys.executable}" ctrl.py'),
    fake(sleep=30, sigint_cleanup=0.1, marker="started", cleanup_marker="cleaned-normal"), ("sh", f'"{sys.executable}" ctrl.py clean-normal.txt')]))
CASES.append(("ctrl-c aborts with raw arguments", [("write", "ctrl_raw.py", CTRL_RAW),
    fake(sleep=30, die_sigint=True, marker="started"), ("sh", f'"{sys.executable}" ctrl_raw.py die.txt'),
    fake(sleep=30, ignore_sigint=True, marker="started"), ("sh", f'"{sys.executable}" ctrl_raw.py ignore.txt'),
    fake(sleep=30, sigint_exit=0, marker="started"), ("sh", f'"{sys.executable}" ctrl_raw.py exit0.txt'),
    fake(sleep=30, sigint_cleanup=0.1, marker="started", cleanup_marker="cleaned-raw"), ("sh", f'"{sys.executable}" ctrl_raw.py rawclean.txt')]))
CASES.append(("environment bytes reach upstream intact", [
    ("env", {"DIFY_ENV_WEIRD": "caf\udce9", "DIFY_ENV_\udcffNAME": "valor"}),
    fake(env_dump="env-hex.txt"), ["inspect", "program-normal"], ["inspect", "caf\udce9.yaml"],
    ("env", {"PATH": NO_UPSTREAM, "PYTHONPATH": f"{HARNESS}:mods", "PYTHONSAFEPATH": "1"}),
    ("write", "mods/dify_workflow/__init__.py", ""), ("write", "mods/dify_workflow/cli.py", FAKE_MODULE),
    ["inspect", "module-normal"], ["inspect", "caf\udce9.yaml"],
    ("sh", f'"{sys.executable}" -c "from pathlib import Path; ls=Path(\'env-hex.txt\').read_text().splitlines(); assert len(ls)==4 and all(\'444946595f454e565f57454952443d636166e9\' in l and \'444946595f454e565fff4e414d453d76616c6f72\' in l for l in ls)"'),
]))
CASES.append(("ctrl-c aborts after stdout closes with raw arguments", [("write", "ctrl_raw_close.py", CTRL_RAW),
    fake(sleep=30, ignore_sigint=True, close_stdout=True, marker="started"),
    ("sh", f'"{sys.executable}" ctrl_raw_close.py closed.txt')]))
CASES.append(("background process holding stdout open is awaited", [fake(bg_stdout=0.3), ["inspect", "fondo"]]))
CASES.append(("terminate and hangup leave no stderr temp file with raw arguments", [
    ("write", "term.py", TERM),
    fake(sleep=30, marker="started-term"),
    ("sh", f'"{sys.executable}" term.py 15 started-term term.txt'),
    fake(sleep=30, marker="started-hup"),
    ("sh", f'"{sys.executable}" term.py 1 started-hup hup.txt'),
]))
CASES.append(("raw temp dir missing", [("env", {"TMPDIR": "/nonexistent-dify-tmp"}), fake(stdout="ok\n"), ["inspect", "caf\udce9.yaml"]]))
CASES.append(("interactive", [[], ["repl"]]))
CASES.append(("--describe", [["--describe"]]))

DESCRIBE_COMMANDS = [
    "checklist", "config add-question", "config add-tool", "config add-variable", "config remove-tool",
    "config set-model", "config set-opening", "config set-prompt", "create", "diff",
    "edit add-edge", "edit add-node", "edit remove-edge", "edit remove-node", "edit set-title",
    "edit update-node", "export", "guide", "import", "inspect", "layout", "list-node-types", "validate",
]

def answers_describe(python, blood):
    """Blood answers its own description; Python has no such option and reads it as an unknown command."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf:
        return False
    (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) = pl[0], bl[0]
    if pargs != ["--describe"] or bargs != ["--describe"]:
        return False
    if pcode != 2 or pout != "" or "No such command '--describe'" not in perr or "Usage: cli-anything-dify-workflow" not in perr:
        return False
    if bcode != 0 or berr != "" or not bout.endswith("\n"):
        return False
    try:
        answer = json.loads(bout)
    except ValueError:
        return False
    return answer.get("mechanism") == "--describe" and answer.get("distribution") == "cli-anything-dify-workflow" \
        and [c.get("path") for c in answer.get("commands", [])] == DESCRIBE_COMMANDS

try:
    HOST_MODULE = importlib.util.find_spec("dify_workflow") is not None
except (ImportError, ValueError):
    HOST_MODULE = True
if HOST_MODULE:
    print("dify-workflow: cases that look for the Python module fallback skipped: this Python finds an installed dify_workflow module", flush=True)
    CASES = [c for c in CASES if c[0] not in {"without upstream", "python module fallback", "module fallback looks only among installed modules", "upstream lookup", "environment bytes reach upstream intact"}]

ACCEPTED = {
    "interactive": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-dify-workflow")),
    "--describe": ("Blood answers its own description; Python has no such option", answers_describe),
}

IO = {
    "plain": ["inspect", "x"],
    "json": ["inspect", "x", "--json"],
    "bad": ["nope"],
    "env": {"PATH": str(OK)},
}
