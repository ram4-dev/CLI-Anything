"""Mermaid Live Editor harness against the stand-in renderer `parity/fake_mermaid.py`."""
from _server import start
import json
PORT = start("fake_mermaid.py")
URL = f"http://127.0.0.1:{PORT}"
RENDER = URL
LIVE = f"{URL}/live"
ENV = {"MERMAID_RENDERER_URL": RENDER, "MERMAID_LIVE_URL": LIVE}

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
    ("project open and save", [["project", "new", "-o", "d.json"]] + both("project", "open", "d.json") + both("project", "open", "nada.json")
        + pr("d.json", "project", "info") + pr("d.json", "project", "save") + pr("d.json", "project", "save", "copia/otro.json")
        + ["--json", "--project", "copia/otro.json", "project", "info"]
        + [("write", "dir/x", "x"), ("write", "roto.json", "{"), ("write", "lista.json", "[]"), ("write", "vac.json", "")]
        + both("project", "open", "roto.json") + both("project", "open", "dir") + both("project", "open", "")
        + pr("roto.json", "project", "info") + pr("lista.json", "project", "info") + pr("vac.json", "project", "info")
        + pr("d.json", "project", "save", "dir") + pr("d.json", "project", "save", "dir/x/y.json")
        + [("write", "obj.json", "{\"code\": \"x\\n\\n\", \"mermaid\": \"m\", \"updateDiagram\": false}")] + pr("obj.json", "project", "info")),
    ("diagram", [["project", "new", "-o", "d.json"]] + pr("d.json", "diagram", "show") + pr("d.json", "diagram", "set", "--text", "graph TD\n  A --> B")
        + pr("d.json", "diagram", "show") + pr("d.json", "diagram", "set", "--text", "") + pr("d.json", "diagram", "show")
        + pr("d.json", "diagram", "set", "--text", "uno\ndos\ntres ñ 🗺") + pr("d.json", "diagram", "set")
        + pr("d.json", "diagram", "set", "--text", "x", "--file", "f.txt")
        + [("write", "f.txt", "desde archivo\n  con dos líneas\n"), ("write", "f-roto.txt", b"\xff\xfe".decode("latin-1"))]
        + pr("d.json", "diagram", "set", "--file", "f.txt") + pr("d.json", "diagram", "show")
        + pr("d.json", "diagram", "set", "--file", "falta.txt") + pr("d.json", "diagram", "set", "--file", "") + pr("d.json", "diagram", "set", "--file", "f-roto.txt")
        + pr("d.json", "diagram", "set", "--file", "dir")),
    ("dry run and autosave", [["project", "new", "-o", "d.json"]] + [["--dry-run", "--project", "d.json", "diagram", "set", "--text", "cambio"]]
        + pr("d.json", "diagram", "show") + pr("d.json", "diagram", "set", "--text", "guardado") + pr("d.json", "project", "info")
        + [["--project", "d.json", "diagram", "set", "--text", "antes de fallo"], ["--project", "d.json", "diagram", "set"],
        ["--project", "d.json", "session", "status"], ["--project", "d.json", "project", "save", "s2.json"], pr("s2.json", "diagram", "show")]),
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
    ("interactive mode", [[], ["--json"], ["repl"]]),
]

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
        if not ("Goodbye!" in pout or "Aborted!" in perr): return False
    return True

ACCEPTED = {
    "interactive mode": ("Python opens its REPL; Blood refuses with kit.no_repl (exit 2)", interactive_check),
}

IO = {"plain": ["project", "samples"], "json": ["--json", "project", "samples"], "bad": ["nope"]}
