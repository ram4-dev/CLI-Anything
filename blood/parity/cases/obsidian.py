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
ACCEPTED = {"note open": "Python overwrites the active note with the path; Blood opens the note", "odd paths": "Python truncates at '#' and lets '..' out of /vault/"}

IO = {"plain": ["session", "status"], "json": ["--json", "session", "status"], "bad": ["nope"]}
