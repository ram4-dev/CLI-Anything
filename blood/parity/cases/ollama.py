from _server import start
PORT = start("fake_ollama.py")
H = ["--host", f"http://127.0.0.1:{PORT}"]
both = lambda *a: [H + list(a), ["--json"] + H + list(a)]
CASES = [
    ("help everywhere", [["--help"], ["model", "--help"], ["generate", "chat", "--help"], ["generate", "text", "--help"], ["embed", "text", "--help"]]),
    ("usage errors", [["model"], ["nope"], ["model", "nope"], ["model", "show"], ["model", "show", "a", "b"], ["model", "show", "a", "b", "c"], ["--jsn", "model", "list"], ["generate", "text", "--modl", "x"], ["generate", "text"], ["generate", "text", "-m"],
        ["generate", "text", "-m", "a", "-p", "b", "--temperature", "hot"], ["generate", "text", "-m", "a", "-p", "b", "--num-predict", "1.5"], ["generate", "text", "--no-stream=1", "-m", "a", "-p", "b"], ["generate", "chat", "-m", "a", "--file", "none.json"], ["-x"], ["generate", "text", "-zq"], ["--host"]]),
    ("server", both("server", "status") + both("server", "version")),
    ("models", both("model", "list") + both("model", "ps") + both("model", "show", "llama") + both("model", "show", "missing") + both("model", "copy", "a", "b")),
    ("delete", both("model", "rm", "ok") + both("model", "rm", "otro")),
    ("pull", both("model", "pull", "x", "--no-stream") + both("model", "pull", "missing")),
    ("pull streamed", [H + ["model", "pull", "pprog"], H + ["model", "pull", "perr"], ["--json"] + H + ["model", "pull", "perr"]]),
    ("generate", both("generate", "text", "-m", "x", "-p", "hola ñ", "--temperature", "0.5", "--top-p", "1", "--num-predict", "-1", "--no-stream") + [H + ["generate", "text", "-mx", "-phola"]] + both("generate", "text", "-m", "missing", "-p", "x")
        + [H + ["generate", "text", "-m", "gerr", "-p", "hi"], ["--json"] + H + ["generate", "text", "-m", "gerr", "-p", "hi"], H + ["generate", "text", "-m", "eandm", "-p", "hi"], H + ["generate", "text", "-m", "bjson", "-p", "hi"], ["--json"] + H + ["generate", "text", "-m", "bjson", "-p", "hi"], H + ["generate", "text", "-m", "nel", "-p", "hi"]]),
    ("chat", [("write", "m.json", '[{"role": "user", "content": "ñ"}]'), ("write", "bad.json", "{")] + both("generate", "chat", "-m", "x", "--message", "user: a:b ", "--message", "system:c", "--no-stream") + both("generate", "chat", "-m", "x", "--file", "m.json", "--no-stream") + both("generate", "chat", "-m", "x", "--message", "nada") + both("generate", "chat", "-m", "x") + both("generate", "chat", "-m", "x", "--file", "bad.json") + [H + ["generate", "chat", "-m", "x", "--message", "user:hola"]]
        + [H + ["generate", "chat", "-m", "eandm", "--message", "user:hi"], ["--json"] + H + ["generate", "chat", "-m", "eandm", "--message", "user:hi"], H + ["generate", "chat", "-m", "cherr", "--message", "user:hi"], ["--json"] + H + ["generate", "chat", "-m", "cherr", "--message", "user:hi"], H + ["generate", "chat", "-m", "bjson", "--message", "user:hi"], H + ["generate", "chat", "-m", "nel", "--message", "user:hi"]]),
    ("embed", both("embed", "text", "-m", "x", "-i", "a") + both("embed", "text", "-m", "x", "-i", "a", "-i", "b")),
    ("session", both("session", "status") + both("session", "history")),
    # `sys.stdout.write` in Python, not `click.echo`: terminal codes that come with the tokens are kept.
    ("terminal codes in the answer", [H + ["generate", "text", "-m", "ansi", "-p", "x"], ["--json", *H, "generate", "text", "-m", "ansi", "-p", "x"],
        H + ["generate", "chat", "-m", "ansi", "--message", "user:x"], ["--json", *H, "generate", "chat", "-m", "ansi", "--message", "user:x"],
        H + ["generate", "text", "-m", "ansi", "-p", "x", "--no-stream"], H + ["model", "show", "ansi"], H + ["model", "pull", "ansi", "--no-stream"]]),
    ("server down", [["--host", "http://127.0.0.1:1", "model", "list"], ["--json", "--host", "http://127.0.0.1:1/", "model", "list"], ["--json", "--host", "http://127.0.0.1:1", "model", "rm", "x"]]),
]

HOST = f"http://127.0.0.1:{PORT}"
IO = {
    "plain": ["session", "status"], "json": ["--json", "session", "status"], "bad": ["nope"],
    "own": [
        {"name": "stream generate stdout /dev/full", "args": ["--host", HOST, "generate", "text", "-m", "x", "-p", "hola"], "out": "full", "exit": 120},
        {"name": "stream generate stdout closed pipe", "args": ["--host", HOST, "generate", "text", "-m", "x", "-p", "hola"], "out": "closed", "exit": 1},
        {"name": "stream pull stdout /dev/full", "args": ["--host", HOST, "model", "pull", "pprog"], "out": "full", "exit": 120},
        {"name": "stream pull stdout closed pipe", "args": ["--host", HOST, "model", "pull", "pprog"], "out": "closed", "exit": 1},
    ],
}
