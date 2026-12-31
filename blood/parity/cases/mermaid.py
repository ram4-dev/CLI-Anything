"""Mermaid Live Editor harness against the stand-in renderer `parity/fake_mermaid.py`."""
from _server import start
from tmpdir import mkdtemp
import atexit, base64, json, pathlib, re, shutil, sys, zlib
PORT = start("fake_mermaid.py")
URL = f"http://127.0.0.1:{PORT}"
RENDER = URL
LIVE = f"{URL}/live"
ENV = {"MERMAID_RENDERER_URL": RENDER, "MERMAID_LIVE_URL": LIVE}

BIN = pathlib.Path(mkdtemp("fake-mermaid-"))
atexit.register(shutil.rmtree, BIN)
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-mermaid"
RUN = BIN / "run-mermaid"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-mermaid'; from cli_anything.mermaid.mermaid_cli import main; main()" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)
CTRL_SRC = r"""import os, signal, subprocess, sys, time, urllib.request
from pathlib import Path
def default_sigint(): signal.signal(signal.SIGINT, signal.SIG_DFL)
def ignore_sigint(): signal.signal(signal.SIGINT, signal.SIG_IGN)
mode, outname = sys.argv[1], sys.argv[2]
proc = subprocess.Popen([__RUN__, "--project", "d.json", "export", "render", "o.svg"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=ignore_sigint if mode == "ignore" else default_sigint)
deadline = time.time() + 5
busy = False
while time.time() < deadline:
    try:
        if urllib.request.urlopen(__BASE__ + "/busy", timeout=0.2).read() == b"1":
            busy = True
            break
    except Exception: pass
    time.sleep(0.02)
time.sleep(0.05)
if busy:
    os.killpg(proc.pid, signal.SIGINT)
try:
    out, err = proc.communicate(timeout=8)
except subprocess.TimeoutExpired:
    os.killpg(proc.pid, signal.SIGKILL)
    out, err = proc.communicate()
    err += b"<TIMEOUT>"
fin = time.time() + 5
while time.time() < fin:
    try:
        if urllib.request.urlopen(__BASE__ + "/busy", timeout=0.2).read() == b"0":
            break
    except Exception: pass
    time.sleep(0.05)
Path(outname).write_text(f"busy={busy}\nrc={proc.returncode}\nout={out!r}\nerr={err!r}\n")
"""
FIFO_SRC = r"""import os, subprocess, sys
run = sys.argv[1]
fifo = "fifo.svg"
try: os.unlink(fifo)
except FileNotFoundError: pass
os.mkfifo(fifo)
try:
    p = subprocess.run([run, "--json", "--project", "d.json", "export", "render", fifo, "--overwrite"], capture_output=True, timeout=2)
    result = "rc=%d\n" % p.returncode
except subprocess.TimeoutExpired:
    result = "timed out\n"
with open("fifo-result.txt", "w") as fh: fh.write(result)
os.unlink(fifo)
"""

FIFO_READER_SRC = r"""import os, signal, subprocess, sys, threading
signal.alarm(8)
run = sys.argv[1]
fifo = "fifo.svg"
try: os.unlink(fifo)
except FileNotFoundError: pass
os.mkfifo(fifo)
got = []
def reader():
    with open(fifo, "rb") as fh:
        got.append(fh.read())
t = threading.Thread(target=reader, daemon=True)
t.start()
try:
    p = subprocess.run([run, "--json", "--project", "d.json", "export", "render", fifo, "--overwrite"], capture_output=True, timeout=5)
    result = "rc=%d\n" % p.returncode
except subprocess.TimeoutExpired:
    result = "timed out\n"
t.join(timeout=3)
with open("fifo-received.bin", "wb") as fh:
    fh.write(got[0] if got else b"<nothing>")
with open("fifo-reader.txt", "w") as fh:
    fh.write(result)
os.unlink(fifo)
"""

FIFO_FAIL_SRC = r"""import subprocess, sys
try:
    p = subprocess.run([sys.executable, "fifo-reader-fail.py", "./fail-run"], capture_output=True, timeout=12)
except subprocess.TimeoutExpired:
    raise SystemExit("fifo reader script hung")
if p.returncode != 0:
    raise SystemExit("fifo reader script exited %d: %r" % (p.returncode, p.stderr))
"""

UMASK_SRC = r"""import os, subprocess, sys, pathlib
run = sys.argv[1]
lines = []
for mask in (0o000, 0o002, 0o022, 0o077):
    os.umask(mask)
    name = "m%03o.svg" % mask
    p = subprocess.run([run, "--json", "--project", "d.json", "export", "render", name], capture_output=True, timeout=10)
    lines.append("umask=%03o rc=%d mode=%03o" % (mask, p.returncode, os.stat(name).st_mode & 0o777))
os.umask(0o002)
try: os.unlink("broken.svg")
except FileNotFoundError: pass
os.symlink("missing.svg", "broken.svg")
p = subprocess.run([run, "--json", "--project", "d.json", "export", "render", "broken.svg"], capture_output=True, timeout=10)
lines.append("broken rc=%d mode=%03o" % (p.returncode, os.stat("missing.svg").st_mode & 0o777))
with open("pre.svg", "w") as fh: fh.write("old")
os.chmod("pre.svg", 0o640)
os.umask(0o077)
p = subprocess.run([run, "--json", "--project", "d.json", "export", "render", "pre.svg", "--overwrite"], capture_output=True, timeout=10)
lines.append("existing rc=%d mode=%03o" % (p.returncode, os.stat("pre.svg").st_mode & 0o777))
pathlib.Path("modes.txt").write_text("\n".join(lines) + "\n")
"""

STEP_TAGS = {"write", "env", "sh", "stdin", "call"}
def _check_steps(cases):
    """Every case step is a list of string arguments or a tagged tuple, never loose text or nested list."""
    for title, steps in cases:
        if not isinstance(title, str) or not isinstance(steps, list):
            raise ValueError(f"case entry must be (title, steps): {title!r}")
        for i, step in enumerate(steps):
            if isinstance(step, list):
                if not all(isinstance(x, str) for x in step):
                    raise ValueError(f"case {title!r} step {i} is not a flat list of arguments: {step!r}")
            elif not (isinstance(step, tuple) and len(step) >= 2 and step[0] in STEP_TAGS):
                raise ValueError(f"case {title!r} step {i} is loose text or an unknown step: {step!r}")

BAD_URLS = [
    "HTTP://alice:s3cret@127.0.0.1:1",
    "  http://alice:s3cret@127.0.0.1:1  ",
    "//alice:s3cret@127.0.0.1:1",
    "1http://alice:s3cret@127.0.0.1:1",
    "h ttp://alice:s3cret@127.0.0.1:1",
    "\u00a0http://alice:s3cret@127.0.0.1:1",
    "\u00a0ftp://alice:s3cret@127.0.0.1:1",
    "ftp://alice:s3cret@127.0.0.1:1",
    "ws://alice:s3cret@127.0.0.1:1",
    "git+ssh://alice:s3cret@127.0.0.1:1",
    "http://alice:s3cret@127.0.0.1:abc",
    "http://alice:s3cret@other@127.0.0.1:1",
    "http://alice:s3cret@127.0.0.1:1/a@b?x=y@z",
    "http://alice%40corp:s3cret%40x@127.0.0.1:1",
]

CTRL = CTRL_SRC.replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(URL))

both = lambda *a: [list(a), ["--json", *a]]
pr = lambda proj, *a: [["--project", proj, *a], ["--json", "--project", proj, *a]]

CASES = [
    ("help", [["--help"], ["project", "--help"], ["project", "samples", "--help"], ["project", "new", "--help"],
        ["project", "open", "--help"], ["project", "save", "--help"], ["project", "info", "--help"],
        ["diagram", "--help"], ["diagram", "set", "--help"], ["diagram", "show", "--help"],
        ["export", "--help"], ["export", "render", "--help"], ["export", "share", "--help"],
        ["session", "--help"], ["session", "status", "--help"], ["session", "undo", "--help"], ["session", "redo", "--help"]]),
    ("usage errors", [["nope"], ["project"], ["project", "nope"], ["diagram"], ["export"], ["session"], ["--jsn", "project", "samples"],
        ["project", "new", "--sample"], ["project", "new", "-x"], ["export", "share", "--mode", "other"], ["export", "render"], ["export", "render", "x", "-f", "gif"],
        ["project", "info", "extra"], ["--project"], ["-z"], ["diagram", "show", "--x"]]),
    ("samples", [["project", "samples"], ["--json", "project", "samples"]]),
    ("without a project", [s for c in (["project", "save"], ["project", "save", "x.json"], ["project", "info"], ["diagram", "show"],
        ["diagram", "set", "--text", "x"], ["export", "share"], ["export", "render", "o.svg"], ["session", "status"], ["session", "undo"], ["session", "redo"]) for s in both(*c)]),
    ("project new", both("project", "new") + both("project", "new", "--sample", "sequence", "--theme", "dark") + both("project", "new", "--sample", "er")
        + both("project", "new", "--sample", "nope") + both("project", "new", "--theme", "") + both("project", "new", "--sample", "")
        + both("project", "new", "--theme", "ñ 🗺 \"x\"") + [["project", "new", "-o", "a.json"], ["--json", "project", "new", "-o", "sub/dir/b.json"],
        ["project", "new", "-o", "c.json", "--sample", "sequence"], ["--json", "project", "new", "-o", ""], ["--project", "a.json", "project", "info"],
        ["--dry-run", "--project", "a.json", "project", "info"]]),
    ("null project is not open", [
        ("write", "n.json", "null"),
        ("write", "old.svg", "viejo"),
        ("sh", "cp n.json n.before; cp old.svg old.before"),
        *pr("n.json", "session", "status"),
        *pr("n.json", "project", "info"),
        *pr("n.json", "diagram", "show"),
        *pr("n.json", "diagram", "set", "--text", "x"),
        *pr("n.json", "project", "save"),
        *pr("n.json", "project", "save", "o.json"),
        *pr("n.json", "export", "share"),
        *pr("n.json", "export", "render", "o.svg"),
        *pr("n.json", "export", "render", "old.svg", "--overwrite"),
        *pr("n.json", "session", "undo"),
        *pr("n.json", "session", "redo"),
        *both("project", "open", "n.json"),
        *pr("n.json", "project", "open", "n.json"),
        ("sh", "cmp -s n.json n.before; cmp -s old.svg old.before"),
    ]),
    ("project open and save", [["project", "new", "-o", "d.json"]] + both("project", "open", "d.json") + both("project", "open", "nada.json")
        + pr("d.json", "project", "info") + pr("d.json", "project", "save") + pr("d.json", "project", "save", "copia/otro.json")
        + [["--json", "--project", "copia/otro.json", "project", "info"]]
        + [("write", "dir/x", "x"), ("write", "roto.json", "{"), ("write", "lista.json", "[]"), ("write", "vac.json", "")]
        + both("project", "open", "roto.json") + both("project", "open", "dir") + both("project", "open", "")
        + pr("roto.json", "project", "info") + pr("lista.json", "project", "info") + pr("vac.json", "project", "info")
        + pr("d.json", "project", "save", "dir") + pr("d.json", "project", "save", "dir/x/y.json")
        + pr("d.json", "project", "save", "/dev/full")
        + [("write", "obj.json", "{\"code\": \"x\\n\\n\", \"mermaid\": \"m\", \"updateDiagram\": false}")] + pr("obj.json", "project", "info")),
    ("diagram show with null code", [
        ("write", "ncode.json", '{"code": null, "mermaid": "m", "updateDiagram": false}'),
        ["--project", "ncode.json", "diagram", "show"],
        ["--json", "--project", "ncode.json", "diagram", "show"],
    ]),
    ("non-url bases are not redacted", [
        ["project", "new", "-o", "d.json"],
        ("env", {"MERMAID_LIVE_URL": "mailto:me@x"}),
        *pr("d.json", "export", "share"),
        ("env", {"MERMAID_LIVE_URL": "foo@bar/x"}),
        *pr("d.json", "export", "share"),
        ("env", {"MERMAID_RENDERER_URL": "foo@bar/x"}),
        *pr("d.json", "export", "render", "o.svg"),
    ]),
    ("diagram", [["project", "new", "-o", "d.json"]] + pr("d.json", "diagram", "show") + pr("d.json", "diagram", "set", "--text", "graph TD\n  A --> B")
        + pr("d.json", "diagram", "show") + pr("d.json", "diagram", "set", "--text", "") + pr("d.json", "diagram", "show")
        + pr("d.json", "diagram", "set", "--text", "uno\ndos\ntres ñ 🗺") + pr("d.json", "diagram", "set")
        + pr("d.json", "diagram", "set", "--text", "x", "--file", "f.txt")
        + [("write", "f.txt", "desde archivo\n  con dos líneas\n"), ("write", "f-roto.txt", b"\xff\xfe".decode("latin-1"))]
        + pr("d.json", "diagram", "set", "--file", "f.txt") + pr("d.json", "diagram", "show")
        + pr("d.json", "diagram", "set", "--text", "", "--file", "f.txt") + pr("d.json", "diagram", "show")
        + pr("d.json", "diagram", "set", "--text", "X", "--file", "") + pr("d.json", "diagram", "show")
        + pr("d.json", "diagram", "set", "--text", "", "--file", "")
        + pr("d.json", "diagram", "set", "--file", "falta.txt") + pr("d.json", "diagram", "set", "--file", "") + pr("d.json", "diagram", "set", "--file", "f-roto.txt")
        + pr("d.json", "diagram", "set", "--file", "dir")),
    ("dry run and autosave", [["project", "new", "-o", "d.json"]] + [["--dry-run", "--project", "d.json", "diagram", "set", "--text", "cambio"]]
        + pr("d.json", "diagram", "show") + pr("d.json", "diagram", "set", "--text", "guardado") + pr("d.json", "project", "info")
        + [["--project", "d.json", "diagram", "set", "--text", "antes de fallo"], ["--project", "d.json", "diagram", "set"],
        ["--project", "d.json", "session", "status"], ["--project", "d.json", "project", "save", "s2.json"], *pr("s2.json", "diagram", "show")]),
    ("export share", [["project", "new", "-o", "d.json"]] + pr("d.json", "export", "share") + pr("d.json", "export", "share", "--mode", "view")
        + pr("d.json", "export", "share", "--mode", "edit") + pr("d.json", "diagram", "set", "--text", "graph TD; ñ --> 🗺")
        + pr("d.json", "export", "share", "--mode", "view")),
    ("render", [["project", "new", "-o", "d.json"]] + pr("d.json", "diagram", "set", "--text", "graph TD; A[hola ñ] --> B")
        + pr("d.json", "export", "render", "o.svg") + pr("d.json", "export", "render", "o.svg")
        + pr("d.json", "export", "render", "o.svg", "--overwrite") + pr("d.json", "export", "render", "o.png", "-f", "png")
        + pr("d.json", "export", "render", "sub/dir/b.png", "--format", "png") + pr("d.json", "export", "render", "o.png", "-f", "png")
        + [("write", "dir/x", "x"), ("write", "ya.json", "x")] + pr("d.json", "export", "render", "dir")
        + pr("d.json", "export", "render", "dir/x/y.svg") + pr("d.json", "export", "render", "")
        + [["project", "new", "-o", "same.json"], ["--json", "--project", "same.json", "export", "render", "l.svg"],
           ("sh", "ln -s same.json link.json"), ["--json", "--project", "same.json", "export", "render", "link.json", "--overwrite"],
           ["--json", "--project", "same.json", "export", "render", "same.json", "--overwrite"],
           ("sh", "head -c 40 same.json > same-head.txt; head -c 40 l.svg > svg-head.txt")]),
    ("render at a dead server", [("env", {"MERMAID_RENDERER_URL": "http://127.0.0.1:1"}), ["project", "new", "-o", "d.json"]]
        + pr("d.json", "export", "render", "x.svg") + [["--project", "d.json", "export", "render", "x.svg", "-f", "png"]]),
    ("server says no", [("env", {"MERMAID_RENDERER_URL": f"{URL}/nada"}), ["project", "new", "-o", "d.json"]]
        + pr("d.json", "export", "render", "x.svg")),
    ("renderer url is not a url", [["project", "new", "-o", "d.json"]]
        + [step for bad in ("", "htp://x", "http:/x", "x://y", "http://", "nada") for step in
           [("env", {"MERMAID_RENDERER_URL": bad}), ["--project", "d.json", "export", "render", "z.svg"], ["--json", "--project", "d.json", "export", "render", "z.svg"]]]),
    ("session undo and redo", both("session", "undo") + both("session", "redo") + [["project", "new", "-o", "d.json"]]
        + both("session", "undo") + both("session", "redo") + pr("d.json", "diagram", "set", "--text", "uno") + pr("d.json", "diagram", "set", "--text", "dos")
        + pr("d.json", "session", "status") + pr("d.json", "session", "undo") + pr("d.json", "diagram", "show") + pr("d.json", "session", "undo")
        + pr("d.json", "session", "undo") + pr("d.json", "session", "redo") + pr("d.json", "diagram", "show") + pr("d.json", "session", "redo")
        + pr("d.json", "session", "redo") + pr("d.json", "session", "status") + pr("d.json", "diagram", "set", "--text", "tres")
        + pr("d.json", "session", "redo") + pr("d.json", "session", "status")),
    ("read-only files and same-file output", [["project", "new", "-o", "d.json"], ["--project", "d.json", "diagram", "set", "--text", "x"],
        ("write", "ro.svg", "viejo"), ("sh", "chmod 444 ro.svg; ln -s d.json link.json"),
        ["--project", "d.json", "export", "render", "ro.svg", "--overwrite"], ["--json", "--project", "d.json", "export", "render", "ro.svg", "-f", "png", "--overwrite"],
        ["--project", "d.json", "export", "render", "link.json"], ["--json", "--project", "d.json", "export", "render", "link.json"],
        ("sh", "cp d.json ro.json; chmod 444 ro.json"),
        ["--project", "ro.json", "project", "save"], ["--json", "--project", "ro.json", "project", "save"],
        ["--project", "ro.json", "diagram", "set", "--text", "y"], ["--json", "--project", "ro.json", "diagram", "set", "--text", "z"]]),
    ("project new does not overwrite", [["project", "new", "-o", "d.json"], ["--project", "d.json", "diagram", "set", "--text", "x"],
        ["project", "new", "-o", "d.json"], ["--json", "project", "new", "-o", "d.json"],
        ("sh", "ln -s d.json link.json"),
        ["project", "new", "-o", "link.json"], ["--json", "project", "new", "-o", "link.json"],
        ("sh", "head -c 20 d.json > head.txt"), ["--project", "d.json", "diagram", "show"]]),
    ("ctrl-c aborts a render", [("env", {"MERMAID_RENDERER_URL": f"{URL}/slow1200"}), ["project", "new", "-o", "d.json"],
        ("write", "ctrl.py", CTRL), ("sh", f'"{sys.executable}" ctrl.py abort abort.txt'),
        ("sh", f'"{sys.executable}" ctrl.py ignore ignore.txt')]),
    ("credentials in URLs", [("env", {"MERMAID_LIVE_URL": "http://alice:s3cret@127.0.0.1:1/live"}), ["project", "new", "-o", "d.json"],
        *pr("d.json", "export", "share"), *pr("d.json", "export", "share", "--mode", "view"),
        ("env", {"MERMAID_RENDERER_URL": "http://alice:s3cret@127.0.0.1:1"}), *pr("d.json", "export", "render", "o.svg")]),
    ("autosave leaves another project alone", [
        ("write", "diagram.mermaid.json", '{"code": "otro\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ("write", "p.json", '{"code": "p\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ("write", "f.txt", "desde archivo\n"),
        ["--project", "p.json", "diagram", "set", "--text", "uno"],
        ["--project", "p.json", "session", "undo"],
        ["--project", "p.json", "session", "redo"],
        ["--project", "p.json", "diagram", "set", "--file", "f.txt"],
        ["--project", "p.json", "diagram", "set"],
        ["--project", "p.json", "diagram", "set", "--text", "x", "--file", "f.txt"],
        ["--project", "p.json", "project", "save"],
        ["--project", "p.json", "export", "share", "--mode", "view"],
    ]),
    ("project new with an existing default project", [
        ("write", "diagram.mermaid.json", '{"code": "otro\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ("write", "p.json", '{"code": "p\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ("sh", "cp diagram.mermaid.json diagram.before; cp p.json p.before"),
        ["project", "new"],
        ["--json", "project", "new"],
        ["project", "new", "-o", ""],
        ["--json", "project", "new", "-o", ""],
        ["--dry-run", "--project", "p.json", "project", "new"],
        ["--json", "--dry-run", "--project", "p.json", "project", "new"],
        ["--dry-run", "--project", "p.json", "project", "new", "-o", ""],
        ("sh", "cmp -s diagram.mermaid.json diagram.before; cmp -s p.json p.before"),
    ]),
    ("project new does not create or overwrite a default project", [
        ("write", "diagram.mermaid.json", '{"code": "otro\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ("write", "p.json", '{"code": "p\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ["--project", "p.json", "project", "new", "-o", "new.json"],
        ["--project", "new.json", "project", "new"],
        ["--json", "--project", "new.json", "project", "new", "-o", "new2.json"],
    ]),
    ("project new -o failure leaves the default project alone", [
        ("write", "diagram.mermaid.json", '{"code": "otro\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ("write", "p.json", '{"code": "p\\n", "mermaid": "m", "updateDiagram": false}\n'),
        ["--project", "p.json", "project", "new", "-o", "p.json"],
        ["--json", "--project", "p.json", "project", "new", "-o", "p.json"],
    ]),
    ("credentials in every URL form", [
        ["project", "new", "-o", "d.json"],
        *[step for bad in BAD_URLS for step in (
            ("env", {"MERMAID_LIVE_URL": bad}),
            *pr("d.json", "export", "share"),
            *pr("d.json", "export", "share", "--mode", "view"),
            ("env", {"MERMAID_RENDERER_URL": bad}),
            *pr("d.json", "export", "render", "o.svg"),
        )],
    ]),
    ("3xx responses are HTTP errors", [
        ["project", "new", "-o", "d.json"], ("write", "old.svg", "viejo"),
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/s300"}),
        ["--project", "d.json", "export", "render", "o300.svg"],
        ["--json", "--project", "d.json", "export", "render", "o300.svg"],
        ["--project", "d.json", "export", "render", "old.svg", "--overwrite"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/s304"}),
        ["--project", "d.json", "export", "render", "o304.svg"],
        ["--json", "--project", "d.json", "export", "render", "o304.svg"],
        ["--project", "d.json", "export", "render", "old.svg", "--overwrite"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/s399"}),
        ["--project", "d.json", "export", "render", "o399.svg"],
        ["--json", "--project", "d.json", "export", "render", "o399.svg"],
        ["--project", "d.json", "export", "render", "old.svg", "--overwrite"],
    ]),
    ("redirects", [
        ("write", "d.json", '{"code":"x","mermaid":"{}","updateDiagram":true}'),
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/chain/10"}),
        ["--project", "d.json", "export", "render", "c10.svg"],
        ["--json", "--project", "d.json", "export", "render", "c10j.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/chain/11"}),
        ["--project", "d.json", "export", "render", "c11.svg"],
        ["--json", "--project", "d.json", "export", "render", "c11j.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/loop"}),
        ["--project", "d.json", "export", "render", "loop.svg"],
        ["--json", "--project", "d.json", "export", "render", "loopj.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/userredir"}),
        ["--project", "d.json", "export", "render", "user.svg"],
        ["--json", "--project", "d.json", "export", "render", "userj.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/file-redir"}),
        ["--project", "d.json", "export", "render", "file.svg"],
        ["--json", "--project", "d.json", "export", "render", "filej.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/s302"}),
        ["--project", "d.json", "export", "render", "noloc.svg"],
    ]),
    ("save refuses a symlink loop", [
        ("sh", "ln -s b a; ln -s a b"),
        ["project", "new", "-o", "ok.json"],
        ["--project", "ok.json", "project", "save", "a"],
        ["--json", "--project", "ok.json", "project", "save", "a"],
        ["project", "new", "-o", "a"],
        ["--json", "project", "new", "-o", "a"],
        ["--project", "ok.json", "project", "save", "a/x.json"],
        ["--json", "--project", "ok.json", "project", "save", "a/x.json"],
        ["project", "new", "-o", "a/x.json"],
        ["--json", "project", "new", "-o", "a/x.json"],
    ]),
    ("render overwrites non-regular targets", [
        ["project", "new", "-o", "d.json"],
        ("write", "long.svg", "viejo" * 1000),
        ["--project", "d.json", "export", "render", "long.svg", "--overwrite"],
        ["--json", "--project", "d.json", "export", "render", "long.svg", "--overwrite"],
        ["--project", "d.json", "export", "render", "/dev/null", "--overwrite"],
        ["--json", "--project", "d.json", "export", "render", "/dev/null", "--overwrite"],
        ["--project", "d.json", "export", "render", "/dev/stdout", "--overwrite"],
        ["--json", "--project", "d.json", "export", "render", "/dev/stdout", "--overwrite"],
        ["--project", "d.json", "export", "render", "/dev/full", "--overwrite"],
        ["--json", "--project", "d.json", "export", "render", "/dev/full", "--overwrite"],
        ("write", "fifo-reader.py", FIFO_READER_SRC),
        ("sh", f'"{sys.executable}" fifo-reader.py "{RUN}"'),
    ]),
    ("fifo reader script ends when the binary fails", [
        ("write", "fail-run", f"#!{sys.executable}\nimport sys\nsys.exit(1)\n"),
        ("sh", "chmod +x fail-run"),
        ("write", "fifo-reader-fail.py", FIFO_READER_SRC),
        ("write", "fifo-fail.py", FIFO_FAIL_SRC),
        ("sh", f'"{sys.executable}" fifo-fail.py'),
    ]),
    ("render to a fifo blocks like Python", [
        ("write", "d.json", '{"code":"x","mermaid":"{}","updateDiagram":true}'),
        ("write", "fifo.py", FIFO_SRC),
        ("sh", f'"{sys.executable}" fifo.py "{RUN}"'),
    ]),
    ("render output mode follows umask", [
        ["project", "new", "-o", "d.json"],
        ("write", "modes.py", UMASK_SRC),
        ("sh", f'"{sys.executable}" modes.py "{RUN}"'),
    ]),
    ("gzip content encoding", [
        ("write", "d.json", '{"code":"x","mermaid":"{}","updateDiagram":true}'),
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/gzipfake"}),
        ["--project", "d.json", "export", "render", "gf.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"{URL}/gzipreal"}),
        ["--project", "d.json", "export", "render", "gr.svg"],
    ]),
    ("renderer url with uppercase scheme or spaces", [
        ["project", "new", "-o", "d.json"],
        ("env", {"MERMAID_RENDERER_URL": f"HTTP://127.0.0.1:{PORT}"}),
        ["--project", "d.json", "export", "render", "u.svg"],
        ["--json", "--project", "d.json", "export", "render", "u2.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"  http://127.0.0.1:{PORT}  "}),
        ["--project", "d.json", "export", "render", "s.svg"],
        ["--json", "--project", "d.json", "export", "render", "s2.svg"],
        ("env", {"MERMAID_RENDERER_URL": f"  HTTP://127.0.0.1:{PORT}  "}),
        ["--project", "d.json", "export", "render", "both.svg"],
        *[step for i, bad in enumerate([f"\u00a0{URL}", f"\u3000{URL}", f"\u0085{URL}", f"\x1c{URL}",
            f"{URL}\u00a0", f"{URL}\u0085"]) for step in (
            ("env", {"MERMAID_RENDERER_URL": bad}),
            ["--project", "d.json", "export", "render", f"ws{i}.svg"],
        )],
        ("env", {"MERMAID_LIVE_URL": f"  HTTP://127.0.0.1:{PORT}/live  "}),
        ["--project", "d.json", "export", "share"],
        ["--json", "--project", "d.json", "export", "share", "--mode", "view"],
    ]),
    ("interactive mode", [[], ["--json"], ["repl"]]),
]

_check_steps(CASES)

def interactive_check(python, blood):
    """Python opens the REPL; with stdin at /dev/null it prints the banner and, when prompt_toolkit reads EOF,
    aborts with `Aborted!` and exit 1. Blood refuses with kit.no_repl (exit 2, nothing on stdout), and `repl`
    is not a command any more."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    refusal = "Error: interactive mode is not available in this build. Run 'cli-anything-mermaid --help' for the commands.\n"
    for (pargs, pcode, pout, perr), (bargs, bcode, bout, berr) in zip(pl, bl):
        if pargs != bargs: return False
        if bcode != 2 or bout != "": return False
        if bargs and bargs[-1] == "repl":
            if "No such command 'repl'" not in berr: return False
        elif berr != refusal: return False
        if pcode not in (0, 1): return False
        if "cli-anything-mermaid" not in pout or "Type help for commands, quit to exit" not in pout: return False
        macos_crash = macos_crash_allowed(pcode, pout, perr)
        if not ("Goodbye!" in pout or "Aborted!" in perr or macos_crash): return False
    return True

def macos_crash_allowed(pcode, pout, perr, platform=None):
    """Python's prompt_toolkit REPL on macOS crashes with EINVAL at EOF instead of printing Goodbye!."""
    if platform is None: platform = sys.platform
    return platform == "darwin" and pcode == 1 and perr == "CRASH OSError: [Errno 22] Invalid argument\n" and "Goodbye!" not in pout

def credentials_check(python, blood):
    """Only the printed share URLs differ: Blood leaves the userinfo out."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf: return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or pc != bc or pe != be: return False
        if i in (1, 2, 3, 4):
            if bo == po or "http://127.0.0.1:1/live/" not in bo or "alice" in bo or "s3cret" in bo: return False
            dpo, dbo = _decoded_pako(po), _decoded_pako(bo)
            if dpo is None or dbo is None or dpo.replace("alice:s3cret@", "") != dbo: return False
        elif po != bo: return False
    return True

def new_no_overwrite_check(python, blood):
    """Blood refuses `project new -o` at an existing file or link; the project stays as it was."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or set(pf) != set(bf): return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if i in (2, 3, 4, 5):
            want = "Output already exists: " + pa[-1]
            if pc != 0 or bc != 1 or not be.startswith("CRASH FileExistsError: " + want): return False
        elif i == 6:
            if pc != 0 or bc != 0 or pe != be or bo != "x\n" or po == bo: return False
        elif pc != bc or po != bo or pe != be: return False
    changed = {name for name in pf if pf[name] != bf.get(name)}
    if len(changed) != 2 or not any(k.endswith("/d.json") for k in changed) or not any(k.endswith("/head.txt") for k in changed): return False
    d = [k for k in changed if k.endswith("/d.json")][0]
    if '"code": "x"' not in bf[d] or '"code": "x"' in pf[d]: return False
    return True

def _suffix(files, ending):
    hits = [k for k in files if k.endswith(ending)]
    return hits[0] if len(hits) == 1 else None

def new_no_default_check(python, blood):
    """Blood does not create or touch diagram.mermaid.json after project new."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pl != bl or set(pf) != set(bf): return False
    pd = _suffix(pf, "/diagram.mermaid.json")
    if not pd or '"code": "flowchart' not in pf[pd] or '"code": "otro' not in bf[pd]: return False
    if pf[pd] == bf[pd]: return False
    for name in set(pf) - {pd}:
        if pf[name] != bf[name]: return False
    return True

def new_fail_no_default_check(python, blood):
    """When `project new -o p.json` fails because p.json exists, Blood leaves both files as they were and writes
    no diagram.mermaid.json."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or set(pf) != set(bf): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba: return False
        if pc != 0 or bc != 1 or pe != "" or bo != "": return False
        if not po or not be.startswith("CRASH FileExistsError: Output already exists: p.json"): return False
    pd, bd = _suffix(pf, "/diagram.mermaid.json"), _suffix(bf, "/diagram.mermaid.json")
    pp, bp = _suffix(pf, "/p.json"), _suffix(bf, "/p.json")
    if not pd or not bd or not pp or not bp: return False
    if pf[pd] != bf[bd] or '"code": "otro' not in bf[bd]: return False
    if '"code": "flowchart' not in pf[pp] or '"code": "p' not in bf[bp]: return False
    return True

PAKO = re.compile(r"pako:([A-Za-z0-9_-]+)")
def _decoded_pako(text):
    def rep(m):
        token = m.group(1)
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        return "<pako:" + zlib.decompress(raw).decode("utf-8") + ">"
    try: return PAKO.sub(rep, text)
    except Exception: return None

def pako_same_check(python, blood):
    """Both pako streams decompress with zlib to the same JSON state."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or set(pf) != set(bf): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc: return False
        dpo, dbo = _decoded_pako(po), _decoded_pako(bo)
        dpe, dbe = _decoded_pako(pe), _decoded_pako(be)
        if dpo is None or dbo is None or dpe is None or dbe is None: return False
        if dpo != dbo or dpe != dbe: return False
    for name in pf:
        x, y = pf[name], bf[name]
        if isinstance(x, str) and isinstance(y, str):
            dx, dy = _decoded_pako(x), _decoded_pako(y)
            if dx is None or dy is None or dx != dy: return False
        elif x != y: return False
    return True

def _without_creds(s):
    return s.replace("alice:s3cret@", "").replace("alice", "").replace("s3cret", "")

def creds_variants_check(python, blood):
    """No Blood output or file carries userinfo, and both pako streams decode to the same state."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or set(pf) != set(bf): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc: return False
        for text in (bo, be):
            if "alice" in text or "s3cret" in text: return False
        if _decoded_pako(_without_creds(po)) != _decoded_pako(bo): return False
        if _decoded_pako(_without_creds(pe)) != _decoded_pako(be): return False
    for name in pf:
        x, y = pf[name], bf[name]
        if isinstance(x, str) and isinstance(y, str):
            if "alice" in y or "s3cret" in y: return False
            if _decoded_pako(_without_creds(x)) != _decoded_pako(y): return False
        elif x != y: return False
    return True

def _pako_states(text):
    return [_decoded_pako(m.group(0)) for m in PAKO.finditer(text)]

def _strip_userinfo(text):
    """Python's text with the userinfo of every URL authority removed, as Blood redacts it."""
    def rep(m):
        authority = m.group(1)
        return "//" + authority.rsplit("@", 1)[1] if "@" in authority else m.group(0)
    return re.sub(r"//([^/?#\s\"']*)", rep, text)

_DEFAULT_STATE = r'''{"code":"flowchart TD\n  A[Start] --> B{Ready?}\n  B -->|Yes| C[Run test]\n  B -->|No| D[Fix input]\n","mermaid":"{\n  \"theme\": \"default\"\n}","updateDiagram":true,"rough":false,"panZoom":true,"grid":true}'''

# Renderer URL forms whose exact stderr differs between Python and Blood (after removing userinfo and decoding the
# pako token). Every other output of the case must match character by character.
_REFUSED = "[Errno 61] Connection refused" if sys.platform == "darwin" else "[Errno 111] Connection refused"
_DNS = "[Errno 8] nodename nor servname provided, or not known" if sys.platform == "darwin" else "[Errno -2] Name or service not known"
BAD_URL_RENDER_ERRORS = {
    "1http://alice:s3cret@127.0.0.1:1": (
        "CRASH urllib.error.URLError: <urlopen error unknown url type: 1http>\n",
        "CRASH ValueError: unknown url type: '1http://127.0.0.1:1/svg/<pako:" + _DEFAULT_STATE + ">'\n",
    ),
    "h ttp://alice:s3cret@127.0.0.1:1": (
        "CRASH urllib.error.URLError: <urlopen error unknown url type: h ttp>\n",
        "CRASH ValueError: unknown url type: 'h ttp://127.0.0.1:1/svg/<pako:" + _DEFAULT_STATE + ">'\n",
    ),
    "\u00a0ftp://alice:s3cret@127.0.0.1:1": (
        f"CRASH urllib.error.URLError: <urlopen error {_REFUSED}>\n",
        "CRASH urllib.error.URLError: <urlopen error unknown url type: ftp>\n",
    ),
    "ftp://alice:s3cret@127.0.0.1:1": (
        f"CRASH urllib.error.URLError: <urlopen error {_REFUSED}>\n",
        "CRASH urllib.error.URLError: <urlopen error unknown url type: ftp>\n",
    ),
    "http://alice:s3cret@127.0.0.1:abc": (
        "CRASH http.client.InvalidURL: nonnumeric port: 'abc'\n",
        f"CRASH urllib.error.URLError: <urlopen error {_DNS}>\n",
    ),
}

def no_credentials_check(python, blood):
    """Blood prints no userinfo in any URL form; every character of stdout and stderr matches Python's with its
    userinfo removed and its pako tokens decompressed, except the render steps in BAD_URL_RENDER_ERRORS, which must
    have exactly the two texts listed for their address."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or set(pf) != set(bf): return False
    if len(pl) != 1 + 6 * len(BAD_URLS) or not set(BAD_URL_RENDER_ERRORS) <= set(BAD_URLS): return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba or pc != bc: return False
        for text in (bo, be):
            if "alice" in text or "s3cret" in text: return False
        pout, perr = _decoded_pako(_strip_userinfo(po)), _decoded_pako(_strip_userinfo(pe))
        bout, berr = _decoded_pako(bo), _decoded_pako(be)
        if None in (pout, perr, bout, berr): return False
        address, position = (None, None)
        if i:
            address = BAD_URLS[(i - 1) // 6]
            position = (i - 1) % 6
        if address in BAD_URL_RENDER_ERRORS and position in (4, 5):
            want_py, want_bl = BAD_URL_RENDER_ERRORS[address]
            if (pout, perr) != ("", want_py) or (bout, berr) != ("", want_bl): return False
        elif (pout, perr) != (bout, berr):
            return False
    for name in pf:
        x, y = pf[name], bf[name]
        if not isinstance(x, str) or not isinstance(y, str): return False
        if "alice" in y or "s3cret" in y: return False
        dx, dy = _decoded_pako(_strip_userinfo(x)), _decoded_pako(y)
        if dx is None or dy is None or dx != dy: return False
    return True

def gzip_encoding_check(python, blood):
    """net asks for gzip and decodes it; Python's urllib neither asks nor decodes."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2: return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    if pa != ba or pc != 0 or bc != 1 or pe != "" or bo != "": return False
    if "file_size: 10" not in po or "urllib.error.URLError: response decoding failed" not in be: return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[1], bl[1]
    if pa != ba or pc != 0 or bc != 0 or pe != "" or be != "": return False
    if re.sub(r"file_size: \d+", "file_size: N", po) != re.sub(r"file_size: \d+", "file_size: N", bo): return False
    p_gf = _suffix(pf, "/gf.svg"); p_gr = _suffix(pf, "/gr.svg"); b_gr = _suffix(bf, "/gr.svg")
    if p_gf is None or p_gr is None or b_gr is None: return False
    if any(k.endswith("/gf.svg") for k in bf): return False
    if pf[p_gf] != "plain-body" or bf[b_gr] != "<svg>gzip</svg>" or not pf[p_gr].startswith("<binary"): return False
    for name in set(pf) | set(bf):
        if name.endswith("/gf.svg") or name.endswith("/gr.svg"): continue
        if pf.get(name) != bf.get(name): return False
    return True

ACCEPTED = {
    "non-url bases are not redacted": ("the URLs carry a different zlib stream for the same state", pako_same_check),
    "interactive mode": ("Python opens its REPL; Blood refuses with kit.no_repl (exit 2)", interactive_check),
    "credentials in URLs": ("export share prints the URL without its userinfo", credentials_check),
    "credentials in every URL form": ("URLs have no userinfo; all text matches except the listed error texts", no_credentials_check),
    "project new does not overwrite": ("project new -o refuses an existing file or link", new_no_overwrite_check),
    "project new does not create or overwrite a default project": ("Blood does not auto-save or overwrite a default project after project new", new_no_default_check),
    "project new -o failure leaves the default project alone": ("Blood writes no diagram.mermaid.json when project new -o fails", new_fail_no_default_check),
    "export share": ("the pako payload is zlib-compatible with the same decompressed state", pako_same_check),
    "render": ("the renderer URL carries a different zlib stream for the same state", pako_same_check),
    "renderer url is not a url": ("the reported bad URL carries a different zlib stream for the same state", pako_same_check),
    "ctrl-c aborts a render": ("the completed render's URL carries a different zlib stream for the same state", pako_same_check),
    "renderer url with uppercase scheme or spaces": ("the URLs carry a different zlib stream for the same state", pako_same_check),
    "render overwrites non-regular targets": ("the renderer URL carries a different zlib stream for the same state", pako_same_check),
    "gzip content encoding": ("net asks for gzip and decodes it; Python's urllib neither asks nor decodes", gzip_encoding_check),
}

IO = {"plain": ["project", "samples"], "json": ["--json", "project", "samples"], "bad": ["nope"]}
