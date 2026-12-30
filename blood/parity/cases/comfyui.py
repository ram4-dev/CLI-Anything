import sys
from _server import start
from _checks import answers_describe, interactive_not_ported
from tmpdir import mkdtemp

PORT = start("fake_comfyui.py")
BASE = f"http://127.0.0.1:{PORT}"
BINARY = "bytes"
IDS = [r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"]

def both(*a):
    return [["--url", BASE, *a], ["--url", BASE, "--json", *a]]

WF = '{"1": {"class_type": "KSampler", "inputs": {"seed": 1}}, "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "hola ñ 🗺️"}}}'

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
        ["--url", "http://127.0.0.1:1", "system", "stats"], ["--url", "http://127.0.0.1:1", "--json", "system", "stats"],
        ["--url", "http://user:hunter2@127.0.0.1:1", "system", "info"], ["--url", "", "system", "stats"],
        ["--url", "notaurl", "system", "stats"], ["--url", "ftp://x/queue", "system", "stats"],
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

def userinfo_redacted(python, blood):
    """Python echoes the URL's userinfo in its connection error; Blood never shows credentials."""
    (pl, pf), (bl, bf) = python, blood
    if pf != bf or len(pl) != len(bl): return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or po != bo: return False
        if any("hunter2" in x for x in pa):
            if pc != 1 or po != "" or "user:hunter2@" not in pe: return False
            if be != "Error: Cannot connect to ComfyUI at http://127.0.0.1:1. Is ComfyUI running? Start it with: python main.py\n": return False
        elif pe != be:
            return False
    return True

ACCEPTED = {
    "interactive mode": ("Python's REPL runs click.prompt and aborts on EOF; Blood refuses the interactive mode with kit.no_repl (exit 2)", interactive_comfyui),
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-comfyui", [
        "images download", "images download-all", "images list", "models checkpoints", "models controlnets",
        "models list-nodes", "models loras", "models node-info", "models vaes", "queue clear", "queue history",
        "queue interrupt", "queue prompt", "queue status", "system info", "system stats", "workflow list",
        "workflow load", "workflow validate"])),
    "connection errors": ("credentials in --url are never shown in Blood's connection error", userinfo_redacted),
}
