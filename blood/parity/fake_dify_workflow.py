"""Stands in for the upstream `dify-workflow` CLI: records the arguments it gets in $HOME/wire.log and answers what
fake.json in the working folder asks for, so parity.py compares what both wrappers forward and print."""
import json, os, signal, sys
from pathlib import Path

FAKE = json.loads(Path("fake.json").read_text()) if Path("fake.json").exists() else {}
HOME = Path(os.environ["HOME"])

with open(HOME / "wire.log", "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\n")


def payload(name):
    if f"{name}_hex" in FAKE:
        return bytes.fromhex(FAKE[f"{name}_hex"])
    return FAKE.get(name, "").encode("utf-8")


if FAKE.get("stdin"):  # proof that stdin is inherited, as Python's subprocess.run leaves it
    sys.stdout.buffer.write(sys.stdin.buffer.read())
sys.stdout.buffer.write(payload("stdout"))
sys.stdout.buffer.flush()
sys.stderr.buffer.write(payload("stderr"))
sys.stderr.buffer.flush()
if "signal" in FAKE:
    os.kill(os.getpid(), int(FAKE["signal"]))
sys.exit(int(FAKE.get("code", 0)))
