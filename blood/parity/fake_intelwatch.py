"""Stands in for `npx intelwatch`: prints what it received and, when the first argument asks, behaves as told, so the
parity comparison proves the arguments, the streams, the exit codes and the files reach it unchanged.

The mode is the first argument after `intelwatch`; without one it echoes the arguments and what stdin held.
`--add`/`--list` keep notes in notes.json in the working folder, a small multi-step job left for parity to compare."""
import json, os, signal, sys, time
from pathlib import Path

args = sys.argv[1:]
if not args or args[0] != "intelwatch":
    print(f"intelwatch: expected 'intelwatch' as the first argument, got {json.dumps(args, ensure_ascii=False)}", file=sys.stderr)
    sys.exit(64)
rest = args[1:]
mode = rest[0] if rest else ""
store = Path("notes.json")

def notes():
    if not store.exists():
        return []
    try:
        data = json.loads(store.read_text(encoding="utf8"))
    except ValueError as e:
        print(f"intelwatch: broken notes.json: {e}", file=sys.stderr)
        sys.exit(3)
    if not isinstance(data, list):
        print("intelwatch: broken notes.json: not a list", file=sys.stderr)
        sys.exit(3)
    return data

if mode == "--exit":
    try:
        code = int(rest[1])
    except (IndexError, ValueError):
        print(f"intelwatch: invalid exit code: {(rest[1:] or [''])[0]!r}", file=sys.stderr)
        sys.exit(2)
    sys.exit(code)
if mode == "--signal":
    os.kill(os.getpid(), int(rest[1]))
    time.sleep(5)
    sys.exit(0)
if mode == "--write":
    path = Path(rest[1])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rest[2], encoding="utf8")
    print(f"wrote {path.as_posix()}")
    sys.exit(0)
if mode == "--ansi":
    sys.stdout.buffer.write("\x1b[32mverde ñ\x1b[0m\n\x1b[31mrojo\x1b[0m\r\n\xff\xfe".encode("latin1"))
    sys.exit(0)
if mode == "--big":
    for i in range(int(rest[1])):
        print(f"line {i} ñ 🗺️")
    sys.exit(0)
if mode == "--cwd":
    print(f"cwd: {os.getcwd()}")
    sys.exit(0)
if mode == "--env":
    print(f"IW_CASE: {os.environ.get('IW_CASE')!r}")
    print(f"HOME: {os.environ.get('HOME', '')!r}")
    sys.exit(0)
if mode == "--add":
    data = notes()
    data.append(rest[1] if len(rest) > 1 else "")
    store.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")
    print(f"added {len(data)}")
    sys.exit(0)
if mode == "--list":
    data = notes()
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(0)
if mode == "--stderr":
    print("out: antes", flush=True)
    print("aviso: algo ñ 🗺️", file=sys.stderr, flush=True)
    sys.exit(5)
print("argv: " + json.dumps(rest, ensure_ascii=False))
print("stdin: " + repr(sys.stdin.buffer.read().decode("utf8", "replace")))
if mode == "--both":
    print("aviso: algo ñ", file=sys.stderr)
