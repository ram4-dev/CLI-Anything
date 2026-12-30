"""Stands in for the wrapped notebooklm CLI: logs what it received and answers what fake.json asks for, so parity.py
compares the arguments, environment bytes, stdin, streams and exit codes the wrapper passes and reports."""
import json, os, signal, sys, time
from pathlib import Path

FAKE = json.loads(Path("fake.json").read_text()) if Path("fake.json").exists() else {}
HOME = Path(os.environ["HOME"])

if FAKE.get("die_sigint"):
    signal.signal(signal.SIGINT, signal.SIG_DFL)
if FAKE.get("ignore_sigint"):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
if "sigint_exit" in FAKE:
    _code = int(FAKE["sigint_exit"])
    signal.signal(signal.SIGINT, lambda *_: sys.exit(_code))
if "sigint_cleanup" in FAKE:
    def _cleanup(*_):
        time.sleep(float(FAKE["sigint_cleanup"]))
        Path(FAKE.get("cleanup_marker", "cleaned")).write_text("done")
        sys.exit(int(FAKE.get("code", 0)))
    signal.signal(signal.SIGINT, _cleanup)

want_stdin = FAKE.get("stdin", False)
data = sys.stdin.buffer.read() if want_stdin else b""

with open(HOME / "wire.log", "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "stdin_hex": data.hex() if want_stdin else None}, ensure_ascii=True) + "\n")

if "env_dump" in FAKE:
    entries = sorted(k + b"=" + v for k, v in os.environb.items() if k.startswith(b"NOTEBOOKLM_ENV_"))
    with open(FAKE["env_dump"], "ab") as f:
        f.write(b"\0".join(entries).hex().encode("ascii") + b"\n")

if want_stdin:
    sys.stdout.buffer.write(data)


def payload(name):
    if name + "_hex" in FAKE:
        return bytes.fromhex(FAKE[name + "_hex"])
    return FAKE.get(name, "").encode("utf-8")


is_json = ("--json" in sys.argv[1:]) or FAKE.get("as_json")
if is_json and "stdout_json" in FAKE:
    sys.stdout.buffer.write(payload("stdout_json"))
else:
    sys.stdout.buffer.write(payload("stdout"))
sys.stdout.buffer.flush()
sys.stderr.buffer.write(payload("stderr"))
sys.stderr.buffer.flush()
if FAKE.get("close_stdout"):
    os.close(1)
if "bg_stdout" in FAKE:
    import subprocess
    subprocess.Popen([sys.executable, "-c", f"import sys, time; time.sleep({float(FAKE['bg_stdout'])}); sys.stdout.write('fondo\\n'); sys.stdout.flush()"])
if "marker" in FAKE:
    Path(FAKE["marker"]).write_text(str(os.getpid()))
if "sleep" in FAKE:
    time.sleep(float(FAKE["sleep"]))
if "signal" in FAKE:
    os.kill(os.getpid(), int(FAKE["signal"]))
sys.exit(int(FAKE.get("code", 0)))
