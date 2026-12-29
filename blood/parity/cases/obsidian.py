from _server import start
import urllib.request
PORT = start("fake_obsidian.py"); U = f"http://127.0.0.1:{PORT}"
SERIAL = True
RESET = ("call", lambda: urllib.request.urlopen(U + "/reset").read())
H = ["--host", U, "--api-key", "k"]; both = lambda *a: [H + list(a), ["--json"] + H + list(a)]
CASES = [
    ("help", [["--help"]] + [[g, "--help"] for g in ("vault", "search", "note", "command", "server", "session")] + [["vault", "create", "--help"], ["vault", "append", "--help"], ["search", "query", "--help"]]),
    ("usage", [["vault"], ["vault", "read"], ["vault", "append", "x"], ["vault", "append", "x", "-c", "y", "-p", "middle"], ["search", "query", "--type", "sql", "x"], ["search", "simple", "x", "-l", "z"], ["vault", "create", "a", "-f", "nope"], ["vault", "list", "a", "b"]]),
    ("no key", [["--host", U, "vault", "list"], ["--json", "--host", U, "vault", "list"], ["--host", U, "--api-key", "bad", "vault", "list"], ["--json", "--host", U, "--api-key", "bad", "note", "active"]]),
    ("key from the environment", [("env", {"OBSIDIAN_API_KEY": "k"}), ["--host", U, "--json", "vault", "list"], ["--json", "session", "status"], ["session", "status"]]),
    ("read", [RESET] + both("vault", "list") + both("vault", "list", "Atlas") + both("vault", "list", "/Atlas/") + both("vault", "list", "No") + both("vault", "read", "Atlas/Diseño.md") + both("vault", "read", "no.md") + both("note", "active") + both("command", "list") + both("server", "status")),
    ("search", [RESET] + both("search", "simple", "ñ") + both("search", "simple", "zzz") + both("search", "simple", "hola & x") + both("search", "simple", "o", "-l", "5") + both("search", "query", "--type", "jsonlogic", "{}") + both("search", "query", "TABLE x")),
    ("write", [RESET, ("write", "f.md", "de archivo ñ\n")] + both("vault", "create", "n.md", "-c", "uno") + both("vault", "read", "n.md") + both("vault", "append", "n.md", "-c", "\ndos") + both("vault", "append", "n.md", "-c", "cero\n", "-p", "beginning") + both("vault", "read", "n.md") + both("vault", "update", "n.md", "-f", "f.md") + both("vault", "read", "n.md") + both("vault", "delete", "n.md") + both("vault", "append", "n.md", "-c", "x")),
    ("commands", both("command", "execute", "a:b")),
    ("down", [["--host", "http://127.0.0.1:1", "--api-key", "k", "vault", "list"], ["--json", "--host", "http://127.0.0.1:1", "--api-key", "k", "server", "status"]]),
    ("note open", [RESET, H + ["--json", "note", "open", "Atlas/Plan.md"], H + ["note", "active"], H + ["vault", "read", "Inicio.md"], H + ["note", "open", "no.md"], H + ["note", "open", "a#b.md"]]),
    ("odd paths", [RESET, H + ["vault", "create", "Nota #1.md", "-c", "1"], H + ["vault", "list"], H + ["vault", "read", "../commands/"]]),
]
def note_open(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 5 or len(bl) != 5 or pf != bf or any(p[0] != b[0] for p, b in zip(pl, bl)): return False
    if pl[0] != bl[0] or pl[2] != bl[2]: return False
    if pl[1][1:] != (0, "hola\n", "") or bl[1][1:] != (0, "p\n", ""): return False
    not_found = 'Error: Obsidian API error 404 on GET /vault/no.md: {\n  "message": "Not Found"\n}\n'
    return pl[3][1:] == (0, "Opened: no.md\nstatus: ok\n", "") and bl[3][1:] == (1, "", not_found) \
        and pl[4][1:] == (0, "Opened: a#b.md\nstatus: ok\n", "") \
        and bl[4][1:] == (1, "", "Error: Obsidian can't open a note with '#' in its name: a#b.md\n")

def odd_paths(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 3 or len(bl) != 3 or pf != bf or any(p[0] != b[0] for p, b in zip(pl, bl)): return False
    if pl[0] != bl[0]: return False
    (pexit, pout, perr), (bexit, bout, berr) = pl[1][1:], bl[1][1:]
    if (pexit, pout, perr) != (bexit, bout.replace("Nota #1.md", "Nota "), berr) or "Nota #1.md" not in bout: return False
    return pl[2][1:] == (0, "\n", "") and bl[2][1:] == (1, "", "Error: Invalid path: ../commands/\n")

ACCEPTED = {
    "note open": ("Python overwrites the active note with the path; Blood opens the note", note_open),
    "odd paths": ("Python truncates at '#' and lets '..' out of /vault/", odd_paths),
}

IO = {"plain": ["session", "status"], "json": ["--json", "session", "status"], "bad": ["nope"]}
