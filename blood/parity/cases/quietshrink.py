"""quietshrink wraps the `quietshrink` bash CLI and ffprobe/ffmpeg; all three here are parity/fake_quietshrink.py,
found only in temporary folders on PATH, so no installed program is run and no real home is used."""
import atexit, json, os, pathlib, shutil, subprocess, sys
from tmpdir import mkdtemp

PARITY = pathlib.Path(__file__).resolve().parent.parent
BIN = pathlib.Path(mkdtemp("fake-quietshrink-"))
atexit.register(shutil.rmtree, BIN, True)


def folder(name):
    d = BIN / name
    d.mkdir()
    return d


def wrap(path, role):
    path.write_text(f"#!{sys.executable}\nimport sys\nsys.path.insert(0, {str(PARITY)!r})\nfrom fake_quietshrink import run\nrun({role!r}, sys.argv[1:])\n")
    path.chmod(0o755)


ALL = folder("all")
for role in ("quietshrink", "ffprobe", "ffmpeg"):
    wrap(ALL / role, role)


def only(*roles):
    d = BIN / ("only-" + "-".join(roles))
    d.mkdir()
    for role in roles:
        wrap(d / role, role)
    return d


ONLY_QS = only("quietshrink")
ONLY_PROBE = only("ffprobe")
ONLY_FF = only("ffmpeg")
EMPTY = folder("empty")

# Lookup skips what is not a runnable program, as shutil.which does.
SKIP = folder("skip")
(SKIP / "quietshrink").write_text("#!/bin/sh\nexit 9\n")
(SKIP / "quietshrink").chmod(0o644)
(SKIP / "ffprobe").mkdir()
(SKIP / "ffmpeg").write_text("#!/bin/sh\nexit 9\n")
(SKIP / "ffmpeg").chmod(0o644)


def broken(name, body, mode=0o755):
    d = folder(name)
    for role in ("quietshrink", "ffprobe", "ffmpeg"):
        p = d / role
        p.write_text(body)
        p.chmod(mode)
    return d


TEXT = broken("text", "not a program\n")
EMPTY_FILE = broken("empty-file", "")
NO_INTERP = broken("no-interp", "#!/no/such/interpreter\nexit 0\n")
NOEXEC = BIN / "noexec-interp"
NOEXEC.write_text("#!/bin/sh\n")
NOEXEC.chmod(0o644)
BAD_INTERP = broken("bad-interp", f"#!{NOEXEC}\nexit 0\n")

# The artisanal wrapper that runs the Python CLI when parity.py gave it PYTHONPATH (its boot folder), else Blood.
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-quietshrink"

# Lock tests (concurrency, signals, folder checks) do not use the real /tmp lock folder; the other compress cases do. A test binary is built from a
# copy of the adapter with its internal LOCK_ROOT constant changed to a folder under BIN; production code has no
# environment variable or option for the lock root. The normal root is shared by cases that only use unique video
# paths; the signal case inspects lock files and the security case changes the lock folder, so each has its own.
LOCK_SRC = pathlib.Path(__file__).resolve().parents[2]
COMPILER_ENV = {k: os.environ[k] for k in ("BLOOD", "BLOOD_TOOLCHAIN", "BLOOD_PKG_CACHE", "BLOOD_CC", "BLOOD_STD_STORE", "PATH") if os.environ.get(k)}
LOCK_ROOTS = {"normal": BIN / "lock-root-normal", "signal": BIN / "lock-root-signal", "secure": BIN / "lock-root-security"}
LOCK_BINS = {k: BIN / f"bin-{k}" / "cli-anything-quietshrink" for k in LOCK_ROOTS}
for d in [*LOCK_ROOTS.values(), *(b.parent for b in LOCK_BINS.values())]:
    d.mkdir(mode=0o700)
BUILD_LOCK = BIN / "build_lock_test.py"
BUILD_LOCK.write_text(r"""import fcntl, json, os, pathlib, shutil, subprocess, sys
HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(__SRC__)
BASE_ENV = __CENV__
ROOTS = {"normal": HERE / "lock-root-normal", "signal": HERE / "lock-root-signal", "secure": HERE / "lock-root-security"}
OUTS = {k: HERE / f"bin-{k}" / "cli-anything-quietshrink" for k in ROOTS}
def main():
    with open(HERE / "build.lock", "a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if all(p.is_file() and os.access(p, os.X_OK) for p in OUTS.values()):
            return 0
        blood = BASE_ENV.get("BLOOD") or os.environ.get("BLOOD")
        if not blood:
            sys.stderr.write("BLOOD is not set; cannot build the lock test binary\n")
            return 1
        ws = HERE / "build-ws"; db = HERE / "build-db"; home = HERE / "build-home"
        for p in (ws, db, home):
            shutil.rmtree(p, ignore_errors=True)
        home.mkdir()
        for name in ("kit", "net", "mcp", "store", "tools", "adapters"):
            shutil.copytree(SRC / name, ws / name)
        for name in ("workspace.blood", "package.lock"):
            shutil.copy2(SRC / name, ws / name)
        main_path = ws / "adapters" / "quietshrink" / "main.blood"
        text = main_path.read_text()
        line = 'const LOCK_ROOT: str = "/tmp"'
        if text.count(line) != 1:
            sys.stderr.write("LOCK_ROOT line not found once in main.blood\n")
            return 1
        env = dict(os.environ)
        env.update(BASE_ENV)
        env["HOME"] = str(home)
        env["TMPDIR"] = str(HERE)
        env.pop("PYTHONPATH", None); env.pop("PYTHONHOME", None)
        try:
            for key in ("normal", "signal", "secure"):
                ROOTS[key].mkdir(exist_ok=True)
                os.chmod(ROOTS[key], 0o700)
                patched = text.replace(line, "const LOCK_ROOT: str = " + json.dumps(str(ROOTS[key])))
                main_path.write_text(patched)
                r = subprocess.run([blood, "--db", str(db), "build", "quietshrink.main", "-o", str(OUTS[key])], cwd=ws, env=env, capture_output=True, text=True)
                if r.returncode != 0:
                    sys.stderr.write(r.stdout + r.stderr)
                    return 1
        finally:
            for p in (ws, db, home):
                shutil.rmtree(p, ignore_errors=True)
        return 0
sys.exit(main())
""".replace("__SRC__", repr(str(LOCK_SRC))).replace("__CENV__", repr(COMPILER_ENV)))

def lock_wrapper(path, key):
    path.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-quietshrink'; from cli_anything.quietshrink.quietshrink_cli import cli; sys.exit(cli())" "$@"
else
  exec "{LOCK_BINS[key]}" "$@"
fi
""")
    path.chmod(0o755)

RUN = BIN / "run-qs"
RUN_SIGNAL = BIN / "run-qs-signal"
RUN_SECURE = BIN / "run-qs-secure"
lock_wrapper(RUN, "normal")
lock_wrapper(RUN_SIGNAL, "signal")
lock_wrapper(RUN_SECURE, "secure")
subprocess.run([sys.executable, str(BUILD_LOCK)], check=True)

CTRL_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
n = sys.argv[1]
args = [["compress", "in.mov", "--json"], ["compress", "in.mov"], ["probe", "in.mov", "--json"]][int(n) - 1]
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGHUP, signal.SIG_DFL)
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
deadline = time.time() + 5
while not Path("started").exists() and time.time() < deadline:
    time.sleep(0.02)
time.sleep(0.2)
pid = int(Path("started").read_text())
proc.send_signal(signal.SIGINT)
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
Path("started").unlink()
Path(f"result{n}.txt").write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\nalive_child={alive}\n")
"""
CTRL = CTRL_SRC.replace("__RUN__", repr(str(RUN)))


def canned(**changes):
    data = {"streams": [{"codec_name": "h264", "width": 1920, "height": 1080, "r_frame_rate": "60/1"}],
            "format": {"duration": "12.5", "bit_rate": "5000000", "size": "1024"}}
    data.update(changes)
    return json.dumps(data)


DURATIONS = ["0.005", "0.015", "2.675", "1.005", "12.345", "-0.005", "1e-3", "123456.789", "nan", "inf", "-inf", "1E2", " 7 ", "1_0"]

CASES = [
    ("help and version", [
        ("write", "x.mov", "x\n"),
        ["--help"], ["probe", "--help"], ["presets", "--help"], ["doctor", "--help"],
        ["--version"], ["--version", "compress", "x.mov"], ["--version", "--help"], ["--help", "--version"],
        ["--version", "nope"], ["--version=1"], ["--version="],
        [], ["--json"], ["-h"], ["nope"], [""], ["compress"],
        ["compress", "--help=x"], ["probe", "--help=1"], ["presets", "extra"], ["doctor", "x"],
        ["presets", "--bogus"], ["compress", "--bogus"], ["compress", "x.mov", "--quality", "nope"],
        ["compress", "x.mov", "-q"], ["compress", "x.mov", "--gop", "x"], ["compress", "x.mov", "--gop", "1.5"],
        ["compress", "x.mov", "--audio"], ["compress", "x.mov", "a", "b"], ["compress", "missing.mov"],
        ["probe"], ["probe", "missing.mov"], ["probe", "a", "b"], ["compress", ".", "--json"], ["probe", "."],
        ["presets", "--json", "extra"], ["--json", "presets"],
    ]),
    ("presets", [
        ["presets"], ["presets", "--json"], ["presets", "-h"], ["presets", "--json", "--help"], ["presets", "--", "x"],
        ["presets", "--json=true"],
    ]),
    ("compress answers", [
        ("write", "in.mov", "x\n"), ("write", "a/b.mov", "y\n"), ("write", "á/in.mov", "z\n"),
        ("write", "ñ 🗺.mov", "z\n"), ("write", "dir/in.mov", "d\n"), ("write", "-in.mov", "n\n"),
        ["compress", "in.mov"], ["compress", "in.mov", "--json"], ["compress", "in.mov", "out.mov"],
        ["compress", "in.mov", "out.mov", "--json"], ["compress", "in.mov", "-q", "tiny", "--json"],
        ["compress", "in.mov", "-q", "balanced", "-g", "12", "-a", "128k", "--replace", "--json"],
        ["compress", "in.mov", "--quality", "pristine", "--gop", "0", "--audio", "", "--json"],
        ["compress", "in.mov", "--gop", "-5", "--json"], ["compress", "in.mov", "--gop", "1_0", "--json"],
        ["compress", "./in.mov", "--json"], ["compress", "a//b.mov", "--json"], ["compress", "á//in.mov", "--json"],
        ["compress", "./ñ 🗺.mov", "out//x.mov", "--json"], ["compress", "dir/../in.mov", "--json"],
        ["compress", "in.mov", "-q", "TINY"], ["compress", "in.mov", "--json=true"],
        ["compress", "--replace", "in.mov", "--json"],
        ["compress", "in.mov", "dir"], ["compress", "in.mov", ""],
        ["compress", "in.mov", "--gop", "99999999999999999999", "--json"],
        ["compress", "in.mov", "--audio", "--json"],
        ["compress", "in.mov", "--audio", "-a", "--json"],
    ]),
    ("compress passes leading-dash paths as paths", [
        ("write", "in.mov", "i\n"), ("write", "-in.mov", "n\n"),
        ["compress", "--", "-in.mov"],
        ["compress", "--", "in.mov", "--replace"],
        ["compress", "--", "-in.mov", "--replace"],
    ]),
    ("compress answers from the bash CLI", [
        ("write", "in.mov", "x\n"),
        ("env", {"QS_OUT": "not json\n"}), ["compress", "in.mov"], ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": ""}), ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "[1, 2]"}), ["compress", "in.mov"], ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "5"}), ["compress", "in.mov"], ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "\"hola\""}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "null"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "true"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "{\"a\": true, \"b\": null, \"c\": [1, 2.5, \"ñ\\n\"], \"d\": -0.0, \"e\": 1e308, \"f\": 99999999999999999999, \"g\": \"it's \\\"q\\\"\"}"}),
        ["compress", "in.mov"], ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "{\r\n\"a\": 1,\r\"b\": 2\r\n}"}), ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "{\"ñ 🗺\": \"á\"}"}), ["compress", "in.mov"], ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "", "QS_EXIT": "1", "QS_ERR": "  ffmpeg crashed \n\n"}),
        ["compress", "in.mov"], ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "", "QS_EXIT": "2", "QS_ERR": "falla ñ 🗺\n"}), ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "", "QS_EXIT": "1", "QS_ERR": ""}), ["compress", "in.mov"], ["compress", "in.mov", "--json"],
    ]),
    ("compress cut characters and bad text", [
        ("write", "in.mov", "x\n"),
        ("env", {"QS_OUT": "caf\udcc3"}), ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "caf\udce2\udc82"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "caf\udce2(\udca1"}), ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "\udcff"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "\udcc0\udcaf"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "\udced\udca0\udc80"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "{\"a\":1}", "QS_ERR": "\udcff", "QS_EXIT": "0"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "{\"a\":1}", "QS_ERR": "caf\udcc3", "QS_EXIT": "1"}), ["compress", "in.mov", "--json"],
        ("env", {"QS_OUT": "\udcff", "QS_ERR": "\udcfe", "QS_EXIT": "0"}), ["compress", "in.mov"],
        ("env", {"QS_OUT": "{\"a\":1}", "QS_ERR": "", "QS_EXIT": "0"}), ["compress", "in.mov", "--json"],
    ]),
    ("stdin and environment bytes", [
        ("write", "in.mov", "x\n"),
        ("stdin", "hola ñ\nsegunda 🗺\n"),
        ("env", {"QS_READ_STDIN": "1"}), ["compress", "in.mov"], ["compress", "in.mov", "--json"],
        ("stdin", ""), ["compress", "in.mov", "--json"],
        ("stdin", None),
        ("env", {"QS_READ_STDIN": "", "QS_WEIRD": "caf\udce9"}),
        ["compress", "in.mov", "--json"], ["compress", "in.mov"],
    ]),
    ("probe answers", [
        ("write", "rec.mov", "x" * 1024), ("write", "a/b.mov", "y" * 100), ("write", "ñ 🗺.mov", "z" * 5),
        ("write", "dir/rec.mov", "w"),
        ["probe", "rec.mov"], ["probe", "rec.mov", "--json"], ["probe", "./rec.mov", "--json"],
        ["probe", "a//b.mov"], ["probe", "./ñ 🗺.mov", "--json"], ["probe", "dir/../rec.mov", "--json"],
        ["probe", "missing.mov"], ["probe", "missing.mov", "--json"], ["probe", "dir"],
        ["probe", "rec.mov", "x"], ["probe", "rec.mov", "--json=x"], ["probe", "--json"],
        ("env", {"QS_OUT": canned(streams=[{"codec_name": "aac", "width": 1}, {"codec_name": "hevc", "width": 320, "height": 180, "r_frame_rate": "30/1"}])}),
        ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": canned(streams=[{"codec_name": "aac"}, {"codec_name": "mp3"}])}),
        ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": canned(streams=[])}), ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": json.dumps({"format": {"duration": 7}})}), ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": json.dumps({})}), ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": canned(streams=[{"width": 10}, {"codec_name": ["aac"], "width": 20}])}),
        ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": canned(streams=[{"codec_name": "h264", "width": "1920", "height": None, "r_frame_rate": [30, "1"]}])}),
        ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": canned(streams=[{"codec_name": "h264"}, "x"])}), ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": canned(streams=[{"codec_name": "aac"}, "x"])}), ["probe", "rec.mov", "--json"],
    ] + [
        step for d in DURATIONS for step in [("env", {"QS_OUT": canned(format={"duration": d})}), ["probe", "rec.mov", "--json"]]
    ] + [
        ("env", {"QS_OUT": canned(format={"duration": "0.125"})}), ["probe", "rec.mov"],
        ("write", "mkfiles.py", "import pathlib\nfor n, k in (('s1.mov', 5243), ('s2.mov', 5242), ('s3.mov', 15729), ('s4.mov', 15728)):\n    with open(n, 'wb') as f:\n        f.truncate(k)\n"),
        ("sh", f'"{sys.executable}" mkfiles.py'),
        ("env", {"QS_OUT": canned()}), ["probe", "s1.mov", "--json"], ["probe", "s2.mov", "--json"], ["probe", "s3.mov", "--json"], ["probe", "s4.mov", "--json"],
        ("write", "rmfiles.py", "import os\nfor n in ('s1.mov', 's2.mov', 's3.mov', 's4.mov', 'mkfiles.py'):\n    os.unlink(n)\n"),
        ("sh", f'"{sys.executable}" rmfiles.py'),
        ("env", {"QS_OUT": canned(), "QS_UNLINK": "1"}), ["probe", "rec.mov"], ["probe", "./rec.mov", "--json"],
        ("env", {"QS_UNLINK": ""}), ("write", "rec.mov", "x" * 1024),
        ("env", {"QS_OUT": canned(format={"duration": "N/A"})}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(format={"duration": None})}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(format={"duration": []})}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(format=5)}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(format={})}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(streams=5)}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(streams={"a": 1})}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(streams=[1])}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": canned(streams=[None])}), ["probe", "rec.mov"],
    ]),
    ("probe errors and odd output", [
        ("write", "rec.mov", "x" * 1024),
        ("env", {"QS_OUT": "[]"}), ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": "5"}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": "\"x\""}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": "null"}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": "not json"}), ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": "", "QS_EXIT": "1", "QS_ERR": "no such file\n"}), ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": "", "QS_EXIT": "2", "QS_ERR": ""}), ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": "caf\udcc3", "QS_EXIT": "0", "QS_ERR": ""}), ["probe", "rec.mov", "--json"],
        ("env", {"QS_OUT": "{}", "QS_ERR": "caf\udce2\udc82", "QS_EXIT": "0"}), ["probe", "rec.mov"],
        ("env", {"QS_OUT": "{}", "QS_ERR": "", "QS_EXIT": "0"}),
    ]),
    ("program lookup", [
        ("write", "rec.mov", "x" * 1024),
        ("env", {"PATH": f"{SKIP}:{ALL}"}), ["compress", "rec.mov", "--json"], ["probe", "rec.mov", "--json"], ["doctor", "--json"],
        ("env", {"PATH": str(SKIP)}), ["compress", "rec.mov", "--json"], ["probe", "rec.mov", "--json"], ["doctor", "--json"],
        ("env", {"PATH": str(EMPTY)}), ["compress", "rec.mov", "--json"], ["probe", "rec.mov", "--json"], ["doctor", "--json"],
        ("env", {"PATH": ""}), ["compress", "rec.mov", "--json"], ["probe", "rec.mov", "--json"], ["doctor", "--json"],
        ("env", {"PATH": str(ONLY_QS)}), ["probe", "rec.mov", "--json"], ["doctor", "--json"],
        ("env", {"PATH": str(ONLY_FF)}), ["compress", "rec.mov", "--json"], ["probe", "rec.mov", "--json"], ["doctor", "--json"],
        ("env", {"PATH": str(ONLY_PROBE)}), ["compress", "rec.mov", "--json"], ["doctor", "--json"],
    ]),
    ("programs that can't start", [
        ("write", "in.mov", "x\n"),
        ("env", {"PATH": str(TEXT)}), ["compress", "in.mov"], ["compress", "in.mov", "--json"], ["probe", "in.mov"], ["doctor"],
        ("env", {"PATH": str(EMPTY_FILE)}), ["compress", "in.mov", "--json"], ["probe", "in.mov", "--json"],
        ("env", {"PATH": str(NO_INTERP)}), ["compress", "in.mov", "--json"], ["probe", "in.mov", "--json"],
        ("env", {"PATH": str(BAD_INTERP)}), ["compress", "in.mov", "--json"], ["probe", "in.mov", "--json"],
    ]),
    ("doctor", [
        ["doctor"], ["doctor", "--json"],
        ("env", {"QS_OUT": "V....D hevc_videotoolbox VideoToolbox\n"}), ["doctor"], ["doctor", "--json"],
        ("env", {"QS_OUT": "V....D libx264\n"}), ["doctor"], ["doctor", "--json"],
        ("env", {"QS_OUT": "", "QS_EXIT": "1", "QS_ERR": "boom\n"}), ["doctor"], ["doctor", "--json"],
        ("env", {"QS_OUT": "", "QS_EXIT": "0", "QS_ERR": ""}), ["doctor", "--json"],
        ("env", {"QS_OUT": "hevc_videotoolbox but failed\n", "QS_EXIT": "2", "QS_ERR": ""}), ["doctor", "--json"],
        ("env", {"QS_OUT": "hevc_videotoolbox \udcc3", "QS_EXIT": "0"}), ["doctor"],
        ("env", {"QS_OUT": "hevc_videotoolbox", "QS_ERR": "\udcff", "QS_EXIT": "0"}), ["doctor"],
    ]),
    ("ctrl-c aborts and kills the child", [
        ("write", "ctrl.py", CTRL), ("write", "in.mov", "x\n"),
        ("env", {"QS_OP": "sleep", "QS_MARKER": "started", "QS_SLEEP": "30", "QS_IGNORE_INT": "1"}),
        ("sh", f'"{sys.executable}" ctrl.py 1'),
        ("sh", f'"{sys.executable}" ctrl.py 2'),
        ("env", {"QS_IGNORE_INT": ""}),
        ("sh", f'"{sys.executable}" ctrl.py 3'),
    ]),
    ("--describe", [["--describe"], ["--describe", "presets"]]),
]

QS_ARGS = ["--quality", "transparent", "--gop", "600", "--audio", "96k", "--json"]
GUARD_EXISTING = r"""import os, pathlib, subprocess
BLOOD = __BLOOD__
def run(*args):
    return subprocess.run([BLOOD, *args], capture_output=True, text=True, env=dict(os.environ))
work = pathlib.Path("guard"); work.mkdir()
(work / "in.mov").write_text("in\n"); (work / "keep.mov").write_text("keep\n"); (work / "in_compressed.mov").write_text("comp\n")
(work / "in.quietshrink.mov").write_text("q\n")
abs_in = os.path.abspath("guard/in.mov"); abs_keep = os.path.abspath("guard/keep.mov")
existing = f"Error: Output file already exists: {abs_keep}. Use --overwrite to replace.\n"
def untouched(tag):
    assert (work / "in.mov").read_text() == "in\n", tag
    assert (work / "keep.mov").read_text() == "keep\n", tag
    assert (work / "in_compressed.mov").read_text() == "comp\n", tag
    assert (work / "in.quietshrink.mov").read_text() == "q\n", tag
    assert not (work / "in.mov.quietshrink_backup").exists(), tag
r = run("compress", "guard/in.mov", "guard/keep.mov")
assert r.returncode == 1 and r.stdout == "" and r.stderr == existing, (r.returncode, r.stdout, r.stderr)
untouched("given plain")
r = run("compress", "guard/in.mov", "guard/keep")
assert r.returncode == 1 and r.stderr == existing, (r.returncode, r.stderr)
untouched("given no suffix")
r = run("compress", "guard/in.mov")
assert r.returncode == 1 and r.stderr == f"Error: Output file already exists: {os.path.abspath('guard/in_compressed.mov')}. Use --overwrite to replace.\n", (r.returncode, r.stderr)
untouched("default plain")
r = run("compress", "guard/in.mov", "--json")
assert r.returncode == 1 and r.stdout == "" and r.stderr == f"Error: Output file already exists: {os.path.abspath('guard/in_compressed.mov')}. Use --overwrite to replace.\n", (r.returncode, r.stdout, r.stderr)
untouched("default json")
for extra in (("--replace",), ("--replace", "--json")):
    r = run("compress", "guard/in.mov", *extra)
    assert r.returncode == 1 and r.stdout == "" and r.stderr == f"Error: Output file already exists: {os.path.abspath('guard/in.quietshrink.mov')}. Use --overwrite to replace.\n", (extra, r.returncode, r.stdout, r.stderr)
    untouched("default replace " + " ".join(extra))
r = run("compress", "guard/in.mov", "guard/keep.mov", "--overwrite")
assert r.returncode == 0 and "--overwrite" not in r.stdout and "'guard/keep.mov']" in r.stdout, (r.returncode, r.stdout, r.stderr)
for extra in (("--replace",), ("--replace", "--json")):
    r = run("compress", "guard/in.mov", "guard/keep.mov", *extra)
    assert r.returncode == 1 and r.stdout == "" and r.stderr == existing, (extra, r.returncode, r.stdout, r.stderr)
    untouched("given replace " + " ".join(extra))
r = run("compress", "guard/in.mov", "guard/keep.mov", "--json")
assert r.returncode == 1 and r.stdout == "" and r.stderr == existing, (r.returncode, r.stdout, r.stderr)
untouched("given json")
r = run("compress", "guard/in.mov", "guard/keep.mov", "--replace", "--overwrite")
assert r.returncode == 0 and "--overwrite" not in r.stdout and "'--replace'" in r.stdout and "'guard/keep.mov']" in r.stdout, (r.returncode, r.stdout, r.stderr)
r = run("compress", "guard/in.mov", "guard/fresh.mov")
assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
""".replace("__BLOOD__", repr(str(BLOOD)))
GUARD_BACKUP = r"""import os, pathlib, subprocess
BLOOD = __BLOOD__
def run(*args):
    return subprocess.run([BLOOD, *args], capture_output=True, text=True, env=dict(os.environ))
work = pathlib.Path("guard"); work.mkdir()
(work / "in.mov").write_text("in\n"); (work / "in.mov.quietshrink_backup").write_text("orig\n"); (work / "out.mov").write_text("out\n")
abs_backup = os.path.abspath("guard/in.mov.quietshrink_backup")
backup_said = f"Error: Backup file already exists: {abs_backup}. It may be the only copy of the original; remove it first or compress without --replace.\n"
out_said = f"Error: Output file already exists: {os.path.abspath('guard/out.mov')}. Use --overwrite to replace.\n"
def untouched(tag):
    assert (work / "in.mov").read_text() == "in\n", tag
    assert (work / "in.mov.quietshrink_backup").read_text() == "orig\n", tag
    assert (work / "out.mov").read_text() == "out\n", tag
    assert not (work / "in.mov.quietshrink.mov").exists(), tag
    assert not (work / "in_compressed.mov").exists(), tag
for extra in (("--replace",), ("--replace", "--json"), ("--replace", "--overwrite"), ("--replace", "--json", "--overwrite")):
    r = run("compress", "guard/in.mov", *extra)
    assert r.returncode == 1 and r.stdout == "" and r.stderr == backup_said, (extra, r.returncode, r.stdout, r.stderr)
    untouched("default " + " ".join(extra))
for extra in (("--replace",), ("--replace", "--json")):
    r = run("compress", "guard/in.mov", "guard/out.mov", *extra)
    assert r.returncode == 1 and r.stdout == "" and r.stderr == out_said, (extra, r.returncode, r.stdout, r.stderr)
    untouched("given " + " ".join(extra))
r = run("compress", "guard/in.mov", "guard/new.mov", "--replace")
assert r.returncode == 1 and r.stdout == "" and r.stderr == backup_said, (r.returncode, r.stdout, r.stderr)
untouched("free output plain")
assert not (work / "new.mov").exists()
r = run("compress", "guard/in.mov", "guard/new.mov", "--replace", "--json")
assert r.returncode == 1 and r.stdout == "" and r.stderr == backup_said, (r.returncode, r.stdout, r.stderr)
untouched("free output json")
assert not (work / "new.mov").exists()
r = run("compress", "guard/in.mov", "guard/new.mov", "--replace", "--overwrite")
assert r.returncode == 1 and r.stdout == "" and r.stderr == backup_said, (r.returncode, r.stdout, r.stderr)
untouched("free output overwrite")
assert not (work / "new.mov").exists()
r = run("compress", "guard/in.mov")
assert r.returncode == 0 and "'guard/in.mov']" in r.stdout, (r.returncode, r.stdout, r.stderr)
assert (work / "in.mov.quietshrink_backup").read_text() == "orig\n"
""".replace("__BLOOD__", repr(str(BLOOD)))
GUARD_SAME = r"""import os, pathlib, subprocess
BLOOD = __BLOOD__
def run(*args):
    return subprocess.run([BLOOD, *args], capture_output=True, text=True, env=dict(os.environ))
work = pathlib.Path("guard"); work.mkdir()
(work / "in.mov").write_text("in\n")
os.symlink("in.mov", work / "link.mov")
os.link(work / "in.mov", work / "hard.mov")
abs_in = os.path.abspath("guard/in.mov")
for target, shown in [("guard/in.mov", abs_in), ("./guard/in.mov", abs_in), ("guard/in", abs_in), ("guard/link.mov", os.path.abspath("guard/link.mov")), ("guard/hard.mov", os.path.abspath("guard/hard.mov")), ("guard/../guard/in.mov", abs_in)]:
    r = run("compress", "guard/in.mov", target)
    assert r.returncode == 1 and r.stderr == f"Error: Output file is the same as the input file: {shown}. Choose a different output path.\n", (target, r.returncode, r.stdout, r.stderr)
for extra in (("--replace",), ("--overwrite",), ("--replace", "--overwrite")):
    r = run("compress", "guard/in.mov", "guard/in.mov", *extra)
    assert r.returncode == 1 and r.stderr == f"Error: Output file is the same as the input file: {abs_in}. Choose a different output path.\n", (extra, r.returncode, r.stderr)
assert (work / "in.mov").read_text() == "in\n" and (work / "hard.mov").read_text() == "in\n"
r = run("compress", "guard/in.mov", "guard/new.mov")
assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
""".replace("__BLOOD__", repr(str(BLOOD)))
CONCURRENT_SRC = r"""import os, pathlib, subprocess, sys, time
RUN = __RUN__
slow = pathlib.Path("slow"); slow.mkdir(exist_ok=True)
shim = slow / "quietshrink"
shim.chmod(0o755)
env = dict(os.environ); env["PATH"] = f"{slow.resolve()}:" + env["PATH"]
p1 = subprocess.Popen([RUN, "compress", "in.mov", "out.mov", "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
deadline = time.time() + 10
while not pathlib.Path("started").exists() and time.time() < deadline:
    time.sleep(0.02)
p2 = subprocess.run([RUN, "compress", "in.mov", "out.mov", "--json"], capture_output=True, text=True, env=env, timeout=30)
o1, e1 = p1.communicate(timeout=30)
pathlib.Path("started").unlink()
pathlib.Path("result.txt").write_text(f"first rc={p1.returncode} out={o1!r} err={e1!r}\nsecond rc={p2.returncode} out={p2.stdout!r} err={p2.stderr!r}\n")
"""
SHIM_SRC = "#!" + sys.executable + "\nimport time, pathlib\npathlib.Path('started').write_text('1')\ntime.sleep(2)\nprint('{\"ok\": 1}')\n"
CONCURRENT = CONCURRENT_SRC.replace("__RUN__", repr(str(RUN)))
USAGE_OVERWRITE = ("Usage: cli-anything-quietshrink compress [OPTIONS] INPUT_PATH [OUTPUT_PATH]\n"
                   "Try 'cli-anything-quietshrink compress --help' for help.\n\n"
                   "Error: No such option: --overwrite\n")

CTRL_GROUP_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGHUP, signal.SIG_DFL)
outname = sys.argv[1]
proc = subprocess.Popen([__RUN__, "compress", "in.mov", "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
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
Path("started").unlink()
Path(outname).write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\nalive_child={alive}\n")
"""
CTRL_GROUP = CTRL_GROUP_SRC.replace("__RUN__", repr(str(RUN)))

TERM_SRC = r"""import os, signal, subprocess, sys, time
from pathlib import Path
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGHUP, signal.SIG_DFL)
sig = int(sys.argv[1]); marker = sys.argv[2]; outname = sys.argv[3]; args = sys.argv[4:]
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_sigint)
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
def alive(p):
    try:
        os.kill(p, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
if alive(pid):
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
fin = time.time() + 2
while time.time() < fin and alive(pid):
    time.sleep(0.02)
left = sorted(p.name for p in Path(os.environ["TMPDIR"]).glob("cli-anything-quietshrink-*.err"))
clean_env = dict(os.environ); clean_env["QS_OP"] = ""
try:
    sweep = subprocess.run([__RUN__, "compress", "in.mov"], env=clean_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    sweep_rc = sweep.returncode
except subprocess.TimeoutExpired:
    sweep_rc = None
Path(outname).write_text(f"rc={proc.returncode}\nleft={left}\nsweep={sweep_rc}\n")
Path(marker).unlink()
"""
TERM = TERM_SRC.replace("__RUN__", repr(str(RUN)))
CASES.append(("ctrl-c aborts after stdout closes", [
    ("write", "in.mov", "x\n"), ("write", "ctrl_group.py", CTRL_GROUP),
    ("env", {"QS_OP": "close", "QS_MARKER": "started", "QS_SLEEP": "30", "QS_IGNORE_INT": "1"}),
    ("sh", f'"{sys.executable}" ctrl_group.py closed.txt'),
]))
CASES.append(("ctrl-c gives the child its 0.25 s grace", [
    ("write", "in.mov", "x\n"), ("write", "ctrl_group.py", CTRL_GROUP),
    ("env", {"QS_OP": "sleep", "QS_MARKER": "started", "QS_SLEEP": "30", "QS_IGNORE_INT": "", "QS_TRAP_INT": "1",
             "QS_SIGINT_CLEANUP": "0.1", "QS_CLEANUP_MARKER": "cleaned.txt"}),
    ("sh", f'"{sys.executable}" ctrl_group.py grace.txt'),
]))

SLOW_FAKE = '#!' + sys.executable + '\n' + r"""import json, os, pathlib, signal, subprocess, sys, time
for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    signal.signal(s, signal.SIG_IGN)
args = sys.argv[1:]
replace = False; pos = []; i = 0
while i < len(args):
    a = args[i]
    if a in ("--quality", "-q", "--gop", "-g", "--audio", "-a"):
        i += 2; continue
    if a == "--replace": replace = True; i += 1; continue
    if a in ("--json", "--verbose"): i += 1; continue
    pos.append(a); i += 1
inp = pos[0]; given = pos[1] if len(pos) > 1 else None
if replace:
    target = inp
    backup = inp + ".quietshrink_backup"
    pathlib.Path(backup).write_bytes(pathlib.Path(inp).read_bytes())
else:
    if given is not None: target = given
    elif inp.endswith(".mov"): target = inp[:-4] + "_compressed.mov"
    else: target = inp + "_compressed." + inp + ".mov"
pathlib.Path(target).write_bytes(b"")
pathlib.Path(os.environ["SLOW_PARENT"]).write_text(str(os.getpid()))
child_src = '''import os, pathlib, signal, sys, time
for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP): signal.signal(s, signal.SIG_IGN)
pathlib.Path(sys.argv[1]).write_text(str(os.getpid()))
f = open(sys.argv[2], "wb", buffering=0)
n = max(1, int(round(float(sys.argv[3]) / 0.1)))
gate = os.environ.get("SLOW_GATE")
if gate:
    end = time.time() + 10
    while not pathlib.Path(gate).exists() and time.time() < end:
        f.write(b"NEW")
        time.sleep(0.1)
else:
    for _ in range(n):
        f.write(b"NEW")
        time.sleep(0.1)
f.close()
'''
child = subprocess.Popen([sys.executable, "-c", child_src, os.environ["SLOW_CHILD"], target, os.environ.get("SLOW_SECS", "0.8")], close_fds=False)
child.wait()
if replace and pathlib.Path(backup).exists():
    pathlib.Path(backup).unlink()
print(json.dumps({"ok": 1}))
"""
FAST_FAKE = '#!' + sys.executable + '\n' + 'import json\nprint(json.dumps({"ok": 1}))\n'

SIGNAL_LOCK_SRC = r"""import json, os, pathlib, signal, subprocess, sys, time
RUN = __RUN__
SLOW = __SLOW__
FAST = __FAST__
work = pathlib.Path.cwd()

def env_for(pathdir, tag, secs="1.6"):
    env = dict(os.environ)
    env["PATH"] = str(pathdir) + ":" + env.get("PATH", "")
    env["SLOW_PARENT"] = f"p-{tag}"
    env["SLOW_CHILD"] = f"c-{tag}"
    env["SLOW_SECS"] = secs
    return env

def default_signals():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGHUP, signal.SIG_DFL)

def read_pid(name, deadline=5):
    end = time.time() + deadline
    while time.time() < end:
        p = work / name
        if p.exists():
            txt = p.read_text().strip()
            if txt:
                return int(txt)
        time.sleep(0.02)
    return None

def alive(pid):
    if pid is None:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True

def kill_pid(pid):
    if not alive(pid): return
    try: os.kill(pid, signal.SIGKILL)
    except OSError: pass

def run_matrix():
    out = {}
    for name, sig in (("int", signal.SIGINT), ("term", signal.SIGTERM), ("hup", signal.SIGHUP)):
        for target in ("pid", "group"):
            tag = f"{name}-{target}"
            inp = work / f"in-{tag}.mov"
            inp.write_text("ORIGINAL\n")
            gate = f"gate-{tag}"
            env = env_for(SLOW, tag)
            env["SLOW_GATE"] = gate
            proc = subprocess.Popen([RUN, "compress", "--replace", inp.name], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_signals)
            ppid = read_pid(f"p-{tag}")
            cpid = read_pid(f"c-{tag}")
            time.sleep(0.2)
            t0 = time.time()
            if target == "pid":
                proc.send_signal(sig)
            else:
                os.killpg(proc.pid, sig)
            timed_out = False
            try:
                so, se = proc.communicate(timeout=5)
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                try: os.killpg(proc.pid, signal.SIGKILL)
                except OSError: pass
                proc.kill()
                so, se = proc.communicate()
                rc = None
            elapsed = round(time.time() - t0, 2)
            try:
                rp = subprocess.run([RUN, "compress", "--replace", inp.name], cwd=work, env=env_for(FAST, f"retry-{tag}"), capture_output=True, text=True, timeout=5)
                retry = {"rc": rp.returncode, "out": rp.stdout, "err": rp.stderr}
            except subprocess.TimeoutExpired:
                retry = {"rc": None, "out": "", "err": "TIMEOUT"}
            pathlib.Path(gate).write_text("go")
            deadline = time.time() + 8.0
            while time.time() < deadline and (alive(ppid) or alive(cpid)):
                time.sleep(0.02)
            dead = not alive(ppid) and not alive(cpid)
            backup = work / (inp.name + ".quietshrink_backup")
            btxt = backup.read_text() if backup.exists() else None
            kill_pid(ppid); kill_pid(cpid)
            for pname in (f"p-{tag}", f"c-{tag}", gate):
                try: (work / pname).unlink()
                except OSError: pass
            out[tag] = {"rc": rc, "timed_out": timed_out, "elapsed": elapsed, "dead": dead, "stdout": so.decode("utf8", "replace"), "stderr": se.decode("utf8", "replace"), "backup": btxt, "retry": retry}
    return out

LOCKDIR = __LOCKDIR__
def lock_files():
    lockdir = pathlib.Path(LOCKDIR)
    if not lockdir.is_dir():
        return []
    return sorted(p.name for p in lockdir.iterdir() if p.name.endswith(".lock"))

def run_sigkill():
    inp = work / "kill.mov"
    inp.write_text("ORIGINAL\n")
    tag = "kill"
    gate = "gate-kill"
    env = env_for(SLOW, tag, "2.0")
    env["SLOW_GATE"] = gate
    proc = subprocess.Popen([RUN, "compress", "--replace", inp.name], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_signals)
    ppid = read_pid(f"p-{tag}"); cpid = read_pid(f"c-{tag}")
    time.sleep(0.2)
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait()
    time.sleep(0.25)
    writing = alive(ppid) and alive(cpid)
    backup = work / (inp.name + ".quietshrink_backup")
    btxt = backup.read_text() if backup.exists() else None
    retry = subprocess.run([RUN, "compress", inp.name, "--overwrite"], cwd=work, env=env_for(FAST, "retry"), capture_output=True, text=True, timeout=5)
    argued = {"rc": retry.returncode, "out": retry.stdout, "err": retry.stderr}
    pathlib.Path(gate).write_text("go")
    deadline = time.time() + 8
    while time.time() < deadline and (alive(ppid) or alive(cpid)):
        time.sleep(0.02)
    finished = not alive(ppid) and not alive(cpid)
    final = inp.read_text()
    backup_gone = not backup.exists()
    stale = lock_files()
    other = work / "other.mov"
    other.write_text("o\n")
    other_out = subprocess.run([RUN, "compress", other.name, "other_out.mov"], cwd=work, env=env_for(FAST, "other"), capture_output=True, text=True, timeout=5)
    after_other_locks = lock_files()
    after = subprocess.run([RUN, "compress", "--replace", inp.name], cwd=work, env=env_for(FAST, "after"), capture_output=True, text=True, timeout=5)
    kill_pid(ppid); kill_pid(cpid)
    for pname in ("p-kill", "c-kill", gate):
        try: (work / pname).unlink()
        except OSError: pass
    return {"wrapper_rc": proc.returncode, "writing": writing, "backup_during": btxt, "retry": argued, "finished": finished, "final": final, "backup_gone": backup_gone, "stale": stale, "other_rc": other_out.returncode, "after_other_locks": after_other_locks, "after_rc": after.returncode, "lock_files": lock_files()}

matrix = run_matrix()
matrix_locks = lock_files()
result = {"matrix": matrix, "matrix_locks": matrix_locks, "sigkill": run_sigkill()}
pathlib.Path("result.txt").write_text(json.dumps(result, sort_keys=True))
"""
SLOW = folder("slow")
(SLOW / "quietshrink").write_text(SLOW_FAKE)
(SLOW / "quietshrink").chmod(0o755)
FAST = folder("fast")
(FAST / "quietshrink").write_text(FAST_FAKE)
(FAST / "quietshrink").chmod(0o755)
SIGNAL_LOCKDIR = LOCK_ROOTS["signal"] / f".cli-anything-quietshrink-locks-{os.geteuid()}"
SIGNAL_LOCK = SIGNAL_LOCK_SRC.replace("__RUN__", repr(str(RUN_SIGNAL))).replace("__SLOW__", repr(str(SLOW))).replace("__FAST__", repr(str(FAST))).replace("__LOCKDIR__", repr(str(SIGNAL_LOCKDIR)))
CASES.append(("child group signals and lock lifetime", [
    ("write", "signal_lock.py", SIGNAL_LOCK),
    ("sh", f'"{sys.executable}" signal_lock.py'),
]))

LOCK_DIR_SRC = r"""import json, os, pathlib, shutil, signal, stat, subprocess, sys, time
RUN = __RUN__
FAST = __FAST__
SLOW = __SLOW__
ROOT = pathlib.Path(__ROOT__)
work = pathlib.Path.cwd()
lockdir = ROOT / f".cli-anything-quietshrink-locks-{os.geteuid()}"
outside = work / "outside"

def env_for(pathdir=FAST, tag="x", secs="0.8"):
    env = dict(os.environ)
    env["PATH"] = str(pathdir) + ":" + env.get("PATH", "")
    env["SLOW_PARENT"] = f"p-{tag}"
    env["SLOW_CHILD"] = f"c-{tag}"
    env["SLOW_SECS"] = secs
    return env

def reset_root():
    try: os.chmod(ROOT, 0o700)
    except OSError: pass
    if lockdir.is_symlink() or lockdir.is_file():
        lockdir.unlink()
    elif lockdir.exists():
        try: os.chmod(lockdir, 0o700)
        except OSError: pass
        for p in lockdir.iterdir():
            if p.is_symlink() or p.is_file():
                p.unlink()
            elif p.is_dir():
                shutil.rmtree(p)
        lockdir.rmdir()
    if outside.exists() and not outside.is_symlink():
        shutil.rmtree(outside)
    elif outside.is_symlink():
        outside.unlink()

def run_case(tag, setup, do_reset=True):
    if do_reset:
        reset_root()
    setup()
    inp = work / f"{tag}.mov"
    outp = work / f"{tag}_out.mov"
    inp.write_text("x\n")
    t0 = time.time()
    try:
        p = subprocess.run([RUN, "compress", inp.name, outp.name], cwd=work, env=env_for(), capture_output=True, text=True, timeout=4)
        rc, out, err, timed = p.returncode, p.stdout, p.stderr, False
    except subprocess.TimeoutExpired:
        rc, out, err, timed = None, "", "TIMEOUT", True
    elapsed = round(time.time() - t0, 2)
    res = {"rc": rc, "out": out, "err": err, "timed": timed, "elapsed": elapsed, "out_exists": outp.exists()}
    if tag == "symlink":
        res["target_entries"] = sorted(x.name for x in outside.iterdir()) if outside.exists() else None
    if tag == "filepath":
        res["file_content"] = lockdir.read_text() if lockdir.is_file() else None
    return res

def nothing():
    pass

def wrong_mode(mode):
    def f():
        lockdir.mkdir()
        os.chmod(lockdir, mode)
    return f

def symlink_dir():
    outside.mkdir()
    os.chmod(outside, 0o700)
    os.symlink(str(outside), str(lockdir))

def file_dir():
    lockdir.write_text("keep\n")

def root_readonly():
    os.chmod(ROOT, 0o555)

def held_mutex():
    import fcntl
    lockdir.mkdir()
    os.chmod(lockdir, 0o700)
    fd = os.open(str(lockdir), os.O_RDONLY)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return fd

def alive(pid):
    if pid is None:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True

def read_pid(name, deadline=5):
    end = time.time() + deadline
    while time.time() < end:
        p = work / name
        if p.exists() and p.read_text().strip():
            return int(p.read_text().strip())
        time.sleep(0.02)
    return None

def bad_lock_file():
    reset_root()
    inp = work / "badlock.mov"
    inp.write_text("x\n")
    out1 = work / "badlock_out1.mov"
    out2 = work / "badlock_out2.mov"
    proc = subprocess.Popen([RUN, "compress", inp.name, out1.name], cwd=work, env=env_for(SLOW, "bad", "2"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
    ppid = read_pid("p-bad"); cpid = read_pid("c-bad")
    found = []
    end = time.time() + 2
    while time.time() < end:
        if lockdir.is_dir():
            found = sorted(p for p in lockdir.iterdir() if p.name.endswith(".lock"))
            if found: break
        time.sleep(0.02)
    for f in found:
        os.chmod(f, 0o666)
    try:
        p = subprocess.run([RUN, "compress", inp.name, out2.name], cwd=work, env=env_for(), capture_output=True, text=True, timeout=4)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = None, "", "TIMEOUT"
    for pid in (ppid, cpid):
        if alive(pid):
            try: os.kill(pid, signal.SIGKILL)
            except OSError: pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError: pass
    try: proc.wait(timeout=3)
    except Exception: proc.kill()
    return {"rc": rc, "out": out, "err": err, "found": len(found), "out2_exists": out2.exists()}

reset_root()
res = {"root": str(ROOT), "euid": os.geteuid()}
res["normal"] = run_case("normal", nothing)
res["normal"]["dir_exists"] = lockdir.is_dir() and not lockdir.is_symlink()
res["normal"]["dir_mode"] = stat.S_IMODE(lockdir.lstat().st_mode) if lockdir.exists() else None
res["normal"]["dir_uid"] = lockdir.lstat().st_uid if lockdir.exists() else None
res["normal"]["entries"] = sorted(p.name for p in lockdir.iterdir()) if lockdir.exists() else None
res["mode755"] = run_case("mode755", wrong_mode(0o755))
res["mode555"] = run_case("mode555", wrong_mode(0o555))
res["symlink"] = run_case("symlink", symlink_dir)
res["filepath"] = run_case("filepath", file_dir)
res["create_denied"] = run_case("create_denied", root_readonly)
reset_root()
holder = held_mutex()
res["mutex_busy"] = run_case("mutexbusy", nothing, False)
os.close(holder)
res["bad_lock"] = bad_lock_file()
reset_root()
pathlib.Path("result.txt").write_text(json.dumps(res, sort_keys=True))
"""
LOCK_DIR = LOCK_DIR_SRC.replace("__RUN__", repr(str(RUN_SECURE))).replace("__FAST__", repr(str(FAST))).replace("__SLOW__", repr(str(SLOW))).replace("__ROOT__", repr(str(LOCK_ROOTS["secure"])))
CASES.append(("compress lock folder security", [
    ("write", "lock_dir.py", LOCK_DIR),
    ("sh", f'"{sys.executable}" lock_dir.py'),
]))

SYMLINK_KEY_SRC = r"""import json, os, pathlib, signal, subprocess, sys, time
RUN = __RUN__
SLOW = __SLOW__
FAST = __FAST__
work = pathlib.Path.cwd()

def env_for(pathdir, tag):
    env = dict(os.environ)
    env["PATH"] = str(pathdir) + ":" + env.get("PATH", "")
    env["SLOW_PARENT"] = f"p-{tag}"
    env["SLOW_CHILD"] = f"c-{tag}"
    env["SLOW_SECS"] = "2"
    return env

def read_pid(name, deadline=5):
    end = time.time() + deadline
    while time.time() < end:
        p = work / name
        if p.exists() and p.read_text().strip():
            return int(p.read_text().strip())
        time.sleep(0.02)
    return None

def alive(pid):
    if pid is None:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True

(work / "sub" / "deep").mkdir(parents=True)
os.symlink("sub/deep", str(work / "lnk"))
(work / "a.mov").write_text("A\n")
(work / "c.mov").write_text("C\n")
proc = subprocess.Popen([RUN, "compress", "a.mov", "lnk/../o.mov"], cwd=work, env=env_for(SLOW, "sym"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
ppid = read_pid("p-sym"); cpid = read_pid("c-sym")
try:
    p = subprocess.run([RUN, "compress", "c.mov", "sub/o.mov"], cwd=work, env=env_for(FAST, "fast"), capture_output=True, text=True, timeout=4)
    second = {"rc": p.returncode, "out": p.stdout, "err": p.stderr}
except subprocess.TimeoutExpired:
    second = {"rc": None, "out": "", "err": "TIMEOUT"}
for pid in (ppid, cpid):
    if alive(pid):
        try: os.kill(pid, signal.SIGKILL)
        except OSError: pass
try: os.killpg(proc.pid, signal.SIGKILL)
except OSError: pass
try: proc.wait(timeout=3)
except Exception: proc.kill()
pathlib.Path("result.txt").write_text(json.dumps({"second": second}))
"""
SYMLINK_KEY = SYMLINK_KEY_SRC.replace("__RUN__", repr(str(RUN))).replace("__SLOW__", repr(str(SLOW))).replace("__FAST__", repr(str(FAST)))
CASES.append(("two compress runs through a link and dot-dot", [
    ("write", "symlink_key.py", SYMLINK_KEY),
    ("sh", f'"{sys.executable}" symlink_key.py'),
]))
CASES.append(("terminate and hangup leave no stderr temp file", [
    ("write", "in.mov", "x\n"), ("write", "term.py", TERM),
    ("env", {"QS_OP": "sleep", "QS_MARKER": "started-term", "QS_SLEEP": "30", "QS_IGNORE_INT": "1", "QS_TRAP_INT": ""}),
    ("sh", f'"{sys.executable}" term.py 15 started-term term.txt compress in.mov --json'),
    ("env", {"QS_MARKER": "started-hup"}),
    ("sh", f'"{sys.executable}" term.py 1 started-hup hup.txt probe in.mov --json'),
    ("env", {"QS_MARKER": "started-doc"}),
    ("sh", f'"{sys.executable}" term.py 15 started-doc doc.txt doctor --json'),
]))
CASES.append(("probe skips a broken ffprobe first on PATH", [
    ("write", "rec.mov", "x" * 1024),
    ("env", {"QS_OUT": canned()}),
    ("env", {"PATH": f"{EMPTY_FILE}:{ALL}"}), ["probe", "rec.mov", "--json"],
    ("env", {"PATH": f"{TEXT}:{ALL}"}), ["probe", "rec.mov"], ["probe", "rec.mov", "--json"],
    ("env", {"PATH": f"{NO_INTERP}:{ONLY_PROBE}"}), ["probe", "rec.mov", "--json"],
    ("env", {"PATH": f"{BAD_INTERP}:{ALL}"}), ["probe", "rec.mov", "--json"],
    ("env", {"PATH": f"{TEXT}"}), ["probe", "rec.mov", "--json"],
]))

CASES.append(("compress refuses an existing output", [
    ("write", "in.mov", "x\n"), ("write", "keep.mov", "k\n"), ("write", "in_compressed.mov", "c\n"),
    ("write", "in.quietshrink.mov", "q\n"),
    ("write", "dir/in.mov", "d\n"), ("write", "dir/in_compressed.mov", "e\n"),
    ["compress", "in.mov", "keep.mov"],
    ["compress", "in.mov", "keep.mov", "--json"],
    ["compress", "in.mov", "keep"],
    ["compress", "in.mov", "keep.mov", "--replace"],
    ["compress", "in.mov", "keep.mov", "--replace", "--json"],
    ["compress", "in.mov"],
    ["compress", "in.mov", "--replace"],
    ["compress", "in.mov", "--replace", "--json"],
    ["compress", "in.mov", "keep.mov", "--overwrite"],
    ["compress", "in.mov", "new.mov"],
    ["compress", "in.mov", "new"],
    ["compress", "dir/in.mov"],
    ["compress", "in.mov", "--overwrite"],
    ("write", "guard_existing.py", GUARD_EXISTING),
    ("sh", f'"{sys.executable}" guard_existing.py'),
]))

CASES.append(("compress refuses an existing backup when --replace would use it", [
    ("write", "in.mov", "x\n"), ("write", "in.mov.quietshrink_backup", "orig\n"),
    ("write", "dir/in.mov", "d\n"), ("write", "dir/in.mov.quietshrink_backup", "old\n"),
    ["compress", "in.mov", "--replace"],
    ["compress", "in.mov", "--replace", "--json"],
    ["compress", "in.mov", "--replace", "--overwrite"],
    ["compress", "in.mov"],
    ["compress", "dir/in.mov", "--replace"],
    ["compress", "in.mov", "new.mov", "--replace"],
    ("write", "guard_backup.py", GUARD_BACKUP),
    ("sh", f'"{sys.executable}" guard_backup.py'),
]))

CASES.append(("compress refuses to write over its input", [
    ("write", "in.mov", "x\n"), ("write", "dir/other", "o\n"),
    ("write", "links.py", "import os\nos.symlink('in.mov', 'link.mov')\nos.link('in.mov', 'hard.mov')\n"),
    ("sh", f'"{sys.executable}" links.py'),
    ["compress", "in.mov", "in.mov"],
    ["compress", "in.mov", "./in.mov"],
    ["compress", "in.mov", "in"],
    ["compress", "in.mov", "link.mov"],
    ["compress", "in.mov", "hard.mov"],
    ["compress", "in.mov", "{WORK}/in.mov"],
    ["compress", "in.mov", "dir/../in.mov"],
    ["compress", "in.mov", "in.mov", "--replace"],
    ["compress", "in.mov", "in.mov", "--overwrite"],
    ["compress", "in.mov", "in.mov", "--replace", "--overwrite"],
    ["compress", "in.mov", "new.mov"],
    ["compress", "./in.mov", "new2.mov"],
    ["compress", "in.mov", "in.mov", "--json"],
    ("write", "guard_same.py", GUARD_SAME),
    ("sh", f'"{sys.executable}" guard_same.py'),
]))

CASES.append(("two compress runs on the same input", [
    ("write", "in.mov", "x\n"),
    ("write", "slow/quietshrink", SHIM_SRC),
    ("write", "slow/report.py", "pass\n"),
    ("write", "concurrent.py", CONCURRENT),
    ("sh", f'"{sys.executable}" concurrent.py'),
]))


WRITER_SRC = "#!" + sys.executable + "\n" + r"""import os, pathlib, sys, time
args = sys.argv[1:]
replace = False; pos = []; i = 0
while i < len(args):
    a = args[i]
    if a in ("--quality", "-q", "--gop", "-g", "--audio", "-a"):
        i += 2; continue
    if a == "--replace": replace = True; i += 1; continue
    if a in ("--json", "--verbose"): i += 1; continue
    pos.append(a); i += 1
inp = pos[0]; out = pos[1] if len(pos) > 1 else None
if out is None:
    if replace:
        out = (inp[:-4] if inp.endswith(".mov") else inp) + ".quietshrink.mov"
    elif "." in inp:
        base, ext = inp.rsplit(".", 1); out = base + "_compressed." + ext
    else:
        out = inp + "_compressed." + inp
if not (out.endswith(".mov") or out.endswith(".mp4")): out += ".mov"
data = pathlib.Path(inp).read_bytes()
marker = os.environ.get("WRITER_MARKER")
if marker: pathlib.Path(marker).write_text(str(os.getpid()))
time.sleep(float(os.environ.get("WRITER_SLEEP", "0.8")))
payload = b"compressed:" + data
p = pathlib.Path(out)
with open(p, "wb") as f:
    f.write(payload[:5]); f.flush(); time.sleep(0.02); f.write(payload[5:]); f.flush()
if replace:
    backup = pathlib.Path(inp + ".quietshrink_backup")
    try:
        pathlib.Path(inp).rename(backup)
        p.rename(inp)
        backup.unlink()
    except OSError:
        pass
print('{"ok": 1}')
"""
TWO_RUNS_SRC = r"""import json, os, pathlib, subprocess, sys, time
RUN = __RUN__
SCENARIOS = {
    "given_plain": (["compress", "a.mov", "out.mov"], ["compress", "c.mov", "out.mov"]),
    "given_replace": (["compress", "a.mov", "tmp.mov", "--replace"], ["compress", "c.mov", "tmp.mov", "--replace"]),
    "default_plain": (["compress", "x.mov"], ["compress", "x"]),
    "default_replace": (["compress", "x.mov", "--replace"], ["compress", "x", "--replace"]),
    "chain": (["compress", "a.mov", "b.mov"], ["compress", "b.mov", "c.mov"]),
    "symlink": (["compress", "in.mov", "out1.mov"], ["compress", "link.mov", "out2.mov"]),
}
if sys.argv[1] == "tilde":
    a1 = ["compress", "a.mov", "~/o.mov"]
    a2 = ["compress", "c.mov", os.path.join(os.getcwd(), "~", "o.mov")]
else:
    a1, a2 = SCENARIOS[sys.argv[1]]
slow = pathlib.Path("slow"); (slow / "quietshrink").chmod(0o755)
env = dict(os.environ); env["PATH"] = f"{slow.resolve()}:" + env["PATH"]
env["WRITER_MARKER"] = "started"; env["WRITER_SLEEP"] = "0.8"
p1 = subprocess.Popen([RUN, *a1], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
deadline = time.time() + 10
while not pathlib.Path("started").exists() and time.time() < deadline:
    time.sleep(0.02)
if sys.argv[1] == "chain":
    pathlib.Path("b.mov").write_text("origB\n")
try:
    p2 = subprocess.run([RUN, *a2], capture_output=True, text=True, env=env, timeout=30)
    second = {"rc": p2.returncode, "out": p2.stdout, "err": p2.stderr}
except subprocess.TimeoutExpired:
    second = {"rc": None, "out": "", "err": "timeout"}
o1, e1 = p1.communicate(timeout=30)
try: pathlib.Path("started").unlink()
except OSError: pass
pathlib.Path("result.txt").write_text(json.dumps({"first": {"rc": p1.returncode, "out": o1, "err": e1}, "second": second}, sort_keys=True))
""".replace("__RUN__", repr(str(RUN)))

for name, files, first_arg in [
    ("given_plain", {"a.mov": "origA\n", "c.mov": "origC\n"}, "a.mov"),
    ("given_replace", {"a.mov": "origA\n", "c.mov": "origC\n"}, "a.mov"),
    ("default_plain", {"x.mov": "origXmov\n", "x": "origX\n"}, "x.mov"),
    ("default_replace", {"x.mov": "origXmov\n", "x": "origX\n"}, "x.mov"),
]:
    steps = [("write", k, v) for k, v in files.items()]
    steps += [("write", "slow/quietshrink", WRITER_SRC), ("write", "two_runs.py", TWO_RUNS_SRC), ("sh", f'"{sys.executable}" two_runs.py {name}')]
    CASES.append(("two compress runs: " + name.replace("_", " "), steps))
CASES.append(("two compress runs: tilde is a folder, not home", [
    ("write", "a.mov", "orig\n"), ("write", "c.mov", "orig\n"), ("write", "~/.keep", ""),
    ("write", "slow/quietshrink", WRITER_SRC), ("write", "two_runs.py", TWO_RUNS_SRC),
    ("sh", f'"{sys.executable}" two_runs.py tilde'),
]))
CASES.append(("two compress runs: output of one is input of the other", [
    ("write", "a.mov", "origA\n"),
    ("write", "slow/quietshrink", WRITER_SRC), ("write", "two_runs.py", TWO_RUNS_SRC),
    ("sh", f'"{sys.executable}" two_runs.py chain'),
]))
CASES.append(("two compress runs: same input through a link", [
    ("write", "in.mov", "origIn\n"),
    ("write", "link.py", "import os\nos.symlink('in.mov', 'link.mov')\n"),
    ("sh", f'"{sys.executable}" link.py'),
    ("write", "slow/quietshrink", WRITER_SRC), ("write", "two_runs.py", TWO_RUNS_SRC),
    ("sh", f'"{sys.executable}" two_runs.py symlink'),
]))

FIFO_SRC = r"""import os, pathlib, subprocess, sys
RUN = __RUN__
os.mkfifo("pipe.mov")
try:
    p = subprocess.run([RUN, "compress", "pipe.mov", "out.mov"], capture_output=True, text=True, timeout=5, env=dict(os.environ))
    res = f"rc={p.returncode}\nout={p.stdout!r}\nerr={p.stderr!r}\n"
except subprocess.TimeoutExpired:
    res = "timeout\n"
pathlib.Path("result.txt").write_text(res)
""".replace("__RUN__", repr(str(RUN)))
CASES.append(("compress input that is a fifo does not block", [
    ("write", "fifo.py", FIFO_SRC),
    ("sh", f'"{sys.executable}" fifo.py'),
]))

CASES.append(("compress works without HOME or a writable HOME", [
    ("write", "in.mov", "x\n"),
    ("env", {"HOME": ""}),
    ["compress", "in.mov", "out.mov", "--json"],
    ("sh", f'"{sys.executable}" -c "import os; os.mkdir(\'rohome\'); os.chmod(\'rohome\', 0o555)"'),
    ("env", {"HOME": "rohome"}),
    ["compress", "in.mov", "ro_out.mov", "--json"],
]))
ENV_OK_SRC = r"""import json, os, pathlib, subprocess
RUN = __RUN__
work = pathlib.Path.cwd()
(work / "in.mov").write_text("x\n")
(work / "rohome").mkdir(); os.chmod(work / "rohome", 0o555)
(work / "rotmp").mkdir(); os.chmod(work / "rotmp", 0o555)

def run(tag, changes):
    env = dict(os.environ)
    for k, v in changes.items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    p = subprocess.run([RUN, "compress", "in.mov", f"out-{tag}.mov", "--json"], cwd=work, env=env, capture_output=True, text=True, timeout=20)
    return {"rc": p.returncode, "out": p.stdout, "err": p.stderr}

res = {}
res["absent"] = run("absent", {"HOME": None, "TMPDIR": None})
res["relative"] = run("relative", {"HOME": "relhome", "TMPDIR": "reltmp"})
res["missing"] = run("missing", {"HOME": str(work / "no-home"), "TMPDIR": str(work / "no-tmp")})
res["readonly"] = run("readonly", {"HOME": str(work / "rohome"), "TMPDIR": str(work / "rotmp")})
for d in (work / "rohome", work / "rotmp"):
    os.chmod(d, 0o755)
pathlib.Path("result.txt").write_text(json.dumps(res, sort_keys=True))
""".replace("__RUN__", repr(str(RUN)))
CASES.append(("compress works with unusable HOME and TMPDIR", [
    ("write", "env_ok.py", ENV_OK_SRC),
    ("sh", f'"{sys.executable}" env_ok.py'),
]))

LOCK_ENV_SRC = r"""import json, os, pathlib, subprocess, sys, time
RUN = __RUN__
work = pathlib.Path.cwd()
slow = work / "slow"
(slow / "quietshrink").chmod(0o755)


def base_env(marker, home=None, unset_home=False, tmpdir=None):
    env = dict(os.environ)
    env["PATH"] = str(slow.resolve()) + ":" + env.get("PATH", "")
    env["WRITER_MARKER"] = str(marker)
    env["WRITER_SLEEP"] = "0.5"
    if unset_home:
        env.pop("HOME", None)
    elif home is not None:
        env["HOME"] = str(home)
    if tmpdir is not None:
        env["TMPDIR"] = str(tmpdir)
    return env


def pair(tag, inp, out, cwd1, cwd2, env1, env2):
    marker = work / f"started-{tag}"
    env1["WRITER_MARKER"] = str(marker)
    env2["WRITER_MARKER"] = str(marker)
    args1 = [RUN, "compress", str(inp), str(out)]
    p1 = subprocess.Popen(args1, cwd=cwd1, env=env1, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.time() + 10
    while not marker.exists() and time.time() < deadline:
        time.sleep(0.02)
    try:
        p2 = subprocess.run([RUN, "compress", str(inp), str(out)], cwd=cwd2, env=env2, capture_output=True, text=True, timeout=20)
        second = {"rc": p2.returncode, "out": p2.stdout, "err": p2.stderr}
    except subprocess.TimeoutExpired:
        second = {"rc": None, "out": "", "err": "TIMEOUT"}
    o1, e1 = p1.communicate(timeout=20)
    try: marker.unlink()
    except OSError: pass
    inp_abs = pathlib.Path(inp) if pathlib.Path(inp).is_absolute() else pathlib.Path(cwd1) / inp
    out_abs = pathlib.Path(out) if pathlib.Path(out).is_absolute() else pathlib.Path(cwd1) / out
    return {"first": {"rc": p1.returncode, "out": o1, "err": e1}, "second": second,
            "input_after": inp_abs.read_text() if inp_abs.exists() else None,
            "out_after": out_abs.read_text() if out_abs.exists() else None}


res = {}
for tag in ("home_vs_none", "none_vs_home", "two_homes", "two_tmpdirs"):
    d = work / tag
    d.mkdir()
    inp = d / "v.mov"; inp.write_text("ORIGINAL\n")
    out = d / "out.mov"
    home_a = d / "home-a"; home_a.mkdir()
    home_b = d / "home-b"; home_b.mkdir()
    tmp_a = d / "tmp-a"; tmp_a.mkdir()
    tmp_b = d / "tmp-b"; tmp_b.mkdir()
    if tag == "home_vs_none":
        e1 = base_env(None, home=home_a); e2 = base_env(None, unset_home=True)
    elif tag == "none_vs_home":
        e1 = base_env(None, unset_home=True); e2 = base_env(None, home=home_a)
    elif tag == "two_homes":
        e1 = base_env(None, home=home_a); e2 = base_env(None, home=home_b)
    else:
        e1 = base_env(None, home=home_a, tmpdir=tmp_a); e2 = base_env(None, home=home_a, tmpdir=tmp_b)
    res[tag] = pair(tag, "v.mov", "out.mov", d, d, e1, e2)

shared = work / "shared"; shared.mkdir()
one = work / "cwda"; one.mkdir()
two = work / "cwdb"; two.mkdir()
inp = shared / "v.mov"; inp.write_text("ORIGINAL\n")
out = shared / "out.mov"
e1 = base_env(None, home=shared); e2 = base_env(None, home=shared)
res["two_cwds"] = pair("two_cwds", inp, out, one, two, e1, e2)
pathlib.Path("result.txt").write_text(json.dumps(res, sort_keys=True))
""".replace("__RUN__", repr(str(RUN)))
CASES.append(("two compress runs ignore HOME, TMPDIR and working folder", [
    ("write", "slow/quietshrink", WRITER_SRC),
    ("write", "lock_env.py", LOCK_ENV_SRC),
    ("sh", f'"{sys.executable}" lock_env.py'),
]))

RETRY_FAKE_SRC = "#!" + sys.executable + "\n" + r"""import os, pathlib, signal, subprocess, sys, time
for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    signal.signal(s, signal.SIG_IGN)
args = sys.argv[1:]
replace = False; pos = []; i = 0
while i < len(args):
    a = args[i]
    if a in ("--quality", "-q", "--gop", "-g", "--audio", "-a"):
        i += 2; continue
    if a == "--replace":
        replace = True; i += 1; continue
    if a in ("--json", "--verbose"):
        i += 1; continue
    pos.append(a); i += 1
inp = pos[0]; given = pos[1] if len(pos) > 1 else None
if replace:
    out = (inp[:-4] if inp.endswith(".mov") else inp) + ".quietshrink.mov"
else:
    if given is not None: out = given
    elif inp.endswith(".mov"): out = inp[:-4] + "_compressed.mov"
    else: out = inp + "_compressed." + inp + ".mov"
if not (out.endswith(".mov") or out.endswith(".mp4")): out += ".mov"
pathlib.Path(os.environ["SLOW_PARENT"]).write_text(str(os.getpid()))
child_src = '''import os, pathlib, signal, sys, time
for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    signal.signal(s, signal.SIG_IGN)
out = sys.argv[1]; marker = sys.argv[2]; gate = sys.argv[3]
f = open(out, "wb", buffering=0)
f.write(b"PARTIAL\\n")
pathlib.Path(marker).write_text(str(os.getpid()))
end = time.time() + 10
while not pathlib.Path(gate).exists() and time.time() < end:
    time.sleep(0.05)
f.write(b"NEW\\n")
f.close()
'''
child = subprocess.Popen([sys.executable, "-c", child_src, out, os.environ["SLOW_CHILD"], os.environ["SLOW_GATE"]], close_fds=False)
child.wait()
if replace:
    backup = inp + ".quietshrink_backup"
    pathlib.Path(inp).rename(backup)
    pathlib.Path(out).rename(inp)
    pathlib.Path(backup).unlink()
print('{"ok": 1}')
"""
CTRL_RETRY_SRC = r"""import json, os, pathlib, signal, subprocess, sys, time
RUN = __RUN__
work = pathlib.Path.cwd()
(work / "slow" / "quietshrink").chmod(0o755)
inp = work / "v.mov"
inp.write_text("ORIGINAL\n")
gate = work / "gate"
env = dict(os.environ)
env["PATH"] = str((work / "slow").resolve()) + ":" + env.get("PATH", "")
env["SLOW_PARENT"] = str(work / "parent.pid")
env["SLOW_CHILD"] = str(work / "child.pid")
env["SLOW_GATE"] = str(gate)

def default_signals():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGHUP, signal.SIG_DFL)

def alive(pid):
    if pid is None: return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True

def read_pid(path, deadline=5):
    end = time.time() + deadline
    while time.time() < end:
        if path.exists() and path.read_text().strip():
            return int(path.read_text().strip())
        time.sleep(0.02)
    return None

proc = subprocess.Popen([RUN, "compress", "--replace", "v.mov"], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=default_signals)
ppid = read_pid(work / "parent.pid")
cpid = read_pid(work / "child.pid")
time.sleep(0.2)
proc.send_signal(signal.SIGINT)
try:
    so, se = proc.communicate(timeout=5)
    aborted = {"rc": proc.returncode, "out": so.decode("utf8", "replace"), "err": se.decode("utf8", "replace")}
except subprocess.TimeoutExpired:
    try: os.killpg(proc.pid, signal.SIGKILL)
    except OSError: pass
    so, se = proc.communicate()
    aborted = {"rc": None, "out": so.decode("utf8", "replace"), "err": "TIMEOUT"}
child_alive = alive(cpid)
retry_env = dict(env)
retry_env.pop("HOME", None)
rproc = subprocess.Popen([RUN, "compress", "--replace", "--overwrite", "v.mov"], cwd=work, env=retry_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True)
try:
    ro, re_ = rproc.communicate(timeout=3)
    retry = {"rc": rproc.returncode, "out": ro.decode("utf8", "replace"), "err": re_.decode("utf8", "replace")}
except subprocess.TimeoutExpired:
    try: os.killpg(rproc.pid, signal.SIGKILL)
    except OSError: pass
    rproc.kill(); rproc.communicate()
    retry = {"rc": None, "out": "", "err": "TIMEOUT"}
original_during = inp.read_text() if inp.exists() else None
gate.write_text("go")
deadline = time.time() + 5
while time.time() < deadline and (alive(ppid) or alive(cpid)):
    time.sleep(0.02)
for pid in (ppid, cpid):
    if alive(pid):
        try: os.kill(pid, signal.SIGKILL)
        except OSError: pass
dead = not alive(ppid) and not alive(cpid)
original_after = inp.read_text() if inp.exists() else None
temp = work / "v.quietshrink.mov"
temp_after = temp.read_text() if temp.exists() else None
for name in ("parent.pid", "child.pid", "gate"):
    try: (work / name).unlink()
    except OSError: pass
pathlib.Path("result.txt").write_text(json.dumps({"aborted": aborted, "retry": retry, "child_alive": child_alive, "dead_after_gate": dead, "original_during": original_during, "original_after": original_after, "temp_after": temp_after}, sort_keys=True))
""".replace("__RUN__", repr(str(RUN)))
CASES.append(("ctrl-c retry without HOME is refused", [
    ("write", "slow/quietshrink", RETRY_FAKE_SRC),
    ("write", "ctrl_retry.py", CTRL_RETRY_SRC),
    ("sh", f'"{sys.executable}" ctrl_retry.py'),
]))
CASES.append(("compress refuses an output that resolves to the backup", [
    ("write", "in.mov", "orig\n"),
    ("write", "mk.py", "import os\nos.symlink('in.mov.quietshrink_backup', 'out.mov')\n"),
    ("sh", f'"{sys.executable}" mk.py'),
    ["compress", "in.mov", "out.mov", "--replace", "--overwrite"],
]))
CASES.append(("compress refuses a broken link as output", [
    ("write", "in.mov", "in\n"),
    ("write", "mk.py", "import os, pathlib\npathlib.Path('sub').mkdir()\nos.symlink('t.mov', 'sub/o.mov')\n"),
    ("sh", f'"{sys.executable}" mk.py'),
    ["compress", "in.mov", "sub/o.mov", "--replace"],
    ["compress", "in.mov", "sub/o.mov"],
]))

CASES.append(("compress help lists --overwrite", [
    ["compress", "--help"],
]))

PTY_SRC = r"""import os, pathlib, pty, select, signal, subprocess, sys, time
RUN = __RUN__
master, slave = pty.openpty()
def setup():
    os.setsid()
    os.login_tty(slave)
proc = subprocess.Popen([RUN, "compress", "in.mov", "--json"], stdin=slave, stdout=slave, stderr=slave, env=dict(os.environ), preexec_fn=setup, close_fds=True)
os.close(slave)
out = b""
timed_out = False
deadline = time.time() + 3
while True:
    r, _, _ = select.select([master], [], [], 0.05)
    if r:
        try: chunk = os.read(master, 4096)
        except OSError: chunk = b""
        if chunk: out += chunk
    if proc.poll() is not None:
        while True:
            r, _, _ = select.select([master], [], [], 0.02)
            if not r: break
            try: chunk = os.read(master, 4096)
            except OSError: break
            if not chunk: break
            out += chunk
        break
    if time.time() >= deadline:
        timed_out = True
        try: os.killpg(proc.pid, signal.SIGKILL)
        except OSError: pass
        break
if timed_out:
    proc.wait()
marker = pathlib.Path("child.pid")
pid = None
if marker.exists():
    try: pid = int(marker.read_text().strip())
    except ValueError: pid = None
if pid:
    try: os.kill(pid, 0)
    except OSError: pid = None
if pid:
    try: os.kill(pid, signal.SIGKILL)
    except OSError: pass
os.close(master)
if marker.exists():
    marker.unlink()
pathlib.Path("result.txt").write_text(f"rc={proc.returncode}\ntimed_out={timed_out}\nout={out!r}\n")
""".replace("__RUN__", repr(str(RUN)))
CASES.append(("compress leading-dash default output follows the script path", [
    ("write", "-screen", "orig\n"),
    ("write", "_compressed./-screen.mov", "PRECIOUS\n"),
    ["compress", "--", "-screen"],
]))
CASES.append(("compress touches the terminal in a pty", [
    ("write", "in.mov", "x\n"), ("write", "pty_run.py", PTY_SRC),
    ("env", {"QS_TTY": "1", "QS_TTY_MARKER": "child.pid"}),
    ("sh", f'"{sys.executable}" pty_run.py'),
]))

IGNORE_SLOW_FAKE = '#!' + sys.executable + '\n' + r"""import json, os, pathlib, sys, time
args = sys.argv[1:]
pos = []; i = 0
while i < len(args):
    a = args[i]
    if a in ("--quality", "-q", "--gop", "-g", "--audio", "-a"):
        i += 2; continue
    if a in ("--replace", "--json", "--verbose"):
        i += 1; continue
    pos.append(a); i += 1
inp = pos[0]; target = pos[1]
pathlib.Path(os.environ["IGNORE_MARKER"]).write_text(str(os.getpid()))
time.sleep(float(os.environ.get("IGNORE_SLEEP", "0.5")))
data = pathlib.Path(inp).read_bytes()
pathlib.Path(target).write_bytes(b"compressed:" + data)
print(json.dumps({"ok": 1}))
"""
SLOW_IGNORE = folder("ignore-slow")
(SLOW_IGNORE / "quietshrink").write_text(IGNORE_SLOW_FAKE)
(SLOW_IGNORE / "quietshrink").chmod(0o755)
IGNORE_SIG_SRC = r"""import os, pathlib, signal, subprocess, sys, time
RUN = __RUN__
sig = int(sys.argv[1]); marker = sys.argv[2]; result = sys.argv[3]; args = sys.argv[4:]
def ignore():
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, signal.SIG_DFL)
    signal.signal(sig, signal.SIG_IGN)
proc = subprocess.Popen([RUN, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=dict(os.environ), preexec_fn=ignore, start_new_session=True)
deadline = time.time() + 5
while not pathlib.Path(marker).exists() and time.time() < deadline:
    time.sleep(0.02)
time.sleep(0.2)
os.kill(proc.pid, sig)
timed = False
try:
    so, se = proc.communicate(timeout=5)
    rc = proc.returncode
except subprocess.TimeoutExpired:
    timed = True
    try: os.killpg(proc.pid, signal.SIGKILL)
    except OSError: pass
    so, se = proc.communicate()
    rc = None
outfile = pathlib.Path("out.mov")
content = outfile.read_text() if outfile.exists() else None
for name in (marker,):
    p = pathlib.Path(name)
    if p.exists(): p.unlink()
pathlib.Path(result).write_text(f"rc={rc}\ntimed={timed}\nout={so!r}\nerr={se!r}\nfile={content!r}\n")
""".replace("__RUN__", repr(str(RUN)))
IGNORE_ENV = {"PATH": f"{SLOW_IGNORE}:{ALL}", "IGNORE_MARKER": "started", "IGNORE_SLEEP": "0.5"}
CASES.append(("sighup ignored by nohup lets compress finish", [
    ("write", "in.mov", "orig\n"), ("write", "ignore_sig.py", IGNORE_SIG_SRC),
    ("env", IGNORE_ENV),
    ("sh", f'"{sys.executable}" ignore_sig.py 1 started result.txt compress in.mov out.mov'),
]))
CASES.append(("sigint ignored in the background lets compress finish", [
    ("write", "in.mov", "orig\n"), ("write", "ignore_sig.py", IGNORE_SIG_SRC),
    ("env", IGNORE_ENV),
    ("sh", f'"{sys.executable}" ignore_sig.py 2 started result.txt compress in.mov out.mov'),
]))

PATH = str(ALL)
ENV = {}
MASKS = []


def answers_describe(python, blood):
    """Blood answers --describe with its own description; Python has no such option."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2 or pf != bf:
        return False
    (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) = pl[0], bl[0]
    if pargs != ["--describe"] or bargs != ["--describe"] or pcode != 2 or pout != "" or "No such option: --describe" not in perr:
        return False
    if bcode != 0 or berr != "":
        return False
    try:
        answer = json.loads(bout)
    except ValueError:
        return False
    if answer.get("mechanism") != "--describe" or answer.get("distribution") != "cli-anything-quietshrink":
        return False
    if [c.get("path") for c in answer.get("commands", [])] != ["compress", "doctor", "presets", "probe"]:
        return False
    (pargs2, pcode2, pout2, perr2), (bargs2, bcode2, bout2, berr2) = pl[1], bl[1]
    return pargs2 == bargs2 == ["--describe", "presets"] and pcode2 == bcode2 == 2 and pout2 == bout2 == "" and perr2 == berr2


def fake_plain(args):
    return (0, f"argv: {args!r}\n", "")

def fake_json(args):
    return (0, json.dumps({"argv": args}, indent=2, ensure_ascii=False) + "\n", "")

def usage_overwrite():
    return (2, "", USAGE_OVERWRITE)

def existing_output(path):
    return (1, "", f"Error: Output file already exists: <WORK>/{path}. Use --overwrite to replace.\n")

def existing_backup(path):
    return (1, "", f"Error: Backup file already exists: <WORK>/{path}. It may be the only copy of the original; remove it first or compress without --replace.\n")

def same_input(path):
    return (1, "", f"Error: Output file is the same as the input file: <WORK>/{path}. Choose a different output path.\n")

def refuses_existing(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 13 or len(bl) != 13 or pf != bf or any(p[0] != b[0] for p, b in zip(pl, bl)): return False
    py = [p[1:] for p in pl]; bb = [b[1:] for b in bl]
    return py[0] == fake_plain(QS_ARGS + ["in.mov", "keep.mov"]) and bb[0] == existing_output("keep.mov") \
        and py[1] == fake_json(QS_ARGS + ["in.mov", "keep.mov"]) and bb[1] == existing_output("keep.mov") \
        and py[2] == fake_plain(QS_ARGS + ["in.mov", "keep"]) and bb[2] == existing_output("keep.mov") \
        and py[3] == fake_plain(QS_ARGS + ["--replace", "in.mov", "keep.mov"]) and bb[3] == existing_output("keep.mov") \
        and py[4] == fake_json(QS_ARGS + ["--replace", "in.mov", "keep.mov"]) and bb[4] == existing_output("keep.mov") \
        and py[5] == fake_plain(QS_ARGS + ["in.mov"]) and bb[5] == existing_output("in_compressed.mov") \
        and py[6] == fake_plain(QS_ARGS + ["--replace", "in.mov"]) and bb[6] == existing_output("in.quietshrink.mov") \
        and py[7] == fake_json(QS_ARGS + ["--replace", "in.mov"]) and bb[7] == existing_output("in.quietshrink.mov") \
        and py[8] == usage_overwrite() and bb[8] == fake_plain(QS_ARGS + ["in.mov", "keep.mov"]) \
        and py[9] == bb[9] == fake_plain(QS_ARGS + ["in.mov", "new.mov"]) \
        and py[10] == bb[10] == fake_plain(QS_ARGS + ["in.mov", "new"]) \
        and py[11] == fake_plain(QS_ARGS + ["dir/in.mov"]) and bb[11] == existing_output("dir/in_compressed.mov") \
        and py[12] == usage_overwrite() and bb[12] == fake_plain(QS_ARGS + ["in.mov"])

def refuses_backup(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 6 or len(bl) != 6 or pf != bf or any(p[0] != b[0] for p, b in zip(pl, bl)): return False
    py = [p[1:] for p in pl]; bb = [b[1:] for b in bl]
    return py[0] == fake_plain(QS_ARGS + ["--replace", "in.mov"]) and bb[0] == existing_backup("in.mov.quietshrink_backup") \
        and py[1] == fake_json(QS_ARGS + ["--replace", "in.mov"]) and bb[1] == existing_backup("in.mov.quietshrink_backup") \
        and py[2] == usage_overwrite() and bb[2] == existing_backup("in.mov.quietshrink_backup") \
        and py[3] == bb[3] == fake_plain(QS_ARGS + ["in.mov"]) \
        and py[4] == fake_plain(QS_ARGS + ["--replace", "dir/in.mov"]) and bb[4] == existing_backup("dir/in.mov.quietshrink_backup") \
        and py[5] == fake_plain(QS_ARGS + ["--replace", "in.mov", "new.mov"]) and bb[5] == existing_backup("in.mov.quietshrink_backup")

def two_runs(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if pf.keys() != bf.keys(): return False
    p = pf.get("<WORK>/result.txt", "").splitlines()
    b = bf.get("<WORK>/result.txt", "").splitlines()
    ok = 'out=\'{\\n  "ok": 1\\n}\\n\' err=\'\''
    return len(p) == 2 and len(b) == 2 and p[0] == "first rc=0 " + ok and b[0] == "first rc=0 " + ok \
        and p[1] == "second rc=0 " + ok \
        and b[1] == "second rc=1 out='' err='Error: Another compress is running on the input file: <WORK>/in.mov. Wait for it to finish and try again.\\n'"

def refuses_input(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 13 or len(bl) != 13 or pf != bf or any(p[0] != b[0] for p, b in zip(pl, bl)): return False
    py = [p[1:] for p in pl]; bb = [b[1:] for b in bl]
    return py[0] == fake_plain(QS_ARGS + ["in.mov", "in.mov"]) and bb[0] == same_input("in.mov") \
        and py[1] == fake_plain(QS_ARGS + ["in.mov", "in.mov"]) and bb[1] == same_input("in.mov") \
        and py[2] == fake_plain(QS_ARGS + ["in.mov", "in"]) and bb[2] == same_input("in.mov") \
        and py[3] == fake_plain(QS_ARGS + ["in.mov", "link.mov"]) and bb[3] == same_input("link.mov") \
        and py[4] == fake_plain(QS_ARGS + ["in.mov", "hard.mov"]) and bb[4] == same_input("hard.mov") \
        and py[5] == fake_plain(QS_ARGS + ["in.mov", "<WORK>/in.mov"]) and bb[5] == same_input("in.mov") \
        and py[6] == fake_plain(QS_ARGS + ["in.mov", "dir/../in.mov"]) and bb[6] == same_input("in.mov") \
        and py[7] == fake_plain(QS_ARGS + ["--replace", "in.mov", "in.mov"]) and bb[7] == same_input("in.mov") \
        and py[8] == usage_overwrite() and bb[8] == same_input("in.mov") \
        and py[9] == usage_overwrite() and bb[9] == same_input("in.mov") \
        and py[10] == bb[10] == fake_plain(QS_ARGS + ["in.mov", "new.mov"]) \
        and py[11] == bb[11] == fake_plain(QS_ARGS + ["in.mov", "new2.mov"]) \
        and py[12] == fake_json(QS_ARGS + ["in.mov", "in.mov"]) and bb[12] == same_input("in.mov")

def result_of(files):
    try:
        return json.loads(files.get("<WORK>/result.txt") or "{}")
    except ValueError:
        return {}

def second_refused(role, expected):
    def check(python, blood):
        (pl, pf), (bl, bf) = python, blood
        pr, br = result_of(pf), result_of(bf)
        if not ("first" in pr and "second" in pr and "first" in br and "second" in br):
            return False
        if not (pr["first"]["rc"] == 0 and pr["second"]["rc"] == 0):
            return False
        if br["first"] != {"rc": 0, "out": "ok: 1\n", "err": ""}:
            return False
        b2 = br["second"]
        if not (b2["rc"] == 1 and b2["out"] == ""
                and b2["err"].startswith("Error: Another compress is running on the ")
                and b2["err"].endswith(". Wait for it to finish and try again.\n")):
            return False
        if f" on the {role} file: " not in b2["err"]:
            return False
        for key, val in expected.items():
            if val is None:
                if key in bf:
                    return False
            elif bf.get(key) != val:
                return False
        return not any(".lock" in k for k in bf)
    return check

def two_runs_given_plain(python, blood):
    return second_refused("output", {"<WORK>/a.mov": "origA\n", "<WORK>/c.mov": "origC\n", "<WORK>/out.mov": "compressed:origA\n"})(python, blood)

def two_runs_given_replace(python, blood):
    return second_refused("output", {"<WORK>/a.mov": "compressed:origA\n", "<WORK>/c.mov": "origC\n", "<WORK>/tmp.mov": None, "<WORK>/a.mov.quietshrink_backup": None, "<WORK>/c.mov.quietshrink_backup": None})(python, blood)

def two_runs_default_replace(python, blood):
    return second_refused("output", {"<WORK>/x.mov": "compressed:origXmov\n", "<WORK>/x": "origX\n", "<WORK>/x.quietshrink.mov": None, "<WORK>/x.mov.quietshrink_backup": None})(python, blood)

def two_runs_chain(python, blood):
    return second_refused("input", {"<WORK>/a.mov": "origA\n", "<WORK>/b.mov": "compressed:origA\n", "<WORK>/c.mov": None})(python, blood)

def two_runs_symlink(python, blood):
    return second_refused("input", {"<WORK>/in.mov": "origIn\n", "<WORK>/out1.mov": "compressed:origIn\n", "<WORK>/out2.mov": None})(python, blood)

def two_runs_tilde(python, blood):
    return second_refused("output", {"<WORK>/a.mov": "orig\n", "<WORK>/c.mov": "orig\n", "<WORK>/~/o.mov": "compressed:orig\n"})(python, blood)


def signal_lock_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf.get("<WORK>/result.txt") or "{}")
        br = json.loads(bf.get("<WORK>/result.txt") or "{}")
    except ValueError:
        return False
    keys = sorted(["int-pid", "int-group", "term-pid", "term-group", "hup-pid", "hup-group"])
    pm = pr.get("matrix") or {}
    if sorted(pm) != keys:
        return False
    for name, rc, err in (("int", 1, "\nAborted!\n"), ("term", -15, ""), ("hup", -1, "")):
        for target in ("pid", "group"):
            r = pm[f"{name}-{target}"]
            if r.get("timed_out") or r.get("rc") != rc or not r.get("dead") or r.get("stdout") != "" or r.get("stderr") != err or r.get("elapsed", 99) > 5:
                return False
            retry = r.get("retry") or {}
            if retry.get("rc") != 0 or retry.get("out") != "ok: 1\n" or retry.get("err") != "":
                return False
    ps = pr.get("sigkill") or {}
    if ps.get("wrapper_rc") != -9 or not ps.get("writing") or ps.get("backup_during") != "ORIGINAL\n":
        return False
    if (ps.get("retry") or {}).get("rc") != 2:
        return False
    final = ps.get("final") or ""
    if not ps.get("finished") or final == "" or final.count("NEW") * 3 != len(final) or not ps.get("backup_gone") or ps.get("after_rc") != 0:
        return False
    if ps.get("other_rc") != 0 or ps.get("stale") != [] or ps.get("after_other_locks") != [] or ps.get("lock_files") != [] or pr.get("matrix_locks") != []:
        return False
    matrix = br.get("matrix") or {}
    if sorted(matrix) != keys:
        return False
    for name, rc, err, backup in (("int", 1, "\nAborted!\n", "ORIGINAL\n"), ("term", -15, "", None), ("hup", -1, "", None)):
        for target in ("pid", "group"):
            r = matrix[f"{name}-{target}"]
            if r.get("timed_out") or r.get("rc") != rc or not r.get("dead") or r.get("stdout") != "" or r.get("stderr") != err or r.get("backup") != backup or r.get("elapsed", 99) > 5:
                return False
            retry = r.get("retry") or {}
            rerr = retry.get("err", "")
            if retry.get("rc") != 1 or retry.get("out") != "" or not rerr.startswith("Error: Another compress is running on the input file: ") or not rerr.endswith(" Wait for it to finish and try again.\n"):
                return False
    s = br.get("sigkill") or {}
    retry = s.get("retry") or {}
    if s.get("wrapper_rc") != -9 or not s.get("writing") or s.get("backup_during") != "ORIGINAL\n":
        return False
    if retry.get("rc") != 1 or retry.get("out") != "":
        return False
    err = retry.get("err", "")
    if not (err.startswith("Error: Another compress is running on the ") and " on the input file: " in err and err.endswith(". Wait for it to finish and try again.\n")):
        return False
    final = s.get("final") or ""
    if not s.get("finished") or final == "" or final.count("NEW") * 3 != len(final) or not s.get("backup_gone") or s.get("after_rc") != 0:
        return False
    if len(s.get("stale") or []) != 3 or s.get("other_rc") != 0 or s.get("after_other_locks") != [] or s.get("lock_files") != [] or len(br.get("matrix_locks") or []) != 3:
        return False
    return True


def lock_dir_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf.get("<WORK>/result.txt") or "{}")
        br = json.loads(bf.get("<WORK>/result.txt") or "{}")
    except ValueError:
        return False
    ok = {"rc": 0, "out": "ok: 1\n", "err": "", "timed": False, "out_exists": False}
    pn = pr.get("normal") or {}
    if any(pn.get(k) != v for k, v in ok.items()) or pn.get("dir_exists"):
        return False
    for tag in ("mode755", "mode555", "symlink", "filepath", "create_denied", "mutex_busy"):
        r = pr.get(tag) or {}
        if any(r.get(k) != v for k, v in ok.items()):
            return False
        if tag == "symlink" and r.get("target_entries") != []:
            return False
        if tag == "filepath" and r.get("file_content") != "keep\n":
            return False
    pb = pr.get("bad_lock") or {}
    if pb.get("rc") != 0 or pb.get("out") != "ok: 1\n" or pb.get("err") != "" or pb.get("found") != 0 or pb.get("out2_exists"):
        return False
    lockdir = str(LOCK_ROOTS["secure"] / f".cli-anything-quietshrink-locks-{os.geteuid()}")
    n = br.get("normal") or {}
    if n.get("rc") != 0 or n.get("out") != "ok: 1\n" or n.get("err") != "" or n.get("timed") or n.get("out_exists"):
        return False
    if not n.get("dir_exists") or n.get("dir_mode") != 0o700 or n.get("dir_uid") != br.get("euid") or n.get("entries") != []:
        return False
    folder_msg = f"Error: Lock folder cannot be used: {lockdir}. It must be a folder you own with mode 0700, not a link; remove it or fix its ownership and mode.\n"
    for tag in ("mode755", "mode555", "symlink", "filepath"):
        r = br.get(tag) or {}
        if r.get("rc") != 1 or r.get("err") != folder_msg or r.get("out") != "" or r.get("out_exists") or r.get("timed"):
            return False
        if tag == "symlink" and r.get("target_entries") != []:
            return False
        if tag == "filepath" and r.get("file_content") != "keep\n":
            return False
    denied = br.get("create_denied") or {}
    denied_msg = f"Error: Cannot keep compress locks in {lockdir}: cannot create the lock folder (Permission denied). It must be a folder you own with mode 0700, not a link; create it as your user with mode 0700 or remove the entry.\n"
    if denied.get("rc") != 1 or denied.get("err") != denied_msg or denied.get("out") != "" or denied.get("out_exists") or denied.get("timed"):
        return False
    m = br.get("mutex_busy") or {}
    if m.get("rc") != 1 or m.get("timed") or m.get("elapsed", 9) > 2 or m.get("err") != f"Error: Lock folder is busy: {lockdir}. Try again.\n" or m.get("out_exists"):
        return False
    b = br.get("bad_lock") or {}
    err = b.get("err", "")
    prefix = f"Error: Lock file cannot be used: {lockdir}/"
    suffix = ".lock. It must be a regular file you own with mode 0600, not a link.\n"
    if b.get("found") != 3 or b.get("rc") != 1 or b.get("out") != "" or b.get("out2_exists"):
        return False
    if not (err.startswith(prefix) and err.endswith(suffix)) or len(err) != len(prefix) + 64 + len(suffix):
        return False
    return True

def symlink_key_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf.get("<WORK>/result.txt") or "{}")
        br = json.loads(bf.get("<WORK>/result.txt") or "{}")
    except ValueError:
        return False
    ps = pr.get("second") or {}
    if ps.get("rc") != 0 or ps.get("out") != "ok: 1\n" or ps.get("err") != "":
        return False
    s = br.get("second") or {}
    err = s.get("err", "")
    return s.get("rc") == 1 and s.get("out") == "" and err == "Error: Another compress is running on the output file: <WORK>/sub/o.mov. Wait for it to finish and try again.\n"

def lock_env_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf.get("<WORK>/result.txt") or "{}")
        br = json.loads(bf.get("<WORK>/result.txt") or "{}")
    except ValueError:
        return False
    tags = ["home_vs_none", "none_vs_home", "two_homes", "two_tmpdirs", "two_cwds"]
    paths = {t: f"<WORK>/{t}/v.mov" for t in tags[:4]}
    paths["two_cwds"] = "<WORK>/shared/v.mov"
    for tag in tags:
        p = pr.get(tag) or {}
        if p.get("first") != {"rc": 0, "out": "ok: 1\n", "err": ""}:
            return False
        if p.get("second") != {"rc": 0, "out": "ok: 1\n", "err": ""}:
            return False
        if p.get("input_after") != "ORIGINAL\n" or p.get("out_after") != "compressed:ORIGINAL\n":
            return False
        b = br.get(tag) or {}
        if b.get("first") != {"rc": 0, "out": "ok: 1\n", "err": ""}:
            return False
        want = {"rc": 1, "out": "", "err": f"Error: Another compress is running on the input file: {paths[tag]}. Wait for it to finish and try again.\n"}
        if b.get("second") != want:
            return False
        if b.get("input_after") != "ORIGINAL\n" or b.get("out_after") != "compressed:ORIGINAL\n":
            return False
    return True

def ctrl_retry_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    try:
        pr = json.loads(pf.get("<WORK>/result.txt") or "{}")
        br = json.loads(bf.get("<WORK>/result.txt") or "{}")
    except ValueError:
        return False
    if (pr.get("aborted") or {}) != {"rc": 1, "out": "", "err": "\nAborted!\n"}:
        return False
    prt = pr.get("retry") or {}
    if prt.get("rc") != 2 or prt.get("out") != "" or "No such option: --overwrite" not in prt.get("err", ""):
        return False
    if not pr.get("child_alive") or not pr.get("dead_after_gate") or pr.get("original_during") != "ORIGINAL\n" or pr.get("original_after") != "ORIGINAL\n" or pr.get("temp_after") != "PARTIAL\nNEW\n":
        return False
    if (br.get("aborted") or {}) != {"rc": 1, "out": "", "err": "\nAborted!\n"}:
        return False
    brt = br.get("retry") or {}
    want = {"rc": 1, "out": "", "err": "Error: Another compress is running on the input file: <WORK>/v.mov. Wait for it to finish and try again.\n"}
    if brt != want:
        return False
    if not br.get("child_alive") or not br.get("dead_after_gate") or br.get("original_during") != "ORIGINAL\n" or br.get("original_after") != "ORIGINAL\n" or br.get("temp_after") != "PARTIAL\nNEW\n":
        return False
    return True

def leading_dash_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 3 or len(bl) != 3 or pf != bf:
        return False
    py = [p[1:] for p in pl]; bb = [b[1:] for b in bl]
    return py[0] == fake_plain(QS_ARGS + ["-in.mov"]) and bb[0] == fake_plain(QS_ARGS + ["./-in.mov"]) \
        and py[1] == fake_plain(QS_ARGS + ["in.mov", "--replace"]) and bb[1] == fake_plain(QS_ARGS + ["in.mov", "./--replace"]) \
        and py[2] == fake_plain(QS_ARGS + ["-in.mov", "--replace"]) and bb[2] == fake_plain(QS_ARGS + ["./-in.mov", "./--replace"])

def leading_dash_output_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf or pl[0][0] != bl[0][0]:
        return False
    py = [p[1:] for p in pl]; bb = [b[1:] for b in bl]
    return py[0] == fake_plain(QS_ARGS + ["-screen"]) and bb[0] == existing_output("_compressed./-screen.mov") \
        and bf.get("<WORK>/-screen") == "orig\n" and bf.get("<WORK>/_compressed./-screen.mov") == "PRECIOUS\n"

def backup_output_ok(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf or pl[0][0] != bl[0][0]:
        return False
    py = [p[1:] for p in pl]; bb = [b[1:] for b in bl]
    same_backup = (1, "", "Error: Output file is the same as the backup file: <WORK>/out.mov. Choose a different output path.\n")
    return py[0] == usage_overwrite() and bb[0] == same_backup \
        and bf.get("<WORK>/in.mov") == "orig\n" and bf.get("<WORK>/out.mov") == "-> in.mov.quietshrink_backup" \
        and "<WORK>/in.mov.quietshrink_backup" not in bf

def refuses_broken_link(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2 or any(p[0] != b[0] for p, b in zip(pl, bl)):
        return False
    py = [p[1:] for p in pl]; bb = [b[1:] for b in bl]
    return py[0] == fake_plain(QS_ARGS + ["--replace", "in.mov", "sub/o.mov"]) and bb[0] == existing_output("sub/o.mov") \
        and py[1] == fake_plain(QS_ARGS + ["in.mov", "sub/o.mov"]) and bb[1] == existing_output("sub/o.mov") \
        and pf == bf and bf.get("<WORK>/in.mov") == "in\n" and bf.get("<WORK>/sub/o.mov") == "-> t.mov"

def compress_help_overwrite(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    line = "  --json                          JSON output\n"
    add = "  --overwrite                     Overwrite an existing output file\n"
    if pa != ba or pa != ["compress", "--help"] or pc != bc or pc != 0 or pe != be or pe != "":
        return False
    if po.count(line) != 1:
        return False
    return bo == po.replace(line, add + line)

ACCEPTED = {
    "--describe": ("Blood answers --describe with its own description; Python has no such option", answers_describe),
    "compress refuses an existing output": ("Blood refuses an existing output unless --overwrite is given, also with --replace", refuses_existing),
    "compress refuses an existing backup when --replace would use it": ("Blood refuses --replace when <input>.quietshrink_backup exists", refuses_backup),
    "compress refuses to write over its input": ("Blood refuses an output that is the input file itself", refuses_input),
    "two compress runs on the same input": ("Blood refuses a second compress on the same input while one is running", two_runs),
    "compress help lists --overwrite": ("Blood lists its own --overwrite option in compress --help", compress_help_overwrite),
    "two compress runs: given plain": ("Blood locks the output path and refuses the second run", two_runs_given_plain),
    "two compress runs: given replace": ("Blood locks the output path and refuses the second run", two_runs_given_replace),
    "two compress runs: default replace": ("Blood locks the default output path and refuses the second run", two_runs_default_replace),
    "two compress runs: output of one is input of the other": ("Blood locks the shared path and refuses the second run", two_runs_chain),
    "two compress runs: same input through a link": ("Blood locks the resolved input path and refuses the second run", two_runs_symlink),
    "two compress runs: tilde is a folder, not home": ("Blood does not expand ~ when keying locks", two_runs_tilde),
    "compress refuses a broken link as output": ("Blood refuses a broken link at the output path", refuses_broken_link),
    "compress refuses an output that resolves to the backup": ("Blood refuses an output that resolves to <input>.quietshrink_backup", backup_output_ok),
    "compress passes leading-dash paths as paths": ("Blood passes a leading-dash input or output to the script as ./-path, not as an option", leading_dash_ok),
    "compress leading-dash default output follows the script path": ("Blood computes the default output from the ./-path the script receives and guards it", leading_dash_output_ok),
    "child group signals and lock lifetime": ("Blood keeps compress locks held by the script and its children, refuses a second compress while they hold them, and sweeps stale lock files once they exit", signal_lock_ok),
    "compress lock folder security": ("Blood keeps compress locks in one private folder per user under /tmp and checks its owner, mode and links", lock_dir_ok),
    "two compress runs through a link and dot-dot": ("Blood keys locks by the path the kernel resolves, not its text", symlink_key_ok),
    "two compress runs ignore HOME, TMPDIR and working folder": ("Blood locks the same fixed folder per user regardless of HOME, TMPDIR or working folder and refuses the second run", lock_env_ok),
    "ctrl-c retry without HOME is refused": ("Blood refuses a retry while a child still holds the compress locks even without HOME", ctrl_retry_ok),
}

IO = {
    "plain": ["presets"],
    "json": ["presets", "--json"],
    "bad": ["presets", "extra"],
}
