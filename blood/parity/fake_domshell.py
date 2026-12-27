"""Stands in for `npx` running @apireno/domshell: the version check and the stdio MCP server, over a small page tree.

What the real one keeps in Chrome (lanes, folders, pages) goes to $HOME/domshell.json, and every message that arrives
to $HOME/wire.log, so parity.py compares what both versions send and leave. A file fake.json in the working folder
makes it misbehave; the keys are the FAKE.get(...) calls below."""
import json, os, shlex, signal, sys, time
from pathlib import Path

FAKE = json.loads(Path("fake.json").read_text()) if Path("fake.json").exists() else {}
HOME = Path(os.environ["HOME"])
TREE = {"main": {"button[0]": "button: Enviar ñ 🗺️", "link two": "link: Login", "form": {"input": "textbox:", "-odd": "text: odd", "it's $HOME": "text: quoted"}}, "footer": {"p": "text: Login again"}, "título": "heading: Año"}
# What the shell that starts this script and Python itself add to the environment.
NOISE = {"LC_CTYPE", "PWD", "OLDPWD", "SHLVL", "_", "__CF_USER_TEXT_ENCODING"}

def log(kind, what):
    if FAKE.get("log") == "commands":
        if kind != "got" or what.get("method") != "tools/call": return
        what = what["params"]["arguments"]
    with open(HOME / "wire.log", "a") as f: f.write(f"{kind} {json.dumps(what, ensure_ascii=False, sort_keys=True)}\n")
def send(message, newline="\n"):
    data = (json.dumps(message, ensure_ascii=FAKE.get("ascii", False)) + newline).encode()
    if FAKE.get("dribble"):
        for i in range(0, len(data), 7): os.write(1, data[i:i + 7]); time.sleep(0.0005)
    else:
        while data: data = data[os.write(1, data):]
def red(s): return f"\x1b[31m{s}\x1b[0m"

def find(parts):
    node = TREE
    for p in parts:
        if not isinstance(node, dict) or p not in node: return None
        node = node[p]
    return node
def walk(node, at=""):
    for k, v in node.items():
        yield f"{at}{k}", v
        if isinstance(v, dict): yield from walk(v, f"{at}{k}/")

def run(line, lane):
    try: words = shlex.split(line)
    except ValueError as e: return red(f"parse: {e}")
    name = words[0]
    args = [w for w in words[1:] if name == "type" or not w.startswith("-")]
    if not args and name in ("cd", "cat", "grep", "click", "focus", "open"): return red(f"Usage: {name} <arg>")
    here = find(lane["cwd"])
    def target(path): return [p for p in (path[6:] if path.startswith("%here%") else "/".join(lane["cwd"]) + "/" + path).split("/") if p]
    node = find(target(args[0])) if args else here
    if name == "open":
        lane["pages"] = lane["pages"][:lane["at"] + 1] + [args[0]]; lane["at"] += 1; lane["cwd"] = []
        return f"\x1b[32m✓ Opened\x1b[0m\nURL: {args[0]}\nTitle: Página  de prueba \nmore"
    if name in ("back", "forward"):
        at = lane["at"] + (1 if name == "forward" else -1)
        if not 0 <= at < len(lane["pages"]): return red(f"{name}: no history")
        lane["at"] = at; return f"✓ URL: {lane['pages'][at]}\r\nTitle: t{at}\r\n"
    if name == "refresh": return "✓ Refreshed"
    if name == "cd":
        if not isinstance(node, dict): return red(f"cd: {args[0]}: No such directory")
        lane["cwd"] = target(args[0]); return f"✓ Entered /{'/'.join(lane['cwd'])}"
    if name == "ls":
        if not isinstance(node, dict): return red(f"ls: {args[0]}: No such directory")
        return "\n".join(k + ("/" if isinstance(v, dict) else "") for k, v in node.items())
    if name == "read": return f"group: /{'/'.join(lane['cwd'])}"
    if name == "grep": return "\n".join(p for p, v in walk(here) if args[0].lower() in f"{p} {v}".lower())
    if node is None: return red(f"{name}: {args[0] if name != 'type' else ''}: No such element") if name != "type" else type_into(lane, args)
    if name == "focus": lane["focus"] = args[0]; return "✓ Focused"
    if name == "type": return type_into(lane, args)
    return json.dumps(node, ensure_ascii=False) if name == "cat" else f"✓ Clicked {args[0]}"
def type_into(lane, args): return f"✓ Typed {args[0]!r} into {lane.get('focus')}"

def execute(args):
    store = HOME / "domshell.json"
    lanes = json.loads(store.read_text()) if store.exists() else {}
    lane = str(args.get("group_id"))
    if lane == "new": lane = str(len(lanes) + 1); lanes[lane] = {"cwd": [], "pages": [], "at": -1}
    if lane not in lanes: return red(f"Error: no lane '{lane}'")
    command = args["command"]
    text = FAKE.get("replies", {}).get(command.split(" ")[0])
    if text is None: text = "\n".join(run(line, lanes[lane]) for line in command.split("\n"))
    store.write_text(json.dumps(lanes, ensure_ascii=False, indent=1))
    return f"{text}{FAKE.get('marker', '') or chr(10) + f'[lane: {lane}]'}"

def serve():
    calls = 0
    for line in sys.stdin.buffer:
        m = json.loads(line); log("got", m)
        if "id" not in m or "method" not in m: continue
        method = m["method"]
        if method == "tools/call": calls += 1
        when = {"initialize": "init", "tools/list": "list"}.get(method, f"call{calls}")
        if FAKE.get("stderr"): print(f"{when}: aviso ñ", file=sys.stderr, flush=True)
        if FAKE.get("die") == when: os._exit(3)
        if FAKE.get("hang") == when: time.sleep(600)
        if FAKE.get("half") == when: os.write(1, b'{"jsonrpc":"2.0","id":'); os._exit(0)
        if FAKE.get("refuse") == when: send({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32000, "message": "No está ñ 🗺️\nsegunda línea", "data": [1]}}); continue
        if FAKE.get("raw", {}).get(when): os.write(1, FAKE["raw"][when].replace("ID", str(m["id"])).encode() + b"\n"); continue
        for extra in FAKE.get("before", {}).get(when, []): send(extra) if isinstance(extra, dict) else os.write(1, extra.encode() + b"\n")
        if method == "initialize": result = {"protocolVersion": FAKE.get("protocol", m["params"]["protocolVersion"]), "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "2.0.2"}}
        elif method == "tools/list": result = {"tools": FAKE.get("tools", [{"name": "domshell_execute", "inputSchema": {"type": "object"}}])}
        else: result = {"content": [{"type": "text", "text": execute(m["params"]["arguments"])}], **FAKE.get("result", {})}
        send({"jsonrpc": "2.0", "id": str(m["id"]) if FAKE.get("text_ids") else m["id"], "result": result}, FAKE.get("newline", "\n"))
    log("end", "stdin closed")

if len(sys.argv) > 1 and "--version" in sys.argv:
    # Python asks twice in a row, for a text it doesn't use; DIFFERENCES.md says so and here it counts once.
    wire = HOME / "wire.log"
    if not (wire.exists() and wire.read_text().splitlines()[-1].startswith("version")): log("version", sys.argv[1:])
    if FAKE.get("version_sleep"): time.sleep(FAKE["version_sleep"])
    print(FAKE.get("version", "2.0.2")); print("npm warn", file=sys.stderr); sys.exit(FAKE.get("version_exit", 0))
log("start", {"argv": sys.argv[1:], "env": sorted(set(os.environ) - NOISE), "leads_session": os.getsid(0) == os.getpid()})
if FAKE.get("stubborn"): signal.signal(signal.SIGTERM, lambda *_: log("signal", "TERM"))
if FAKE.get("die") == "start": sys.exit(4)
serve()
while FAKE.get("stubborn") or FAKE.get("linger"): time.sleep(0.05)
