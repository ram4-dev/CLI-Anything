import atexit, json, os, pathlib, re, shutil, subprocess, sys
from _server import start
from _checks import answers_describe, interactive_not_ported
from tmpdir import mkdtemp

PORT = start("fake_comfyui.py")
BASE = f"http://127.0.0.1:{PORT}"
BINARY = "bytes"
IDS = [r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"]
MASKS = [(r"/proc/\d+/fd/pipe:\[\d+\]", "<PIPE>")]

BIN = pathlib.Path(mkdtemp("comfyui-run-"))
atexit.register(shutil.rmtree, BIN, True)
BLOOD = pathlib.Path(__file__).resolve().parents[2] / "dist" / "cli-anything-comfyui"
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "comfyui" / "agent-harness"
RUN = BIN / "run-comfyui"
RUN.write_text(f"""#!/bin/sh
if [ -n "$PYTHONPATH" ]; then
  PYTHONPATH="$PYTHONPATH:{HARNESS}" exec "{sys.executable}" -c "import sys; sys.argv[0]='cli-anything-comfyui'; from cli_anything.comfyui.comfyui_cli import main; main()" "$@"
else
  exec "{BLOOD}" "$@"
fi
""")
RUN.chmod(0o755)

CTRL = r"""import os, signal, subprocess, sys, time
from pathlib import Path
BASE = __BASE__
mode = sys.argv[2]
marker = Path("arrived").resolve()
try: marker.unlink()
except FileNotFoundError: pass
def default_sigint():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
def ignore_sigint():
    signal.signal(signal.SIGINT, signal.SIG_IGN)
args = ["--url", BASE]
if mode == "json": args += ["--json", "images", "list", "--prompt-id", "slow:" + str(marker)]
elif mode == "get": args += ["images", "list", "--prompt-id", "slow:" + str(marker)]
elif mode == "post": args += ["queue", "prompt", "-w", "wf.json", "--client-id", "slow:" + str(marker)]
elif mode == "body": args += ["images", "download", "--filename", "slowbody:" + str(marker), "--output", "out.bin"]
elif mode == "ignored": args += ["--json", "images", "list", "--prompt-id", "slow:" + str(marker)]
proc = subprocess.Popen([__RUN__, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True, preexec_fn=ignore_sigint if mode == "ignored" else default_sigint)
deadline = time.time() + 15
while not marker.exists() and time.time() < deadline:
    time.sleep(0.02)
os.killpg(os.getpgid(proc.pid), signal.SIGINT)
try:
    out, err = proc.communicate(timeout=8)
except subprocess.TimeoutExpired:
    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    out, err = proc.communicate()
Path(sys.argv[1]).write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\n")
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

RAWCLIENT = r"""import json, os, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
run, result, mode = sys.argv[1], sys.argv[2], sys.argv[3]
hits = []
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def reply(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0") or "0")
        if n: self.rfile.read(n)
        hits.append(self.path)
        self.reply({"prompt_id": "pid", "number": 1, "node_errors": {}})
srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
raw = b"cid-\xff".decode("utf-8", "surrogateescape")
args = ["--url", f"http://127.0.0.1:{port}"]
if mode == "json": args.append("--json")
args += ["queue", "prompt", "-w", "wf.json", "--client-id", raw]
p = subprocess.run([run, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
srv.shutdown()
open(result, "w", encoding="utf-8").write(json.dumps({
    "code": p.returncode, "out": p.stdout.decode("utf8", "replace"),
    "err": p.stderr.decode("utf8", "replace"), "hits": hits,
}, ensure_ascii=True, indent=1))
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

RACEDIR = r"""import json, os, shutil, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
run, result = sys.argv[1], sys.argv[2]
IMG = b"IMG"
started = threading.Event()
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def send_json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/history/"):
            pid = path[len("/history/"):]
            self.send_json({pid: {"outputs": {"1": {"images": [{"filename": "slow", "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}}})
            return
        if path == "/view":
            started.set()
            time.sleep(0.08)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(IMG)))
            self.end_headers()
            self.wfile.write(IMG)
            return
        self.send_json({})
srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
root = Path.cwd()
def toggler(started, stop):
    if not started.wait(timeout=5): return
    work = root / "_race"
    a = work / "a"
    real = work / "a.real"
    while not stop.is_set():
        if a.is_dir() and not a.is_symlink():
            try:
                os.rename(a, real)
                os.symlink("x", a)
            except OSError: pass
        elif a.is_symlink():
            try:
                os.unlink(a)
                os.rename(real, a)
            except OSError: pass
        else:
            try:
                if real.is_dir(): os.rename(real, a)
            except OSError: pass
        time.sleep(0.0002)
escaped = 0
ok = 0
failed = 0
for i in range(40):
    work = root / "_race"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    (work / "a" / "out").mkdir(parents=True)
    (work / "x" / "out").mkdir(parents=True)
    (work / "x" / "out" / "keep.txt").write_text("keep")
    started.clear()
    stop = threading.Event()
    t = threading.Thread(target=toggler, args=(started, stop), daemon=True)
    t.start()
    p = subprocess.run([run, "--url", base, "images", "download-all", "--prompt-id", "slow", "--output-dir", "a/out", "--overwrite"], cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    stop.set()
    started.set()
    t.join(timeout=2)
    # Put the real folder back in place before inspecting.
    for _ in range(1000):
        a = work / "a"
        real = work / "a.real"
        try:
            if a.is_symlink():
                os.unlink(a)
            if not a.exists() and real.is_dir():
                os.rename(real, a)
        except OSError: pass
        if a.is_dir() and not a.is_symlink(): break
        time.sleep(0.001)
    if (work / "x" / "out" / "slow").exists(): escaped += 1
    got = work / "a" / "out" / "slow"
    if p.returncode == 0 and got.exists() and got.read_bytes() == IMG:
        ok += 1
    else:
        failed += 1
shutil.rmtree(root / "_race", ignore_errors=True)
srv.shutdown()
Path(result).write_text(json.dumps({"runs": 40, "escaped": escaped, "ok": ok, "failed": failed}, indent=1))
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

NONCHAR = r"""import json, os, subprocess, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
run, result = sys.argv[1], sys.argv[2]
MARK = "N\U0010FFFD41"
MARK2 = "s-N\U0010FFFDff"
NULS = "Z\u000041"
IMG = b"IMG"
hits = []
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def reply(self, code, body, kind="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        raw = self.path
        path, _, query = raw.partition("?")
        if path.startswith("/object_info/"):
            node = urllib.parse.unquote(path[len("/object_info/"):])
            hits.append(["object_info", path])
            self.reply(200, json.dumps({node: {"display_name": raw, "description": "D", "category": "", "input": {}, "output": [], "output_name": []}}).encode())
            return
        if path.startswith("/history/"):
            pid = urllib.parse.unquote(path[len("/history/"):])
            hits.append(["history", path])
            if pid == "subnul":
                img = {"filename": "ok.png", "subfolder": NULS, "type": "output"}
            else:
                img = {"filename": MARK + ".png", "subfolder": NULS, "type": "output"}
            self.reply(200, json.dumps({pid: {"outputs": {"1": {"images": [img]}}, "status": {"status_str": "st " + MARK + " " + NULS, "completed": True}}}).encode())
            return
        if path.startswith("/e500/"):
            self.reply(500, ("boom " + MARK + " " + NULS).encode(), "text/plain; charset=utf-8")
            return
        if path.startswith("/pre"):
            hits.append(["url", raw])
            self.reply(200, json.dumps({"path": raw}).encode())
            return
        if path == "/view":
            hits.append(["view", query])
            self.reply(200, IMG, "application/octet-stream")
            return
        hits.append(["get", raw])
        self.reply(200, json.dumps({"path": raw}).encode())
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(n) if n else b""
        hits.append(["post", self.path, body.hex()])
        if b"REJECT" in body:
            self.reply(200, json.dumps({"error": {"message": "rejected " + MARK + " " + NULS}}).encode())
        else:
            self.reply(200, json.dumps({"prompt_id": "pid", "number": 1, "node_errors": {}}).encode())
    def do_DELETE(self):
        self.reply(200, json.dumps({"ok": True}).encode())
srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
WF = json.dumps({"1": {"class_type": MARK, "inputs": {"t": NULS}}})
open("wf-MARK.json", "w", encoding="utf-8").write(WF)
open("wf-reject.json", "w", encoding="utf-8").write(json.dumps({"1": {"class_type": "REJECT", "inputs": {}}}))
open("wf-" + MARK + ".json", "w", encoding="utf-8").write(WF)
os.makedirs("d-" + MARK, exist_ok=True)
open("d-" + MARK + "/x-" + MARK + ".json", "w", encoding="utf-8").write(WF)
open("old-" + MARK + ".png", "wb").write(b"old")
results = []
def run_cmd(args, base_url=base):
    p = subprocess.run([run, "--url", base_url, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=10)
    results.append({"args": args, "rc": p.returncode, "out": p.stdout.decode("utf-8", "surrogateescape"), "err": p.stderr.decode("utf-8", "surrogateescape")})
for extra in ([], ["--json"]):
    run_cmd(extra + ["models", "node-info", MARK])
    run_cmd(extra + ["images", "list", "--prompt-id", MARK])
    run_cmd(extra + ["queue", "prompt", "-w", "wf.json", "--client-id", MARK])
    run_cmd(extra + ["queue", "prompt", "-w", "wf-reject.json", "--client-id", "x"])
    run_cmd(extra + ["images", "download", "--filename", MARK + ".png", "--output", "out-" + MARK + ".png", "--subfolder", MARK2, "--overwrite"])
    run_cmd(extra + ["images", "download", "--filename", "ok.png", "--output", "old-" + MARK + ".png"])
    run_cmd(extra + ["images", "download-all", "--prompt-id", "subnul", "--output-dir", "d-out-" + MARK, "--overwrite"])
    run_cmd(extra + ["workflow", "load", "wf-" + MARK + ".json"])
    run_cmd(extra + ["workflow", "validate", "wf-" + MARK + ".json"])
    run_cmd(extra + ["workflow", "list", "d-" + MARK])
    run_cmd(extra + ["system", "stats"], base + "/e500")
    run_cmd(extra + ["system", "stats"], base + "/pre" + MARK)
files = []
for root, dirs, names in os.walk("."):
    for n in sorted(names):
        rel = os.path.join(root, n)
        if rel == "./nonchar.json" or rel.endswith("nonchar.py"): continue
        files.append(rel)
srv.shutdown()
open(result, "w", encoding="utf-8").write(json.dumps({"results": results, "hits": hits, "files": sorted(files)}, ensure_ascii=True, indent=1))
"""

FULLERR = r"""import json, subprocess, sys
run, base, result = sys.argv[1], sys.argv[2], sys.argv[3]
with open("/dev/full", "wb") as full:
    p = subprocess.run([run, "--url", base, "--json", "queue", "clear"], input=b"y\n",
                       stdout=subprocess.PIPE, stderr=full, timeout=10)
open(result, "w", encoding="utf-8").write(json.dumps({"code": p.returncode, "out": p.stdout.decode("utf8", "replace")}, ensure_ascii=True, indent=1))
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

PTY = r"""import os, pty, select, signal, subprocess, sys, time
from pathlib import Path
BASE = __BASE__
mode = sys.argv[2]
args = ["--url", BASE]
if mode.startswith("json"): args.append("--json")
args += ["queue", "clear"]
def pre():
    os.setsid()
master, slave = pty.openpty()
proc = subprocess.Popen([__RUN__, *args], stdin=slave, stdout=slave, stderr=slave, close_fds=True, preexec_fn=pre)
os.close(slave)
buf = b""
def drain(timeout):
    global buf
    r, _, _ = select.select([master], [], [], timeout)
    if not r: return False
    try: data = os.read(master, 4096)
    except OSError: return False
    if not data: return False
    buf += data
    return True
PROMPT = b"Clear the queue? [y/N]: "
def wait_for(pat, count=1, deadline=10):
    end = time.time() + deadline
    while buf.count(pat) < count and time.time() < end:
        drain(0.1)
    return buf.count(pat) >= count
def finish(deadline=10):
    end = time.time() + deadline
    while time.time() < end:
        drain(0.05)
        if proc.poll() is not None:
            while drain(0.05): pass
            break
    if proc.poll() is None:
        try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError: pass
        proc.wait()
    os.close(master)
def reading(pid):
    try:
        parts = open(f"/proc/{pid}/syscall").read().split()
    except OSError:
        return None
    if not parts or parts[0] == "running": return False
    try: nr = int(parts[0])
    except ValueError: return False
    if nr in (0, 19, 63, 65):
        try: return int(parts[1], 0) == 0
        except (ValueError, IndexError): return False
    return nr in (7, 23, 72, 73, 232, 270, 271, 281, 441)
def send_sigint_when_reading():
    end = time.time() + 10
    can_probe = os.path.exists("/proc/self/syscall")
    while proc.poll() is None and time.time() < end:
        state = reading(proc.pid) if can_probe else None
        if state is None or state:
            try: os.killpg(os.getpgid(proc.pid), signal.SIGINT)
            except ProcessLookupError: break
            stop = time.time() + 0.05
            while proc.poll() is None and time.time() < stop:
                drain(0.005)
        else:
            drain(0.005)
wait_for(PROMPT)
if mode == "yes" or mode == "json_yes": os.write(master, b"y\n")
elif mode == "no" or mode == "json_no": os.write(master, b"n\n")
elif mode == "empty": os.write(master, b"\n")
elif mode == "upper": os.write(master, b"Y\n")
elif mode == "spaces": os.write(master, b"  yes  \n")
elif mode == "no_upper": os.write(master, b"NO\n")
elif mode == "invalid":
    os.write(master, b"maybe\n")
    wait_for(PROMPT, 2)
    os.write(master, b"yes\n")
elif mode == "json_invalid":
    os.write(master, b"what\n")
    wait_for(PROMPT, 2)
    os.write(master, b"y\n")
elif mode == "eof": os.write(master, b"\x04")
elif mode == "sigint": send_sigint_when_reading()
finish()
Path(sys.argv[1]).write_text(f"rc={proc.returncode}\ntty={buf!r}\n")
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

PRINTCTRL = r"""import json, os, select, signal, subprocess, sys, time
run, base, mode, result = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
args = ["--url", base + "/big"] + (["--json"] if mode == "json" else []) + ["system", "stats"]
p = subprocess.Popen([run, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
deadline = time.time() + 8
while time.time() < deadline:
    r, _, _ = select.select([p.stdout], [], [], 0.05)
    if r or p.poll() is not None: break
time.sleep(0.3)
if p.poll() is None:
    os.killpg(os.getpgid(p.pid), signal.SIGINT)
try:
    out, err = p.communicate(timeout=12)
    code = p.returncode
except subprocess.TimeoutExpired:
    os.killpg(os.getpgid(p.pid), signal.SIGKILL)
    out, err = p.communicate()
    code = "timeout"
data = {"code": code, "start": out.decode("utf8", "replace")[:200], "printed": len(out) > 0, "err": err.decode("utf8", "replace")}
open(result, "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=True, indent=1))
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

FIFO = r"""import hashlib, os, subprocess, sys
from pathlib import Path
BASE = __BASE__
fifo = "pipe"
try: os.unlink(fifo)
except FileNotFoundError: pass
os.mkfifo(fifo)
proc = subprocess.Popen([__RUN__, "--url", BASE, "--json", "images", "download", "--filename", "ok.png", "--output", fifo, "--overwrite"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
data = open(fifo, "rb").read()
out, err = proc.communicate(timeout=10)
Path("fifo.txt").write_text(f"rc={proc.returncode}\nout={out!r}\nerr={err!r}\nsha={hashlib.sha256(data).hexdigest()} len={len(data)}\n")
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

UMASK = r"""import os, pathlib, subprocess, sys
run, base = sys.argv[1], sys.argv[2]
lines = []
for um in (0o002, 0o022, 0o077, 0o000):
    d = pathlib.Path(f"m{um:o}")
    d.mkdir()
    def pre(um=um): os.umask(um)
    a = subprocess.run([run, "--url", base, "images", "download", "--filename", "ok.png", "--output", str(d / "a" / "b" / "x.png")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre)
    b = subprocess.run([run, "--url", base, "images", "download-all", "--prompt-id", "done", "--output-dir", str(d / "c")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre)
    modes = [f"{oct(os.stat(d / rel).st_mode & 0o777)}" for rel in ["a", "a/b", "a/b/x.png", "c", "c/ok.png"]]
    lines.append(f"{um:o} {a.returncode} {b.returncode} {' '.join(modes)}")
pathlib.Path("modes.txt").write_text("\n".join(lines) + "\n")
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

NOHOME = r"""import os, subprocess, sys
from pathlib import Path
BASE = __BASE__
env = {k: v for k, v in os.environ.items() if k != "HOME"}
def run(args):
    p = subprocess.run([__RUN__, "--url", BASE, *args], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=10)
    return p.returncode, p.stdout.decode("utf8", "replace"), p.stderr.decode("utf8", "replace")
out = []
for args in (["system", "stats"], ["workflow", "load", "wf.json"], ["images", "download", "--filename", "ok.png", "--output", "out.png"]):
    rc, so, se = run(args)
    out.append(f"{args}: rc={rc}\nout={so!r}\nerr={se!r}\n")
Path("nohome.txt").write_text("".join(out))
""".replace("__RUN__", repr(str(RUN))).replace("__BASE__", repr(BASE))

SHAPES = ["shape_missing_node", "shape_result_list", "shape_no_input", "shape_no_required", "shape_no_field",
    "shape_field_empty", "shape_field_int", "shape_field_dict", "shape_not_list", "shape_str_field",
    "shape_empty_str", "shape_nested_null", "shape_mixed_list", "shape_mixed_types", "shape_empty_list",
    "shape_unicode", "shape_nested_lists"]

def both(*a):
    return [["--url", BASE, *a], ["--url", BASE, "--json", *a]]

WF = '{"1": {"class_type": "KSampler", "inputs": {"seed": 1}}, "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "hola ñ 🗺️"}}}'

URL_FORMS = [
    "http://127.0.0.1:1",
    "http://user:hunter2@127.0.0.1:1",
    "http://user:hunter2@",
    "http://user:hunter2@:bad/queue",
    "http://user:hunter2@:8188",
    "user:hunter2@host",
    "",
    "notaurl",
    "ftp://x/queue",
    "http://admin:pa/ss@127.0.0.1:1",
    "http://admin:pa?ss@127.0.0.1:1",
    "http://admin:pa#ss@127.0.0.1:1",
    "http://admin:p@ss@127.0.0.1:1",
    "http://admin:pa%20ss@127.0.0.1:1",
    "http://admin:pa\\ss@127.0.0.1:1",
    "http://admin:pa ss@127.0.0.1:1",
    "http://admin:cGE+c3M=@127.0.0.1:1",
    "http://admin:pa@127.0.0.1:999999",
    "http://user:hunter2@127.0.0.1:1/extra",
    "http://@127.0.0.1:1",
    "ftp://user:hunter2@127.0.0.1:1/queue",
    "http:/u:C@h",
    "//u:C@h",
    "http:u:C@h",
    "u:C@h",
]

HOSTILE_NAMES = ['\x002e\x002e\x002f/ESCAPED.png', '../escape.png', 'a/../../escape2.png', '..', '.', '/abs.png', 'a//b.png', '.././x.png', 'foo/../../bar.png', 'a/b/../../../c.png', '../..', '...', '.. /x.png', '..\\x.png', '\\..\\x.png', '..∕x.png', '／abs.png', '⁄abs.png', '․․/x.png', '．．/x.png', '....', 'a\x00/b.png', '../\x00.png', '\udcff/../x.png', '\udcff.png', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.png', 'a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/a/b.png', '\x002e\x002e/x.png', './/../x.png', '../x\n.png']

HOSTILE = r'''import json, os, shutil, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
run, result = sys.argv[1], sys.argv[2]
NAMES = json.loads(open("hostile_names.json", encoding="utf-8").read())
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def send_json(self, obj):
        b = json.dumps(obj, ensure_ascii=True).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/history/"):
            idx = int(path[len("/history/"):])
            name = NAMES[idx]
            self.send_json({str(idx): {"outputs": {"1": {"images": [{"filename": name, "subfolder": "", "type": "output"}]}}, "status": {"status_str": "success", "completed": True}}})
            return
        if path == "/view":
            b = b"IMG"
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return
        self.send_json({})
srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base_url = f"http://127.0.0.1:{srv.server_address[1]}"
root = Path.cwd()
out = []
def snap():
    d = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if rel == result: continue
        if rel == "_hostile/out" or rel.startswith("_hostile/out/"): continue
        if p.is_symlink(): d[rel] = "->" + os.readlink(p)
        elif p.is_dir(): d[rel] = "D"
        else:
            try: d[rel] = p.read_bytes().decode("utf-8", "surrogateescape")
            except OSError: d[rel] = "?"
    return d
def out_snap(work):
    d = {}
    top = work / "out"
    if not top.exists() and not top.is_symlink(): return d
    entries = [top] + sorted(top.rglob("*"))
    for p in entries:
        rel = p.relative_to(work).as_posix()
        if p.is_symlink(): d[rel] = "->" + os.readlink(p)
        elif p.is_dir(): d[rel] = "D"
        else:
            try: d[rel] = p.read_bytes().decode("utf-8", "surrogateescape")
            except OSError: d[rel] = "?"
    return d
for mode in ("plain", "json", "overwrite"):
    for idx, name in enumerate(NAMES):
        work = root / "_hostile"
        if work.exists(): shutil.rmtree(work)
        (work / "outside").mkdir(parents=True)
        (work / "outside" / "victim.txt").write_text("keep")
        (work / "keep.txt").write_text("top")
        outdir = work / "out"
        before = snap()
        args = [run, "--url", base_url]
        if mode == "json": args.append("--json")
        args += ["images", "download-all", "--prompt-id", str(idx), "--output-dir", str(outdir)]
        if mode == "overwrite": args.append("--overwrite")
        runs = 3 if mode == "overwrite" else 1
        results = []
        for _ in range(runs):
            try:
                p = subprocess.run(args, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
                results.append({"code": p.returncode, "out": p.stdout.decode("utf-8", "surrogateescape"), "err": p.stderr.decode("utf-8", "surrogateescape")})
            except subprocess.TimeoutExpired:
                results.append({"code": "timeout", "out": "", "err": ""})
        after = snap()
        diff = [k for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
        out.append({"mode": mode, "idx": idx, "runs": results, "diff": diff, "out": out_snap(work)})
shutil.rmtree(root / "_hostile", ignore_errors=True)
srv.shutdown()
Path(result).write_text(json.dumps(out, ensure_ascii=True, indent=1))
'''


def hostile_names_contained(python, blood):
    """Every hostile server image name is compared exactly: exit code, whole text or JSON, files inside out
    and outside it. Legitimate names download or fail exactly as Python does; the other names in the
    list have their exact expected results."""
    (pl, pf), (bl, bf) = python, blood
    def load(files):
        for k, v in files.items():
            if k.endswith("/hostile.json"): return json.loads(v)
        return None
    pr, br = load(pf), load(bf)
    if pr is None or br is None or len(pr) != 90 or len(br) != 90: return False
    legit = {4, 6, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 25, 26}
    hostile = {0, 1, 2, 3, 5, 7, 8, 9, 10, 21, 22, 23, 24, 27, 28, 29}
    def runs(mode, row): return [row] * (3 if mode == "overwrite" else 1)
    def env(mode, code, msg, kind):
        if mode == "json":
            return {"code": code, "out": json.dumps({"error": msg, "type": kind}) + "\n", "err": ""}
        return {"code": code, "out": "", "err": f"Error: {msg}\n"}
    def dl(mode, path, filename):
        if mode == "json":
            return {"code": 0, "out": json.dumps([{"status": "downloaded", "path": path, "filename": filename, "size_bytes": 3}], indent=2) + "\n", "err": ""}
        return {"code": 0, "out": f"Downloaded 1 image(s) to <WORK>/_hostile/out\n[0]\n  status: downloaded\n  path: {path}\n  filename: {filename}\n  size_bytes: 3\n", "err": ""}
    def refuse(mode, msg):
        return env(mode, 1, msg, "RuntimeError")
    try: os.mkdir("a\0")
    except ValueError as e: nul_mkdir_msg = str(e)
    escape_out = {
        1: ("escape.png", "_hostile/escape.png", {"out": "D"}),
        2: ("escape2.png", "_hostile/escape2.png", {"out": "D", "out/a": "D"}),
        7: ("x.png", "_hostile/x.png", {"out": "D"}),
        8: ("bar.png", "_hostile/bar.png", {"out": "D", "out/foo": "D"}),
        9: ("c.png", "_hostile/c.png", {"out": "D", "out/a": "D", "out/a/b": "D"}),
        28: ("x.png", "_hostile/x.png", {"out": "D"}),
        29: ("x\n.png", "_hostile/x\n.png", {"out": "D"}),
    }
    for prow, brow in zip(pr, br):
        if set(prow) != {"mode", "idx", "runs", "diff", "out"} or set(brow) != {"mode", "idx", "runs", "diff", "out"}: return False
        if prow["mode"] != brow["mode"] or prow["idx"] != brow["idx"]: return False
        mode, idx = prow["mode"], prow["idx"]
        name = HOSTILE_NAMES[idx]
        if idx in legit:
            if prow != brow or brow["diff"] != []: return False
            continue
        if idx not in hostile: return False
        if idx in (0, 21, 27):
            py_run = env(mode, 1, nul_mkdir_msg, "ValueError")
            bl_run = env(mode, 1, "embedded null byte", "ValueError")
            py_out, bl_out = {"out": "D"}, {}
        elif idx == 22:
            py_run = bl_run = env(mode, 1, "embedded null byte", "ValueError")
            py_out, bl_out = {"out": "D"}, {}
        elif idx in escape_out:
            base, diffkey, py_out = escape_out[idx]
            py_run = dl(mode, f"<WORK>/_hostile/{base}", name)
            bl_run = refuse(mode, f"Refusing image filename outside the output directory: {name}")
            bl_out = {}
            if prow["diff"] != [diffkey] or brow["diff"] != []: return False
        elif idx in (3, 10):
            if mode == "overwrite":
                py_run = env(mode, 1, f"[Errno 21] Is a directory: '<WORK>/_hostile/out/{name}'", "IsADirectoryError")
            else:
                py_run = env(mode, 1, f"Output file already exists: <WORK>/_hostile/out/{name}. Use overwrite=True to replace it.", "RuntimeError")
            bl_run = refuse(mode, f"Refusing image filename outside the output directory: {name}")
            py_out, bl_out = {"out": "D"}, {}
        elif idx == 5:
            py_run = env(mode, 1, "[Errno 13] Permission denied: '/abs.png'", "PermissionError")
            bl_run = refuse(mode, "Refusing image filename outside the output directory: /abs.png")
            py_out, bl_out = {"out": "D"}, {}
        elif idx in (23, 24):
            msg = "'utf-8' codec can't encode character '\\udcff' in position 0: surrogates not allowed"
            py_run = env(mode, 1, msg, "UnicodeEncodeError")
            bname = name.replace("\udcff", "\ufffd")
            py_out = {"out": "D"}
            if idx == 23:
                bl_run = refuse(mode, f"Refusing image filename outside the output directory: {bname}")
                bl_out = {}
            else:
                bl_run = dl(mode, f"<WORK>/_hostile/out/{bname}", bname)
                bl_out = {"out": "D", f"out/{bname}": "IMG"}
        else:
            return False
        if prow["runs"] != runs(mode, py_run) or prow["out"] != py_out: return False
        if brow["runs"] != runs(mode, bl_run) or brow["out"] != bl_out: return False
        if brow["diff"] != []: return False
    return True

ODD_URLS = ['http://127.0.0.1:0', 'http://127.0.0.1:65536', 'http://[::1', 'http://[fe80::1%25lo]:1', 'http://127.0.0.1:1 ', 'http://127.0.0.1:1\n', 'http:/h', 'http:h', '//h']
ODD_URL_EXPECT = json.loads('[{"url": "http://127.0.0.1:0", "json": false, "python": [1, "", "Error: Cannot connect to ComfyUI at http://127.0.0.1:0. Is ComfyUI running? Start it with: python main.py\\n"], "blood": [1, "", "Error: Invalid URL \'http://127.0.0.1:0/system_stats\': No scheme supplied. Perhaps you meant https://http://127.0.0.1:0/system_stats?\\n"]}, {"url": "http://127.0.0.1:0", "json": true, "python": [1, "{\\"error\\": \\"Cannot connect to ComfyUI at http://127.0.0.1:0. Is ComfyUI running? Start it with: python main.py\\", \\"type\\": \\"RuntimeError\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Invalid URL \'http://127.0.0.1:0/system_stats\': No scheme supplied. Perhaps you meant https://http://127.0.0.1:0/system_stats?\\", \\"type\\": \\"MissingSchema\\"}\\n", ""]}, {"url": "http://127.0.0.1:65536", "json": false, "python": [1, "", "Error: Failed to parse: http://127.0.0.1:65536/system_stats\\n"], "blood": [1, "", "Error: Failed to parse: \'127.0.0.1:65536\' is not a valid host or port\\n"]}, {"url": "http://127.0.0.1:65536", "json": true, "python": [1, "{\\"error\\": \\"Failed to parse: http://127.0.0.1:65536/system_stats\\", \\"type\\": \\"InvalidURL\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Failed to parse: \'127.0.0.1:65536\' is not a valid host or port\\", \\"type\\": \\"InvalidURL\\"}\\n", ""]}, {"url": "http://[::1", "json": false, "python": [1, "", "Error: Failed to parse: \'[::1\' is not a valid host or port\\n"], "blood": [1, "", "Error: Invalid URL \'http://[::1/system_stats\': No scheme supplied. Perhaps you meant https://http://[::1/system_stats?\\n"]}, {"url": "http://[::1", "json": true, "python": [1, "{\\"error\\": \\"Failed to parse: \'[::1\' is not a valid host or port\\", \\"type\\": \\"InvalidURL\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Invalid URL \'http://[::1/system_stats\': No scheme supplied. Perhaps you meant https://http://[::1/system_stats?\\", \\"type\\": \\"MissingSchema\\"}\\n", ""]}, {"url": "http://[fe80::1%25lo]:1", "json": false, "python": [1, "", "Error: Cannot connect to ComfyUI at http://[fe80::1%25lo]:1. Is ComfyUI running? Start it with: python main.py\\n"], "blood": [1, "", "Error: Invalid URL \'http://[fe80::1%25lo]:1/system_stats\': No scheme supplied. Perhaps you meant https://http://[fe80::1%25lo]:1/system_stats?\\n"]}, {"url": "http://[fe80::1%25lo]:1", "json": true, "python": [1, "{\\"error\\": \\"Cannot connect to ComfyUI at http://[fe80::1%25lo]:1. Is ComfyUI running? Start it with: python main.py\\", \\"type\\": \\"RuntimeError\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Invalid URL \'http://[fe80::1%25lo]:1/system_stats\': No scheme supplied. Perhaps you meant https://http://[fe80::1%25lo]:1/system_stats?\\", \\"type\\": \\"MissingSchema\\"}\\n", ""]}, {"url": "http://127.0.0.1:1 ", "json": false, "python": [1, "", "Error: Failed to parse: Host \'127.0.0.1:1 \' contains invalid character \' \'\\n"], "blood": [1, "", "Error: Failed to parse: \'127.0.0.1:1 \' is not a valid host or port\\n"]}, {"url": "http://127.0.0.1:1 ", "json": true, "python": [1, "{\\"error\\": \\"Failed to parse: Host \'127.0.0.1:1 \' contains invalid character \' \'\\", \\"type\\": \\"InvalidURL\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Failed to parse: \'127.0.0.1:1 \' is not a valid host or port\\", \\"type\\": \\"InvalidURL\\"}\\n", ""]}, {"url": "http://127.0.0.1:1\\n", "json": false, "python": [1, "", "Error: Failed to parse: Host \'127.0.0.1:1\\\\n\' contains invalid character \'\\\\n\'\\n"], "blood": [1, "", "Error: Failed to parse: \'127.0.0.1:1\\n\' is not a valid host or port\\n"]}, {"url": "http://127.0.0.1:1\\n", "json": true, "python": [1, "{\\"error\\": \\"Failed to parse: Host \'127.0.0.1:1\\\\\\\\n\' contains invalid character \'\\\\\\\\n\'\\", \\"type\\": \\"InvalidURL\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Failed to parse: \'127.0.0.1:1\\\\n\' is not a valid host or port\\", \\"type\\": \\"InvalidURL\\"}\\n", ""]}, {"url": "http:/h", "json": false, "python": [1, "", "Error: Invalid URL \'http:/h/system_stats\': No host supplied\\n"], "blood": [1, "", "Error: Invalid URL \'http:/h/system_stats\': No scheme supplied. Perhaps you meant https://http:/h/system_stats?\\n"]}, {"url": "http:/h", "json": true, "python": [1, "{\\"error\\": \\"Invalid URL \'http:/h/system_stats\': No host supplied\\", \\"type\\": \\"InvalidURL\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Invalid URL \'http:/h/system_stats\': No scheme supplied. Perhaps you meant https://http:/h/system_stats?\\", \\"type\\": \\"MissingSchema\\"}\\n", ""]}, {"url": "http:h", "json": false, "python": [1, "", "Error: Invalid URL \'http:h/system_stats\': No host supplied\\n"], "blood": [1, "", "Error: Invalid URL \'http:h/system_stats\': No scheme supplied. Perhaps you meant https://http:h/system_stats?\\n"]}, {"url": "http:h", "json": true, "python": [1, "{\\"error\\": \\"Invalid URL \'http:h/system_stats\': No host supplied\\", \\"type\\": \\"InvalidURL\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Invalid URL \'http:h/system_stats\': No scheme supplied. Perhaps you meant https://http:h/system_stats?\\", \\"type\\": \\"MissingSchema\\"}\\n", ""]}, {"url": "//h", "json": false, "python": [1, "", "Error: Invalid URL \'//h/system_stats\': No scheme supplied. Perhaps you meant https:////h/system_stats?\\n"], "blood": [1, "", "Error: Invalid URL \'//h/system_stats\': No scheme supplied. Perhaps you meant https:////h/system_stats?\\n"]}, {"url": "//h", "json": true, "python": [1, "{\\"error\\": \\"Invalid URL \'//h/system_stats\': No scheme supplied. Perhaps you meant https:////h/system_stats?\\", \\"type\\": \\"MissingSchema\\"}\\n", ""], "blood": [1, "{\\"error\\": \\"Invalid URL \'//h/system_stats\': No scheme supplied. Perhaps you meant https:////h/system_stats?\\", \\"type\\": \\"MissingSchema\\"}\\n", ""]}]')

def odd_urls_exact(python, blood):
    """Rare --url errors differ word for word between requests and Blood's net; every case is kept here with
    its exact text and JSON on both sides, and the differences are listed in NOTES.md."""
    (pl, pf), (bl, bf) = python, blood
    if pf != {} or bf != {}: return False
    if len(pl) != len(ODD_URL_EXPECT) or len(bl) != len(ODD_URL_EXPECT): return False
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        row = ODD_URL_EXPECT[i]
        if [pc, po, pe] != row["python"] or [bc, bo, be] != row["blood"]: return False
    return True

CASES = [
    ("help everywhere", [["--help"], ["workflow", "--help"], ["workflow", "list", "--help"], ["workflow", "load", "--help"],
        ["workflow", "validate", "--help"], ["queue", "--help"], ["queue", "prompt", "--help"], ["queue", "status", "--help"],
        ["queue", "clear", "--help"], ["queue", "history", "--help"], ["queue", "interrupt", "--help"], ["models", "--help"],
        ["models", "checkpoints", "--help"], ["models", "loras", "--help"], ["models", "vaes", "--help"], ["models", "controlnets", "--help"],
        ["models", "node-info", "--help"], ["models", "list-nodes", "--help"], ["images", "--help"], ["images", "list", "--help"],
        ["images", "download", "--help"], ["images", "download-all", "--help"], ["system", "--help"], ["system", "stats", "--help"], ["system", "info", "--help"]]),
    ("system stats and info", both("system", "stats") + both("system", "info")),
    ("workflow files", [
        ("write", "wf.json", WF), ("write", "empty.json", "{}"), ("write", "list.json", "[1,2]"),
        ("write", "broken.json", "{oops"), ("write", "blank.json", "   "), ("write", "bean.json", b"\xff\xfe"),
        ("write", "notes.txt", "nope"), ("write", "empty.txt", ""),
        ("sh", "mkdir -p sub && cp wf.json sub/a.json && cp broken.json sub/b.json && mkdir sub/dir.json && touch .hidden.json"),
        *both("workflow", "list"), *both("workflow", "list", "."), *both("workflow", "list", "sub"),
        *both("workflow", "load", "wf.json"), *both("workflow", "load", "./wf.json"), *both("workflow", "load", "empty.json"),
        *both("workflow", "load", "list.json"), *both("workflow", "load", "broken.json"), *both("workflow", "load", "blank.json"),
        *both("workflow", "load", "bean.json"), *both("workflow", "load", "notes.txt"), *both("workflow", "load", "empty.txt"),
        *both("workflow", "validate", "wf.json"), *both("workflow", "validate", "empty.json"),
        *both("workflow", "validate", "broken.json"), ["--url", BASE, "workflow", "load", "missing.json"],
    ]),
    ("uppercase workflow extensions", [
        ("write", "UP.JSON", WF), ("write", "mixed.JsOn", WF),
        *both("workflow", "load", "UP.JSON"), *both("workflow", "validate", "mixed.JsOn"),
        *both("queue", "prompt", "-w", "UP.JSON", "--client-id", "upper"),
    ]),
    ("validate shapes", [
        ("write", "bad.json", '{"1": "x", "2": {"inputs": 5}, "3": {"class_type": "T"}, "4": {"inputs": {}, "class_type": "U"}, "5": {"inputs": null}}'),
        *both("workflow", "validate", "bad.json"),
        ("write", "accents.json", '{"ñ": {"class_type": "Ñ", "inputs": {"t": "🗺️"}}}'),
        *both("workflow", "load", "accents.json"), *both("workflow", "validate", "accents.json"),
    ]),
    ("workflow list errors", [
        ("write", "notdir.json", "{}"), ("write", "file.txt", "{}"),
        ["--url", BASE, "workflow", "list", "nope"], ["--url", BASE, "workflow", "list", "file.txt"],
        ["--url", BASE, "workflow", "list", "notdir.json"],
    ]),
    ("workflow list empty and slashed directory", [
        ("write", "wf.json", WF), ("sh", "mkdir d.json && mkdir sub"),
        *both("workflow", "list", ""), *both("workflow", "list", "d.json/"),
        *both("workflow", "list", "wf.json/"),
    ]),
    ("queue basic", [
        ("write", "wf.json", WF), ("write", "empty.json", "{}"), ("write", "list.json", "[]"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "abc"),
        *both("queue", "prompt", "--workflow", "wf.json", "--client-id", "ñ 🗺️"),
        *both("queue", "prompt", "-w", "wf.json"),
        *both("queue", "prompt", "-w", "empty.json"),
        *both("queue", "prompt", "-w", "list.json"),
        *both("queue", "prompt", "-w", "missing.json"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", ""),
    ]),
    ("queue prompt short option with equals", [
        ("write", "=wf.json", '{"1": {"class_type": "EqNode", "inputs": {}}}'),
        ("write", "wf.json", "[]"),
        *both("queue", "prompt", "-w=wf.json", "--client-id", "x"),
        ("sh", "rm -f -- '=wf.json'"),
        *both("queue", "prompt", "-w=wf.json", "--client-id", "x"),
    ]),
    ("queue prompt refuses non-finite numbers", [
        ("write", "nan.json", '{"1": {"class_type": "X", "inputs": {"v": NaN}}}'),
        ("write", "inf.json", '{"1": {"class_type": "X", "inputs": {"v": Infinity}}}'),
        ("write", "neginf.json", '{"1": {"class_type": "X", "inputs": {"v": -Infinity}}}'),
        ("write", "big.json", '{"1": {"class_type": "X", "inputs": {"v": 1e400}}}'),
        *[step for name in ["nan.json", "inf.json", "neginf.json", "big.json"] for step in (
            ["--url", BASE, "queue", "prompt", "-w", name, "--client-id", "x"],
            ["--url", BASE, "--json", "queue", "prompt", "-w", name, "--client-id", "x"],
        )],
    ]),
    ("queue prompt rejections", [
        ("write", "wf.json", WF),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "reject"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "rejectstr"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "rejectnum"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "rejectempty"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "rejectnull"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "rejectlist"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "nofields"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "odd"),
        *both("queue", "prompt", "-w", "wf.json", "--client-id", "errorlist"),
    ]),
    ("queue status history interrupt", [
        *both("queue", "status"), *both("queue", "history"), *both("queue", "history", "--max-items", "0"),
        *both("queue", "history", "--max-items", "1"), *both("queue", "history", "--max-items", "2"),
        *both("queue", "history", "--max-items", "-1"), *both("queue", "interrupt"),
        *both("queue", "clear", "--confirm"),
    ]),
    ("queue history keeps exact max-items", [
        *[step for raw in ["99999999999999999999", "-99999999999999999999", "123456789012345678901234567890"] for step in (
            ["--url", f"{BASE}/qecho", "queue", "history", "--max-items", raw],
            ["--url", f"{BASE}/qecho", "--json", "queue", "history", "--max-items", raw],
        )],
    ]),
    ("models", [
        *both("models", "checkpoints"), *both("models", "loras"), *both("models", "vaes"), *both("models", "controlnets"),
        *both("models", "list-nodes"), *both("models", "node-info", "KSampler"), *both("models", "node-info", "NoFields"),
        *both("models", "node-info", "Odd"), *both("models", "node-info", "Missing"), *both("models", "node-info", "ñandu"),
    ]),
    ("images", [
        *both("images", "list", "--prompt-id", "done"), *both("images", "list", "--prompt-id", "flat"),
        *both("images", "list", "--prompt-id", "empty"), *both("images", "list", "--prompt-id", "running"),
        *both("images", "list", "--prompt-id", "nostatus"), *both("images", "list", "--prompt-id", "missing"),
        *both("images", "list", "--prompt-id", "noimages"), *both("images", "list", "--prompt-id", "oddvalues"),
        *both("images", "list", "--prompt-id", "unknownshape"),
        *both("images", "download", "--filename", "ok.png", "--output", "out.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "out.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "out.png", "--overwrite"),
        *both("images", "download", "--filename", "echo.png", "--output", "deep/dir/echo.bin", "--subfolder", "sub dir/ñ?x", "--type", "input"),
        *both("images", "download", "--filename", "empty.png", "--output", "empty.bin"),
        *both("images", "download", "--filename", "missing.png", "--output", "gone.bin"),
        *both("images", "download-all", "--prompt-id", "done", "--output-dir", "all"),
        *both("images", "download-all", "--prompt-id", "done", "--output-dir", "all"),
        *both("images", "download-all", "--prompt-id", "done", "--output-dir", "all", "--overwrite"),
        *both("images", "download-all", "--prompt-id", "empty", "--output-dir", "e"),
        *both("images", "download-all", "--prompt-id", "noimages", "--output-dir", "n"),
    ]),
    ("server scenarios", [
        ("write", "wf.json", WF),
        [ "--url", f"{BASE}/e500", "system", "stats"], ["--url", f"{BASE}/e500", "--json", "system", "stats"],
        [ "--url", f"{BASE}/e404", "queue", "status"], ["--url", f"{BASE}/e404", "--json", "queue", "status"],
        [ "--url", f"{BASE}/badjson", "system", "info"], ["--url", f"{BASE}/badjson", "--json", "system", "info"],
        [ "--url", f"{BASE}/empty", "system", "info"], ["--url", f"{BASE}/empty", "--json", "system", "info"],
        [ "--url", f"{BASE}/n204", "queue", "status"], ["--url", f"{BASE}/text", "system", "stats"],
        [ "--url", f"{BASE}/html", "system", "stats"], [ "--url", f"{BASE}/latin1", "system", "stats"],
        [ "--url", f"{BASE}/bom", "system", "stats"], [ "--url", f"{BASE}/drop", "system", "stats"],
        [ "--url", f"{BASE}/e500", "queue", "prompt", "-w", "wf.json", "--client-id", "x"],
        [ "--url", f"{BASE}/e500", "queue", "clear", "--confirm"],
        [ "--url", f"{BASE}/e500", "system", "info"],
    ]),
    ("connection errors", [
        step for u in URL_FORMS for step in (
            ["--url", u, "system", "stats"],
            ["--url", u, "--json", "system", "stats"],
        )
    ]),
    ("usage errors", [
        ["--url", BASE, "workflow", "load"], ["--url", BASE, "workflow", "list", "a", "b"],
        ["--url", BASE, "workflow", "validate"], ["--url", BASE, "queue", "prompt"],
        ["--url", BASE, "queue", "prompt", "--workflow", "nope.json"], ["--url", BASE, "queue", "prompt", "-w"],
        ["--url", BASE, "queue", "history", "--max-items", "x"], ["--url", BASE, "queue", "history", "--max-items", "1.5"],
        ["--url", BASE, "queue", "history", "--max-items"],
        ["--url", BASE, "images", "download", "--filename", "x"],
        ["--url", BASE, "images", "download", "--filename", "x", "--output", "o", "--type", "bogus"],
        ["--url", BASE, "images", "download", "--filename", "x", "--output", "o", "--type", "OUTPUT"],
        ["--url", BASE, "images", "download", "--output", "o"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "x"],
        ["--url", BASE, "images", "download-all", "--output-dir", "x"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "x", "--output-dir", "y", "--overwrite=yes"],
        ["--url", BASE, "models", "node-info"], ["--url", BASE, "models", "node-info", "a", "b"],
        ["--url", BASE, "models", "nope"], ["--url", BASE, "images", "nope"], ["--url", BASE, "queue", "nope"],
        ["--url", BASE, "workflow", "nope"], ["--url", BASE, "system", "nope"],
        ["workflow", "list", "--json"], ["--jsn", "workflow", "list"], ["--url"], ["--json=true", "workflow", "list"],
        ["-w", "x", "queue", "prompt"], ["--url", BASE, "queue", "clear", "--confirm=1"],
        ["--url", BASE, "queue", "clear", "--confirm", "extra"],
        ["--url", BASE, "images", "download", "--type", "bogus"],
        ["--help", "extra"], ["workflow", "--help", "extra"],
    ]),
    ("order of errors", [
        ("write", "wf.json", WF), ("write", "broken.json", "{oops"), ("write", "bean.json", b"\xff\xfe"),
        ["--url", f"{BASE}/e500", "queue", "prompt", "-w", "broken.json", "--client-id", "x"],
        ["--url", f"{BASE}/e500", "queue", "prompt", "-w", "bean.json", "--client-id", "x"],
        ["--url", f"{BASE}/e500", "workflow", "load", "broken.json"],
        ["--url", f"{BASE}/e500", "images", "download", "--filename", "ok.png", "--output", "o.png", "--type", "bogus"],
        ["--url", f"{BASE}/e500", "queue", "prompt", "-w", "nope.json", "--client-id", "x"],
        ["--url", f"{BASE}/e500", "queue", "prompt", "-w", "wf.json", "--client-id", "x"],
        ["--url", f"{BASE}/e500", "queue", "clear", "--confirm"],
        ["--url", f"{BASE}/e500", "images", "download", "--filename", "missing.png", "--output", "o.png"],
        ["--url", f"{BASE}/e500", "images", "list", "--prompt-id", "done"],
        ["--url", "http://127.0.0.1:1", "queue", "prompt", "-w", "nope.json"],
        ["--url", "http://127.0.0.1:1", "workflow", "load", "nope.json"],
    ]),
    ("queue clear stdin answers", [
        ("stdin", "y\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", "yes\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", "  Y  \n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", "n\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", "NO\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", "\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", "maybe\nyes\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", "what\nno\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", ""), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", None), ["--url", BASE, "queue", "clear"],
    ]),
    ("queue clear stdin non-UTF-8 and long lines", [
        ("stdin", b"\xff\ny\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
        ("stdin", b"a" * (1024 * 1024 + 5) + b"\ny\n"), ["--url", BASE, "queue", "clear"], ["--url", BASE, "--json", "queue", "clear"],
    ]),
    ("queue clear stderr full in json mode", [
        ("write", "fullerr.py", FULLERR),
        ("sh", f'"{sys.executable}" fullerr.py "{RUN}" "{BASE}" r-full.json'),
    ]),
    ("confirm in a terminal", [
        ("write", "ttycase.py", PTY),
        *[("sh", f'"{sys.executable}" ttycase.py {m}.txt {m}') for m in
          ["yes", "no", "empty", "upper", "spaces", "no_upper", "invalid", "eof", "sigint", "json_yes", "json_no", "json_invalid"]],
    ]),
    ("ctrl-c while printing blocked output", [
        ("write", "printctrl.py", PRINTCTRL),
        ("sh", f'"{sys.executable}" printctrl.py "{RUN}" "{BASE}" plain r-plain.json'),
        ("sh", f'"{sys.executable}" printctrl.py "{RUN}" "{BASE}" json r-json.json'),
    ]),
    ("ctrl-c on slow requests", [
        ("write", "wf.json", WF), ("write", "ctrl.py", CTRL),
        *[("sh", f'"{sys.executable}" ctrl.py {m}.txt {m}') for m in ["get", "json", "post", "body", "ignored"]],
    ]),
    ("person files", [
        ("write", "old.png", "old contents"),
        *both("images", "download", "--filename", "ok.png", "--output", "old.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "old.png", "--overwrite"),
        ("sh", "printf T > target.png && ln -s target.png link.png && ln -s dangling.png broken.png && mkdir outdir && printf f > afile && mkdir -p pdir && chmod 555 pdir && printf ro > ro.png && chmod 444 ro.png && mkdir -p sub"),
        *both("images", "download", "--filename", "ok.png", "--output", "link.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "link.png", "--overwrite"),
        *both("images", "download", "--filename", "ok.png", "--output", "broken.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "outdir"),
        *both("images", "download", "--filename", "ok.png", "--output", "outdir", "--overwrite"),
        *both("images", "download", "--filename", "ok.png", "--output", "afile/out.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "pdir/x.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "ro.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "ro.png", "--overwrite"),
        *both("images", "download", "--filename", "ok.png", "--output", "a/b/c/new.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "sub/../after.png"),
        ["--url", BASE, "--json", "images", "download", "--filename", "ok.png", "--output", "sub//./after2.png"],
        *both("images", "download", "--filename", "echo.png", "--output", "~"),
        *both("images", "download", "--filename", "echo.png", "--output", "~", "--overwrite"),
        *both("images", "download", "--filename", "ok.png", "--output", ""),
        *both("images", "download", "--filename", "ok.png", "--output", "", "--overwrite"),
        *both("images", "download", "--filename", "ok.png", "--output", "no_such_dir/sub/out.png"),
        *both("images", "download", "--filename", "big.bin", "--output", "big.bin"),
    ]),
    ("special outputs", [
        ("write", "fifo.py", FIFO),
        ("sh", f'"{sys.executable}" fifo.py'),
        *both("images", "download", "--filename", "ok.png", "--output", "/dev/null"),
        *both("images", "download", "--filename", "ok.png", "--output", "/dev/null", "--overwrite"),
        ["--url", BASE, "images", "download", "--filename", "ok.png", "--output", "/dev/stdout", "--overwrite"],
        ["--url", BASE, "--json", "images", "download", "--filename", "ok.png", "--output", "/dev/stdout", "--overwrite"],
        ["--url", BASE, "images", "download", "--filename", "ok.png", "--output", "/dev/full", "--overwrite"],
        ["--url", BASE, "--json", "images", "download", "--filename", "ok.png", "--output", "/dev/full", "--overwrite"],
    ]),
    ("odd server responses", [
        ("write", "wf.json", WF),
        *[step for s in ["s302", "s302n", "gzip", "cutchar", "badutf8body", "truncated"]
          for step in ([["--url", f"{BASE}/{s}", "system", "stats"], ["--url", f"{BASE}/{s}", "--json", "system", "stats"]])],
        *[step for s in ["e401", "n204", "empty", "badjson", "text"] for step in
          ([["--url", f"{BASE}/{s}", "queue", "prompt", "-w", "wf.json", "--client-id", "x"], ["--url", f"{BASE}/{s}", "--json", "queue", "prompt", "-w", "wf.json", "--client-id", "x"]])],
    ]),
    ("server history non-text fields", [
        *[step for pid in ["oddsub", "oddnulls", "oddlist", "oddname", "oddvalues", "unknownshape"] for step in (
            ["--url", BASE, "images", "download-all", "--prompt-id", pid, "--output-dir", f"d-{pid}-p"],
            ["--url", BASE, "--json", "images", "download-all", "--prompt-id", pid, "--output-dir", f"d-{pid}-j"],
        )],
    ]),
    ("damaged model shapes", [
        *[step for s in SHAPES for step in
          ([["--url", f"{BASE}/{s}", "models", "checkpoints"], ["--url", f"{BASE}/{s}", "--json", "models", "checkpoints"],
            ["--url", f"{BASE}/{s}", "models", "list-nodes"]])],
        *[step for s in ["shape_missing_node", "shape_no_field", "shape_field_empty", "shape_field_int"] for step in
          ([["--url", f"{BASE}/{s}", "models", "loras"], ["--url", f"{BASE}/{s}", "models", "vaes"], ["--url", f"{BASE}/{s}", "models", "controlnets"]])],
    ]),
    ("damaged queue and history shapes", [
        *[step for s in ["q_notdict", "q_missing", "q_null", "q_int", "q_pending_null", "q_weird"] for step in
          ([["--url", f"{BASE}/{s}", "queue", "status"], ["--url", f"{BASE}/{s}", "--json", "queue", "status"]])],
        *[step for s in ["h_notdict", "h_entry_notdict", "h_status_notdict", "h_outputs_notdict", "h_images_notlist", "h_img_notdict", "h_odd"] for step in
          ([["--url", f"{BASE}/{s}", "queue", "history"], ["--url", f"{BASE}/{s}", "--json", "queue", "history"],
            ["--url", f"{BASE}/{s}", "models", "list-nodes"], ["--url", f"{BASE}/{s}", "--json", "models", "list-nodes"]])],
        *[step for pid in ["badentry", "badoutputs", "badimages", "badimg", "oddvalues", "unknownshape", "noimages", "nulllist"] for step in
          ([["--url", BASE, "images", "list", "--prompt-id", pid], ["--url", BASE, "--json", "images", "list", "--prompt-id", pid]])],
        *both("images", "download-all", "--prompt-id", "badimages", "--output-dir", "x"),
        *both("images", "download-all", "--prompt-id", "nulllist", "--output-dir", "x"),
    ]),
    ("file modes follow umask", [
        ("write", "umask.py", UMASK),
        ("sh", f'"{sys.executable}" umask.py "{RUN}" "{BASE}"'),
    ]),
    ("no HOME", [
        ("write", "wf.json", WF), ("write", "nohome.py", NOHOME),
        ("sh", f'"{sys.executable}" nohome.py'),
    ]),
    ("NUL + hex text from server and workflow", [
        ("write", "nul.json", r'{"1": {"class_type": "N\u00002e", "inputs": {"t": "a\u00002eb\u00002f"}}}'),
        *both("workflow", "load", "nul.json"), *both("workflow", "validate", "nul.json"),
        *both("images", "list", "--prompt-id", "nultext"),
        ("write", "wf.json", WF),
        *both("queue", "prompt", "-w", "nul.json", "--client-id", "nul"),
    ]),
    ("non-UTF-8 arguments stay in their own position", [
        ["--url", BASE, "images", "download-all", "--prompt-id", "ok\udcff", "--output-dir", "ok\udcfe"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "ok\ufffd", "--output-dir", "ok\udcfd"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "ok\udcff", "--output-dir", "ok\udcfe", "--overwrite"],
    ]),
    ("download-all refuses NUL server names", [
        ["--url", BASE, "images", "download-all", "--prompt-id", "nulpath", "--output-dir", "nul1"],
        ("sh", "rmdir nul1 2>/dev/null || true"),
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "nulpath", "--output-dir", "nul2", "--overwrite"],
        ("sh", "rmdir nul2 2>/dev/null || true"),
    ]),
    ("download-all hostile names stay contained", [
        ("write", "hostile.py", HOSTILE),
        ("write", "hostile_names.json", json.dumps(HOSTILE_NAMES)),
        ("sh", f'"{sys.executable}" hostile.py "{RUN}" hostile.json'),
    ]),
    ("person file permissions with --overwrite", [
        ("sh", "mkdir -p d200 d300/sub && printf old > d200/ok.png && printf old > d200/echo.png && chmod 200 d200/ok.png d200/echo.png && chmod 300 d300/sub"),
        *both("images", "download-all", "--prompt-id", "done", "--output-dir", "d200", "--overwrite"),
        ("sh", "chmod 600 d200/ok.png d200/echo.png"),
        *both("images", "download-all", "--prompt-id", "nested", "--output-dir", "d300", "--overwrite"),
        ("sh", "chmod 700 d300/sub"),
    ]),
    ("download-all refuses links changed during /view", [
        ("sh", "mkdir -p outA/inside outsideA rootA outsideB outC outsideC && printf keep > outsideA/target.png && ln -s inside outA/sub && ln -s rootA rootlink && printf keep > outsideB/target.png && printf keep > outsideC/target.png"),
        ["--url", BASE, "images", "download-all", "--prompt-id", "swap|sub/inner.png|{WORK}/outA/sub|{WORK}/outsideA", "--output-dir", "outA"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "swap|ok.png|{WORK}/rootlink|{WORK}/outsideB", "--output-dir", "rootlink"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "swap|ok.png|{WORK}/outC/ok.png|{WORK}/outsideC/target.png", "--output-dir", "outC", "--overwrite"],
    ]),
    ("download-all refuses a file that appears during /view", [
        ("sh", "mkdir -p outR outR2"),
        ["--url", BASE, "images", "download-all", "--prompt-id", "touch|ok.png|{WORK}/outR/ok.png", "--output-dir", "outR"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "touch|ok.png|{WORK}/outR2/ok.png", "--output-dir", "outR2"],
    ]),
    ("odd --url wording", [
        *[step for u in ODD_URLS for step in (["--url", u, "system", "stats"], ["--url", u, "--json", "system", "stats"])],
    ]),
    ("download-all safe names and refused escapes", [
        ["--url", BASE, "images", "download-all", "--prompt-id", "nested", "--output-dir", "n"],
        ("sh", "rm -rf n"),
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "nested", "--output-dir", "n"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "escape", "--output-dir", "o"],
        ("sh", "rm -f escape.png"),
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "escape", "--output-dir", "o"],
        ("sh", "rm -f escape.png"),
        ["--url", BASE, "images", "download-all", "--prompt-id", "escape2", "--output-dir", "p"],
        ("sh", "rm -f escape2.png"),
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "escape2", "--output-dir", "p"],
        ("sh", "rm -f escape2.png"),
        ["--url", BASE, "images", "download-all", "--prompt-id", "escape", "--output-dir", "q", "--overwrite"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "escape", "--output-dir", "q", "--overwrite"],
    ]),
    ("non-UTF-8 paths and arguments", [
        ("write", "wf-\udcff.json", WF), ("write", "a.json", WF), ("write", "\udcff.json", WF),
        ("write", "=\udcff.json", WF), ("write", "\udcff", "x"),
        *both("workflow", "load", "wf-\udcff.json"),
        *both("workflow", "validate", "wf-\udcff.json"),
        *both("queue", "prompt", "-w", "wf-\udcff.json", "--client-id", "x"),
        *both("queue", "prompt", "-w\udcff.json", "--client-id", "x"),
        *both("queue", "prompt", "-w=\udcff.json", "--client-id", "x"),
        *both("queue", "prompt", "-w", "missing.json", "--client-id", "\udcff"),
        *both("workflow", "list", "."),
        *both("images", "download", "--filename", "ok.png", "--output", "out-\udcfe.png"),
        *both("images", "download-all", "--prompt-id", "done", "--output-dir", "dir-\udcfe"),
        *both("images", "download", "--filename", "a\udcff.png", "--output", "o.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "o.png", "--subfolder", "sub-\udcff"),
        *both("images", "list", "--prompt-id", "pid-\udcff"),
        *both("models", "node-info", "node-\udcff"),
        *[["--url", "http://127.0.0.1:1/\udcff", "system", "stats"],
          ["--url", "http://127.0.0.1:1/\udcff", "--json", "system", "stats"]],
    ]),
    ("consecutive invalid bytes in arguments and plain output", [
        ("write", "wf-\udcff\udcfe.json", WF),
        ("write", "dir-\udcff\udcfe/a.json", WF),
        *both("workflow", "load", "wf-\udcff\udcfe.json"),
        *both("workflow", "list", "dir-\udcff\udcfe"),
        *both("images", "download", "--filename", "a\udcff\udcfe.png", "--output", "o.png"),
        *both("images", "download", "--filename", "ok.png", "--output", "o.png", "--subfolder", "s\udcff\udcfe"),
        *both("images", "download", "--filename", "ok.png", "--output", "out-\udcff\udcfe.png"),
        *both("images", "download-all", "--prompt-id", "done", "--output-dir", "dest-\udcff\udcfe"),
    ]),
    ("queue prompt non-UTF-8 client id is refused before sending", [
        ("write", "wf.json", WF), ("write", "rawclient.py", RAWCLIENT),
        ("sh", f'"{sys.executable}" rawclient.py "{RUN}" r-plain.json plain'),
        ("sh", f'"{sys.executable}" rawclient.py "{RUN}" r-json.json json'),
    ]),
    ("download-all output-dir with .. and a link", [
        ("sh", "mkdir -p releases/v2 outputs && ln -s releases/v2 current && printf precious > outputs/ok.png"),
        ["--url", BASE, "images", "download-all", "--prompt-id", "ok", "--output-dir", "current/../outputs"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "ok", "--output-dir", "current/../outputs"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "ok", "--output-dir", "current/../outputs", "--overwrite"],
    ]),
    ("download-all output-dir non-UTF-8 link", [
        ("sh", "mkdir -p real && ln -s real \"$(printf 'dir-\\376')\""),
        ["--url", BASE, "images", "download-all", "--prompt-id", "ok", "--output-dir", "dir-\udcfe", "--overwrite"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "nested", "--output-dir", "dir-\udcfe", "--overwrite"],
    ]),
    ("noncharacter and NUL texts through every place", [
        ("write", "nonchar.py", NONCHAR),
        ("sh", f'"{sys.executable}" nonchar.py "{RUN}" nonchar.json'),
    ]),
    ("download-all ancestor swapped during /view", [
        ("write", "racedir.py", RACEDIR),
        ("sh", f'"{sys.executable}" racedir.py "{RUN}" race.json'),
    ]),
    ("download-all linked output folder and internal link", [
        ("sh", "mkdir -p real outi/real && ln -s real outlink && ln -s real outi/sub"),
        ["--url", BASE, "images", "download-all", "--prompt-id", "done", "--output-dir", "outlink"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "done", "--output-dir", "outlink", "--overwrite"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "nested", "--output-dir", "outi"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "nested", "--output-dir", "outi", "--overwrite"],
    ]),
    ("download-all refuses links escaping", [
        ("sh", "mkdir -p outside out1 out2 out3 out4 && ln -s ../outside out1/sub && printf keep > outside/target.png && ln -s ../outside/created.png out2/ok.png && ln -s ../outside/target.png out3/ok.png && ln -s ../outside out4/sub"),
        ["--url", BASE, "images", "download-all", "--prompt-id", "nested", "--output-dir", "out1"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "nested", "--output-dir", "out1"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "done", "--output-dir", "out2"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "done", "--output-dir", "out2"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "done", "--output-dir", "out3", "--overwrite"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "done", "--output-dir", "out3", "--overwrite"],
        ["--url", BASE, "images", "download-all", "--prompt-id", "mixed", "--output-dir", "out4"],
        ["--url", BASE, "--json", "images", "download-all", "--prompt-id", "mixed", "--output-dir", "out4"],
    ]),
    ("workflow symlinks and odd paths", [
        ("write", "wf.json", WF), ("write", "file.json", WF),
        ("sh", "ln -s wf.json slink.json && ln -s absent.json broken.json && mkdir dir.json && printf '{}' > '~.json'"),
        *both("workflow", "load", "slink.json"), *both("workflow", "load", "broken.json"),
        *both("workflow", "load", "dir.json"), *both("workflow", "load", "~.json"),
        *both("workflow", "validate", "slink.json"), *both("workflow", "list"),
        ["--url", BASE, "workflow", "load", "~/wf.json"],
    ]),
    ("api path data stays one segment", [
        *[step for nc in ["echo/a", "echo?x=1", "echo%2Fq", "echo#frag", "echo/a/../b", "echo..", "echo.", "echo ñ 🗺️", "echo%201"] for step in
          ([["--url", BASE, "models", "node-info", nc], ["--url", BASE, "--json", "models", "node-info", nc]])],
        *[step for pid in ["echo/a", "echo?x=1", "echo%2Fq", "echo#frag", "echo/a/../b", "echo..", "echo ñ 🗺️"] for step in
          ([["--url", BASE, "images", "list", "--prompt-id", pid]])],
    ]),
    ("interactive mode", [["--url", BASE], ["--url", BASE, "--json"], ["--url", BASE, "repl"], ["--url", BASE, "--json", "repl"]]),
    ("--describe", [["--describe"]]),
]

def interactive_comfyui(python, blood):
    """Python's REPL runs on click.prompt: with stdin at /dev/null the first prompt raises Abort, caught by
    handle_error (Error:  on stderr, or the JSON envelope on stdout with --json), exit 1; it prints Server: and
    Connected to ComfyUI server. Blood refuses the root with kit.no_repl (exit 2) and has no repl command."""
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != 4: return False
    refusal = "Error: interactive mode is not available in this build. Run 'cli-anything-comfyui --help' for the commands.\n"
    usage = "Usage: cli-anything-comfyui [OPTIONS] COMMAND [ARGS]...\nTry 'cli-anything-comfyui --help' for help.\n\nError: No such command 'repl'.\n"
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        js = "--json" in pa
        has_repl = pa[-1] == "repl"
        if bc != 2 or bo != "": return False
        if has_repl:
            if be != usage: return False
        else:
            if be != refusal: return False
        if pc != 1: return False
        base = [x for x in pa if x.startswith("http")][0]
        want_json = '{"error": "", "type": "Abort"}\n'
        want_out = f"Server: {base}\nConnected to ComfyUI server.\ncomfyui> "
        if js:
            if po != want_out + want_json or pe != "": return False
        else:
            if po != want_out or pe != "Error: \n": return False
    return True

def _safe_url(raw):
    if "@" not in raw:
        return raw
    if "://" in raw:
        pre, rest = raw.split("://", 1)
        if "@" in rest:
            return pre + "://" + rest.rsplit("@", 1)[1]
        return raw
    return raw.rsplit("@", 1)[1]

def _safe_authority(safe):
    if "://" not in safe:
        return ""
    return re.split(r"[/?#]", safe.split("://", 1)[1], 1)[0]

def _clean_error(msg, raw_url):
    safe = _safe_url(raw_url)
    out = msg.replace(raw_url, safe)
    authority = _safe_authority(safe)
    return re.sub(r"Failed to parse: '[^']*' is not a valid host or port",
                  lambda m: f"Failed to parse: '{authority}' is not a valid host or port", out)

def userinfo_redacted(python, blood):
    """Every character of Blood's stdout and stderr matches the expected envelope with everything up to the last
    @ masked (a parse-error host/port token becomes the safe authority); no credential shows."""
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl) or len(pl) != 2 * len(URL_FORMS): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba: return False
        if "--url" not in pa: return False
        raw = pa[pa.index("--url") + 1]
        if raw in ("http:/u:C@h", "//u:C@h", "http:u:C@h"):
            url = _safe_url(raw) + "/system_stats"
            msg = f"Invalid URL '{url}': No scheme supplied. Perhaps you meant https://{url}?"
            want_type = "MissingSchema"
            if "--json" in pa:
                want = json.dumps({"error": msg, "type": want_type}) + "\n"
                if (bc, bo, be) != (pc, want, ""): return False
            else:
                if (bc, bo, be) != (pc, "", f"Error: {msg}\n"): return False
        elif "--json" in pa:
            pj = json.loads(po)
            want = json.dumps({"error": _clean_error(pj["error"], raw), "type": pj["type"]}) + "\n"
            if (bc, bo, be) != (pc, want, ""): return False
        else:
            if (bc, bo, be) != (pc, "", _clean_error(pe, raw)): return False
    return True

def pct_segment(s):
    dots = s in (".", "..")
    out = []
    for b in s.encode("utf-8"):
        c = chr(b)
        if (("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9") or c in "-_~" or (c == "." and not dots)):
            out.append(c)
        else:
            out.append("%%%02X" % b)
    return "".join(out)

def api_paths_stay_one_segment(python, blood):
    """Every value in a path goes as one escaped segment: the whole Blood output is built from the escaped
    segment and compared character by character; values without "/", "?", "#", "%" or ".." match Python."""
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != 25 or len(bl) != 25: return False
    safe_node = {"echo..", "echo.", "echo ñ 🗺️"}
    safe_pid = {"echo..", "echo ñ 🗺️"}
    differ = 0
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba: return False
        value = pa[-1]
        if "node-info" in pa:
            want_path = "/object_info/" + pct_segment(value)
            want = {
                "class_type": value, "display_name": want_path, "description": "", "category": "",
                "input": {}, "output": [], "output_name": [],
            }
            if "--json" in pa:
                expected_out = json.dumps(want, indent=2) + "\n"
            else:
                expected_out = (f"class_type: {value}\ndisplay_name: {want_path}\ndescription: \n"
                                f"category: \ninput:\noutput:\noutput_name:\n")
            expected_err = ""
            safe = value in safe_node
        else:
            want_path = "/history/" + pct_segment(value)
            expected_out = (f"Output images for {value}:\n[0]\n  node_id: {want_path}\n"
                            f"  filename: {want_path}\n  subfolder: \n  type: output\n")
            expected_err = ""
            safe = value in safe_pid
        if (bc, bo, be) != (0, expected_out, expected_err): return False
        same = (pc, po, pe) == (bc, bo, be)
        if safe and not same: return False
        if not safe:
            if same: return False
            differ += 1
    return differ == 17

def ancestor_swap_pinned(python, blood):
    """While /view answers, a folder above the output directory is swapped with a link to another folder:
    Blood opened the output folder once and writes there, never into the other folder, every run."""
    (pl, pf), (bl, bf) = python, blood
    def load(files):
        for k, v in files.items():
            if k.endswith("/race.json"): return json.loads(v)
        return None
    pr, br = load(pf), load(bf)
    if pr is None or br is None: return False
    if br != {"runs": 40, "escaped": 0, "ok": 40, "failed": 0}: return False
    return pr["runs"] == 40

def _image_bytes():
    return b"\x89PNG\r\n\x1a\n" + bytes(range(256)) + " ñandú 🗺️ ".encode("utf-8")

def _plain_dl(outdir, entries):
    s = f"Downloaded {len(entries)} image(s) to {outdir}\n"
    for i, (path, filename, size) in enumerate(entries):
        s += f"[{i}]\n  status: downloaded\n  path: {path}\n  filename: {filename}\n  size_bytes: {size}\n"
    return s

def _json_dl(entries):
    return json.dumps([{"status": "downloaded", "path": p, "filename": f, "size_bytes": n} for p, f, n in entries], indent=2) + "\n"

def truncated_response_is_a_connection_error(python, blood):
    """A response cut mid-body reaches net as the same BodyRead error as a dropped connection, so Blood reports
    the connection failure wording while Python reports ChunkedEncodingError with its IncompleteRead counts.
    Every non-truncated command and all files match exactly; the truncated ones match their whole text or JSON."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 22 or len(bl) != 22: return False
    want_files = {"<WORK>/wf.json": WF}
    if pf != want_files or bf != want_files: return False
    seen = 0
    py_msg = "('Connection broken: IncompleteRead(8 bytes read, 992 more expected)', IncompleteRead(8 bytes read, 992 more expected))"
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba: return False
        if any("/truncated" in str(x) for x in pa):
            seen += 1
            url = pa[pa.index("--url") + 1]
            blood_msg = f"Cannot connect to ComfyUI at {url}. Is ComfyUI running? Start it with: python main.py"
            if "--json" in pa:
                if (pc, po, pe) != (1, json.dumps({"error": py_msg, "type": "ChunkedEncodingError"}) + "\n", ""): return False
                if (bc, bo, be) != (1, json.dumps({"error": blood_msg, "type": "RuntimeError"}) + "\n", ""): return False
            else:
                if (pc, po, pe) != (1, "", f"Error: {py_msg}\n"): return False
                if (bc, bo, be) != (1, "", f"Error: {blood_msg}\n"): return False
        elif (pc, po, pe) != (bc, bo, be):
            return False
    return seen == 2

def _refusal(msg, is_json):
    if is_json:
        return (1, json.dumps({"error": msg, "type": "RuntimeError"}) + "\n", "")
    return (1, "", f"Error: {msg}\n")

def escaping_filenames_refused(python, blood):
    """A server-supplied name with ".." or an absolute path is refused before requesting it, with the exact
    refusal envelope built from the offending name; both sides are checked whole, text and JSON, and every file
    is compared with the expected one."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 8 or len(bl) != 8: return False
    nested = [
        ("<WORK>/n/sub/inner.png", "sub/inner.png", 281),
    ]
    steps = [
        (0, False, "Downloaded 1 image(s) to n\n[0]\n  status: downloaded\n  path: <WORK>/n/sub/inner.png\n  filename: sub/inner.png\n  size_bytes: 281\n"),
    ]
    nesting_plain = steps[0][2]
    nesting_json = _json_dl(nested)
    escapes = [
        ("o", False, "<WORK>/escape.png", "../escape.png"),
        ("o", True, "<WORK>/escape.png", "../escape.png"),
        ("p", False, "<WORK>/escape2.png", "a/../../escape2.png"),
        ("p", True, "<WORK>/escape2.png", "a/../../escape2.png"),
        ("q", False, "<WORK>/escape.png", "../escape.png"),
        ("q", True, "<WORK>/escape.png", "../escape.png"),
    ]
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if i == 0:
            if (pc, po, pe) != (0, nesting_plain, ""): return False
            if (bc, bo, be) != (0, nesting_plain, ""): return False
        elif i == 1:
            if (pc, po, pe) != (0, nesting_json, ""): return False
            if (bc, bo, be) != (0, nesting_json, ""): return False
        else:
            outdir, is_json, py_path, filename = escapes[i - 2]
            entry = [(py_path, filename, 281)]
            if is_json:
                if (pc, po, pe) != (0, _json_dl(entry), ""): return False
            else:
                if (pc, po, pe) != (0, _plain_dl(outdir, entry), ""): return False
            msg = f"Refusing image filename outside the output directory: {filename}"
            if (bc, bo, be) != _refusal(msg, is_json): return False
    img = _image_bytes()
    want_python = {"<WORK>/escape.png": img, "<WORK>/n/sub/inner.png": img}
    want_blood = {"<WORK>/n/sub/inner.png": img}
    return pf == want_python and bf == want_blood

def links_escaping_refused(python, blood):
    """download-all refuses a destination folder outside the requested folder and a link in the last part
    (broken or with --overwrite); every name and destination is checked before the first download. Both sides'
    whole text or JSON and every file are compared with the exact expected result."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 8 or len(bl) != 8: return False
    def err_json(msg):
        return (1, json.dumps({"error": msg, "type": "RuntimeError"}) + "\n", "")
    def err_plain(msg):
        return (1, "", f"Error: {msg}\n")
    nested_out1 = [("<WORK>/outside/inner.png", "sub/inner.png", 281)]
    done_out2 = [("<WORK>/outside/created.png", "ok.png", 281), ("<WORK>/out2/echo.png", "echo.png", 56)]
    done_out3 = [("<WORK>/outside/target.png", "ok.png", 281), ("<WORK>/out3/echo.png", "echo.png", 56)]
    py_expected = [
        (0, _plain_dl("out1", nested_out1), ""),
        err_json("Output file already exists: out1/sub/inner.png. Use overwrite=True to replace it."),
        (0, _plain_dl("out2", done_out2), ""),
        err_json("Output file already exists: out2/ok.png. Use overwrite=True to replace it."),
        (0, _plain_dl("out3", done_out3), ""),
        (0, _json_dl(done_out3), ""),
        err_plain("Output file already exists: out4/sub/inner.png. Use overwrite=True to replace it."),
        err_json("Output file already exists: out4/ok.png. Use overwrite=True to replace it."),
    ]
    blood_msgs = [
        "Refusing image filename outside the output directory: sub/inner.png",
        "Refusing image filename outside the output directory: sub/inner.png",
        "Refusing to write image through a link: ok.png",
        "Refusing to write image through a link: ok.png",
        "Refusing to write image through a link: ok.png",
        "Refusing to write image through a link: ok.png",
        "Refusing image filename outside the output directory: sub/inner.png",
        "Refusing image filename outside the output directory: sub/inner.png",
    ]
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if (pc, po, pe) != py_expected[i]: return False
        if (bc, bo, be) != _refusal(blood_msgs[i], "--json" in pa): return False
    img = _image_bytes()
    query = "Q:filename=echo.png&type=temp&subfolder=sub+dir%2F%C3%B1"
    want_python = {
        "<WORK>/out1/sub": "-> ../outside",
        "<WORK>/out2/echo.png": query,
        "<WORK>/out2/ok.png": "-> ../outside/created.png",
        "<WORK>/out3/echo.png": query,
        "<WORK>/out3/ok.png": "-> ../outside/target.png",
        "<WORK>/out4/ok.png": img,
        "<WORK>/out4/sub": "-> ../outside",
        "<WORK>/outside/created.png": img,
        "<WORK>/outside/inner.png": img,
        "<WORK>/outside/target.png": img,
    }
    want_blood = {
        "<WORK>/out1/sub": "-> ../outside",
        "<WORK>/out2/ok.png": "-> ../outside/created.png",
        "<WORK>/out3/ok.png": "-> ../outside/target.png",
        "<WORK>/out4/sub": "-> ../outside",
        "<WORK>/outside/target.png": "keep",
    }
    return pf == want_python and bf == want_blood

def links_changed_refused(python, blood):
    """A link swapped during /view is refused for a folder inside the output directory and for the last part; the
    requested folder itself is opened once before the requests, so swapping it writes into the folder it named
    then. Both sides' whole text or JSON and every file are compared exactly."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 3 or len(bl) != 3: return False
    img = _image_bytes()
    py_expected = [
        (0, _plain_dl("outA", [("<WORK>/outsideA/inner.png", "sub/inner.png", 281)]), ""),
        (0, _json_dl([("<WORK>/outsideB/ok.png", "ok.png", 281)]), ""),
        (0, _plain_dl("outC", [("<WORK>/outsideC/target.png", "ok.png", 281)]), ""),
    ]
    blood_expected = [
        _refusal("Refusing image filename outside the output directory: sub/inner.png", False),
        (0, _json_dl([("<WORK>/rootA/ok.png", "ok.png", 281)]), ""),
        _refusal("Refusing to write image through a link: ok.png", False),
    ]
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if (pc, po, pe) != py_expected[i]: return False
        if (bc, bo, be) != blood_expected[i]: return False
    want_python = {
        "<WORK>/outA/sub": "-> <WORK>/outsideA",
        "<WORK>/outC/ok.png": "-> <WORK>/outsideC/target.png",
        "<WORK>/outsideA/inner.png": img,
        "<WORK>/outsideA/target.png": "keep",
        "<WORK>/outsideB/ok.png": img,
        "<WORK>/outsideB/target.png": "keep",
        "<WORK>/outsideC/target.png": img,
        "<WORK>/rootlink": "-> <WORK>/outsideB",
    }
    want_blood = {
        "<WORK>/outA/sub": "-> <WORK>/outsideA",
        "<WORK>/outC/ok.png": "-> <WORK>/outsideC/target.png",
        "<WORK>/outsideA/target.png": "keep",
        "<WORK>/outsideB/target.png": "keep",
        "<WORK>/outsideC/target.png": "keep",
        "<WORK>/rootA/ok.png": img,
        "<WORK>/rootlink": "-> <WORK>/outsideB",
    }
    return pf == want_python and bf == want_blood

def appearing_file_kept(python, blood):
    """A file created while /view answers is not overwritten without --overwrite: Blood opens with O_EXCL and keeps
    its contents, while Python truncates it. Whole text, JSON and all files are compared exactly."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 2 or len(bl) != 2: return False
    img = _image_bytes()
    py_expected = [
        (0, _plain_dl("outR", [("<WORK>/outR/ok.png", "ok.png", 281)]), ""),
        (0, _json_dl([("<WORK>/outR2/ok.png", "ok.png", 281)]), ""),
    ]
    blood_msg = "[Errno 17] File exists: 'outR/ok.png'"
    blood_msg2 = "[Errno 17] File exists: 'outR2/ok.png'"
    blood_expected = [
        (1, "", f"Error: {blood_msg}\n"),
        (1, json.dumps({"error": blood_msg2, "type": "FileExistsError"}) + "\n", ""),
    ]
    for i, ((pa, pc, po, pe), (ba, bc, bo, be)) in enumerate(zip(pl, bl)):
        if pa != ba: return False
        if (pc, po, pe) != py_expected[i]: return False
        if (bc, bo, be) != blood_expected[i]: return False
    want_python = {"<WORK>/outR/ok.png": img, "<WORK>/outR2/ok.png": img}
    want_blood = {"<WORK>/outR/ok.png": "appeared", "<WORK>/outR2/ok.png": "appeared"}
    return pf == want_python and bf == want_blood

def raw_client_id_refused(python, blood):
    """Blood refuses a non-UTF-8 --client-id before sending a request with the exact UnicodeEncodeError
    envelope; Python sends it. Both sides' exit code, whole output, request list and every file are compared
    with the exact expected result."""
    (pl, pf), (bl, bf) = python, blood
    def load(files, name):
        for k, v in files.items():
            if k.endswith("/" + name): return json.loads(v)
        return None
    plain, js = load(bf, "r-plain.json"), load(bf, "r-json.json")
    pp, pj = load(pf, "r-plain.json"), load(pf, "r-json.json")
    if plain is None or js is None or pp is None or pj is None: return False
    msg = "'utf-8' codec can't encode character '\\udcff' in position 4: surrogates not allowed"
    want_blood_plain = {"code": 1, "out": "", "err": f"Error: {msg}\n", "hits": []}
    want_blood_json = {"code": 1, "out": json.dumps({"error": msg, "type": "UnicodeEncodeError"}) + "\n", "err": "", "hits": []}
    want_python_plain = {
        "code": 1,
        "out": "Queued prompt: pid\nprompt_id: pid\nnumber: 1\nnode_errors:\n",
        "err": "Error: 'utf-8' codec can't encode character '\\udcff' in position 15: surrogates not allowed\n",
        "hits": ["/prompt"],
    }
    want_python_json = {
        "code": 0,
        "out": json.dumps({"prompt_id": "pid", "number": 1, "node_errors": {}, "client_id": "cid-\udcff"}, indent=2) + "\n",
        "err": "",
        "hits": ["/prompt"],
    }
    if plain != want_blood_plain or js != want_blood_json: return False
    if pp != want_python_plain or pj != want_python_json: return False
    def other_files(files):
        return {k.rsplit("/", 1)[-1]: v for k, v in files.items()
                if not k.endswith("/r-plain.json") and not k.endswith("/r-json.json")}
    ok = other_files(pf)
    bk = other_files(bf)
    if set(ok) != {"wf.json", "rawclient.py"} or ok != bk: return False
    return ok.get("wf.json") == WF

ACCEPTED = {
    "interactive mode": ("Python's REPL runs click.prompt and aborts on EOF; Blood refuses the interactive mode with kit.no_repl (exit 2)", interactive_comfyui),
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-comfyui", [
        "images download", "images download-all", "images list", "models checkpoints", "models controlnets",
        "models list-nodes", "models loras", "models node-info", "models vaes", "queue clear", "queue history",
        "queue interrupt", "queue prompt", "queue status", "system info", "system stats", "workflow list",
        "workflow load", "workflow validate"])),
    "connection errors": ("everything up to the last @ of --url is masked in Blood's output", userinfo_redacted),
    "api path data stays one segment": ("every value in a path is sent as one escaped segment", api_paths_stay_one_segment),
    "odd server responses": ("a body cut mid-response reaches net as a body read failure, reported as the connection error wording", truncated_response_is_a_connection_error),
    "download-all safe names and refused escapes": ("download-all refuses server image names that leave the output directory", escaping_filenames_refused),
    "download-all refuses links escaping": ("download-all refuses destination folders outside the output directory and links in the last part", links_escaping_refused),
    "queue prompt non-UTF-8 client id is refused before sending": ("Blood refuses a non-UTF-8 client id before any request; Python sends it and plain output stops at the client id", raw_client_id_refused),
    "download-all hostile names stay contained": ("Blood refuses or contains every odd server image name; a lone surrogate in a server name becomes U+FFFD (shared kit.loads limit, see NOTES.md)", hostile_names_contained),
    "download-all refuses links changed during /view": ("Blood refuses a link swapped while /view answers", links_changed_refused),
    "download-all ancestor swapped during /view": ("Blood opens the output folder once and keeps writing there", ancestor_swap_pinned),
    "download-all refuses a file that appears during /view": ("Blood opens with O_EXCL and keeps a file that appeared during /view", appearing_file_kept),
    "odd --url wording": ("rare --url parse errors use Blood net's wording; every exact text and JSON is listed in NOTES.md", odd_urls_exact),
}

IO = {
    "plain": ["--url", BASE, "system", "stats"],
    "json": ["--json", "--url", BASE, "system", "stats"],
    "bad": ["--url", BASE, "nope"],
    "own": [
        {"name": "runtime error plain stderr /dev/full", "args": ["--url", BASE, "workflow", "list", "nope"], "err": "full", "exit": 120},
        {"name": "runtime error plain stderr closed pipe", "args": ["--url", BASE, "workflow", "list", "nope"], "err": "closed", "exit": 1},
        {"name": "runtime error --json stdout /dev/full", "args": ["--json", "--url", BASE, "workflow", "list", "nope"], "out": "full", "exit": 120},
        {"name": "runtime error --json stdout closed pipe", "args": ["--json", "--url", BASE, "workflow", "list", "nope"], "out": "closed", "exit": 1},
        {"name": "confirm prompt plain stdout /dev/full", "args": ["--url", BASE, "queue", "clear"], "out": "full", "exit": 120},
        {"name": "confirm prompt plain stdout closed pipe", "args": ["--url", BASE, "queue", "clear"], "out": "closed", "exit": 120},
        {"name": "confirm EOF plain", "args": ["--url", BASE, "queue", "clear"], "exit": 1, "contains": "Clear the queue? [y/N]:"},
    ],
}
