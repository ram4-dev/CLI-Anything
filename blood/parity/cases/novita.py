"""Every command of novita against parity/fake_novita.py, plus config/session files, broken files, write
failures and the interactive mode that isn't ported."""
from _server import start
from _checks import answers_describe, interactive_not_ported

PORT = start("fake_novita.py")
BASE = f"http://127.0.0.1:{PORT}/openai/"
ENV = {"NOVITA_API_BASE": BASE}
K = ["--api-key", "sk-test"]
J = ["--json", *K]

def chat(*a): return [*K, "chat", *a]
def chatj(*a): return [*J, "chat", *a]
def stream(*a): return [*K, "stream", *a]
def streamj(*a): return [*J, "stream", *a]
def test(*a): return [*K, "test", *a]
def testj(*a): return [*J, "test", *a]
def models(*a): return [*K, "models", *a]
def modelsj(*a): return [*J, "models", *a]
def cfg(*a): return ["config", *a]
def cfgj(*a): return ["--json", "config", *a]
def sess(*a): return ["session", *a]
def sessj(*a): return ["--json", "session", *a]

def home_file(path, body):
    return ("sh", f"mkdir -p ../home/$(dirname {path}) && cat > ../home/{path} <<'JSON'\n{body}\nJSON\n")

CASES = [
    ("help everywhere", [
        ["--help"], ["chat", "--help"], ["stream", "--help"], ["test", "--help"], ["models", "--help"],
        ["config", "--help"], ["config", "set", "--help"], ["config", "get", "--help"], ["config", "delete", "--help"], ["config", "path", "--help"],
        ["session", "--help"], ["session", "status", "--help"], ["session", "clear", "--help"], ["session", "history", "--help"],
        ["config"], ["session"],
    ]),
    ("usage errors", [
        ["nope"], ["--jsn", "models"], ["chat"], ["chat", "--prompt"], ["chat", "-p"],
        ["chat", "--temperature", "hot", "-p", "x"], ["chat", "--max-tokens", "1.5", "-p", "x"],
        ["config", "set", "bogus", "x"], ["config", "set", "api_key"], ["config", "get", "a", "b"],
        ["session", "history", "--limit", "x"], ["--api-key"], ["test", "extra"], ["models", "x"],
        ["-x"], ["--help=x"], ["chat", "-p", "x", "--json"], ["config", "path", "--jsn"],
    ]),
    ("chat and session", [
        chat("-p", "hola ñ 🗺️"),
        sess("status"), sessj("status"), sess("history"), sessj("history"),
        chatj("-p", "segunda", "--model", "echo"),
        sess("status"),
        chat("-p", "tercera", "--model", "echo", "--temperature", "0.5", "--max-tokens", "10"),
        sess("clear"), sess("status"), sess("history"),
        chat("--model", "echo", "-p", ""),
        sess("status"),
    ]),
    ("chat models", [
        chat("-p", "x", "--model", "echo"),
        chatj("-p", "x", "--model", "echo"),
        ["--api-key", "sk-test", "--model", "echo", "chat", "-p", "root model"],
        ["--api-key", "sk-test", "--model", "echo", "chat", "-p", "sub wins", "--model", "echo2"],
        ["--api-key", "sk-test", "--model", "", "chat", "-p", "empty root"],
        chat("-p", "x", "--temperature", "0", "--max-tokens", "0", "--model", "echo"),
        chat("-p", "x", "--temperature", "-1.25", "--model", "echo"),
        chat("-p", "x", "--model", "usage"),
        chatj("-p", "x", "--model", "usage"),
        chat("-p", "x", "--model", "usageempty"),
        chatj("-p", "x", "--model", "usageempty"),
        chat("-p", "x", "--model", "empty"),
        chatj("-p", "x", "--model", "empty"),
        chat("-p", "x", "--model", "nochoices"),
        chat("-p", "x", "--model", "nullcontent"),
        chatj("-p", "x", "--model", "nullcontent"),
        chat("-p", "x", "--model", "nomsg"),
        chat("-p", "x", "--model", "ansi"),
        chatj("-p", "x", "--model", "ansi"),
        chat("-p", "x", "--model", "rich"),
        chatj("-p", "x", "--model", "rich"),
    ]),
    ("chat errors", [
        chat("-p", "x", "--model", "missing"),
        chatj("-p", "x", "--model", "missing"),
        chat("-p", "x", "--model", "badjson"),
        chatj("-p", "x", "--model", "badjson"),
        chat("-p", "x", "--model", "nondict"),
        chat("-p", "x", "--model", "server500"),
        chatj("-p", "x", "--model", "server500"),
        ["--api-key", "http401", "chat", "-p", "x"],
        ["--api-key", "http401", "--json", "chat", "-p", "x"],
        ["--api-key", "http500", "chat", "-p", "x", "--json"],
        ["chat", "-p", "x"],
        ["--json", "chat", "-p", "x"],
        ["--api-key", "", "chat", "-p", "x"],
        ("env", {"NOVITA_API_KEY": ""}), ["chat", "-p", "x"],
        ("env", {"NOVITA_API_KEY": "env-key"}), ["chat", "-p", "x", "--model", "echo"],
        ["--api-key", "cli-key", "chat", "-p", "x", "--model", "echo"],
        ("env", {"NOVITA_API_KEY": ""}), ["--api-key", "cli-key", "chat", "-p", "x", "--model", "echo"],
    ]),
    ("stream", [
        stream("-p", "hola"),
        streamj("-p", "hola"),
        stream("-p", "x", "--model", "echostream"),
        streamj("-p", "x", "--model", "echostream"),
        stream("-p", "x", "--model", "ssebad"),
        streamj("-p", "x", "--model", "ssebad"),
        stream("-p", "x", "--model", "ssedone"),
        stream("-p", "x", "--model", "ssecrlf"),
        stream("-p", "x", "--model", "ssenel"),
        stream("-p", "x", "--model", "sseansi"),
        streamj("-p", "x", "--model", "sseansi"),
        stream("-p", "x", "--model", "echostream", "--temperature", "0.25", "--max-tokens", "7"),
        sess("status"),
    ]),
    ("stream errors", [
        stream("-p", "x", "--model", "ssemidempty"),
        stream("-p", "x", "--model", "sseempty"),
        stream("-p", "x", "--model", "ssenumber"),
        stream("-p", "x", "--model", "missing"),
        streamj("-p", "x", "--model", "missing"),
        ["--api-key", "http401", "stream", "-p", "x"],
        ["--api-key", "http401", "--json", "stream", "-p", "x"],
        ["--api-key", "http500", "stream", "-p", "x"],
        ["stream", "-p", "x"],
        ["--json", "stream", "-p", "x"],
        stream("-p", "x", "--model", "ssebad", "--temperature", "bad"),
    ]),
    ("models", [
        models(), modelsj(),
        ("env", {"NOVITA_API_KEY": "http401"}), models(), modelsj(),
        ("env", {"NOVITA_API_KEY": "http500"}), models(),
        ("env", {"NOVITA_API_KEY": "junk"}), models(),
        ("env", {"NOVITA_API_KEY": "nondict"}), models(),
        ("env", {"NOVITA_API_KEY": "nodata"}), models(),
        ("env", {"NOVITA_API_KEY": "dictdata"}), models(),
        ("env", {"NOVITA_API_KEY": "listitem"}), models(),
        ("env", {"NOVITA_API_KEY": ""}), ["models"], ["--json", "models"],
        ["--api-key", "http500", "models"],
    ]),
    ("test", [
        ["test"], test(), testj(),
        ["--api-key", "sk-test", "test", "--model", "echo"],
        ["--json", "--api-key", "sk-test", "test", "--model", "echo"],
        ["--api-key", "sk-test", "--model", "echo", "test", "--model", "echo2"],
        ("env", {"NOVITA_API_KEY": "sk-env"}), ["test", "--model", "echo"],
        ["test", "--model", "missing"],
        ["test", "--model", "server500"],
        ["--json", "test", "--model", "missing"],
    ]),
    ("config", [
        cfg("path"), cfgj("path"),
        cfg("get"), cfgj("get"), cfg("get", "api_key"), cfgj("get", "api_key"), cfg("get", ""),
        cfg("set", "api_key", "short"),
        cfg("set", "api_key", "sk-1234567890abcd"),
        cfg("get", "api_key"), cfgj("get", "api_key"), cfg("get"), cfgj("get"),
        cfg("set", "api_key", "ñandú12345"),
        cfg("get", "api_key"), cfgj("get", "api_key"),
        cfg("set", "default_model", "deepseek/deepseek-v3.2"),
        cfg("get", "default_model"), cfg("get", "unknown"),
        cfg("delete", "default_model"), cfg("delete", "default_model"),
        cfg("get"), cfgj("get"),
        cfg("delete", "api_key"), cfg("get"), cfgj("get"),
        cfg("set", "api_key", "a"),
    ]),
    ("config broken files", [
        home_file(".config/cli-anything-novita/config.json", "{"),
        cfg("get"), cfg("set", "api_key", "x"), cfg("get"),
    ]),
    ("config non-object file", [
        home_file(".config/cli-anything-novita/config.json", "[1, 2]"),
        cfg("get"), cfgj("get"), cfg("get", "api_key"), cfg("delete", "api_key"),
    ]),
    ("config invalid utf8", [
        ("sh", "mkdir -p ../home/.config/cli-anything-novita && printf '\\377\\376' > ../home/.config/cli-anything-novita/config.json"),
        cfg("get"), cfg("set", "api_key", "x"),
    ]),
    ("config read-only and link", [
        cfg("set", "api_key", "sk-1234567890"),
        ("sh", "chmod 444 ../home/.config/cli-anything-novita/config.json"),
        cfg("set", "api_key", "otra"),
        cfg("get", "api_key"),
        ("sh", "chmod 644 ../home/.config/cli-anything-novita/config.json && mv ../home/.config/cli-anything-novita/config.json ../home/.config/cli-anything-novita/real.json && ln -s real.json ../home/.config/cli-anything-novita/config.json"),
        cfg("set", "default_model", "m"),
        cfg("get"), cfgj("path"),
    ]),
    ("session seeded history", [
        home_file(".cli-anything-novita/session.json", '{\n  "messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}],\n  "history": [{"command": "c1", "result": {"ok": true}, "timestamp": "2026-01-01 00:00:00"}, {"command": "c2", "result": {}, "timestamp": "2026-01-02 00:00:00"}, {"command": "c3", "result": {"x": [1, "ñ"]}, "timestamp": "2026-01-03 00:00:00"}]\n}'),
        sess("status"), sessj("status"),
        sess("history"), sessj("history"),
        sess("history", "--limit", "0"), sess("history", "--limit", "1"), sess("history", "--limit", "2"),
        sess("history", "--limit", "100"), sess("history", "--limit", "-1"), sess("history", "--limit", "-100"),
        sessj("history", "--limit", "0"), sessj("history", "--limit", "-1"),
        sess("status"),
    ]),
    ("session broken files", [
        home_file(".cli-anything-novita/session.json", "{"),
        sess("status"), sess("history"), sess("history", "--json"),
        sess("clear"), sess("status"),
        ("sh", "printf '%s' '[]' > ../home/.cli-anything-novita/session.json"),
        sess("status"), sessj("status"),
    ]),
    ("session clear and read-only", [
        sess("clear"), sessj("clear"), sess("status"),
        chat("-p", "hola", "--model", "echo"),
        sess("status"),
        ("sh", "chmod 444 ../home/.cli-anything-novita/session.json"),
        chat("-p", "otra", "--model", "echo"),
        stream("-p", "otra", "--model", "ssedone"),
        sess("status"),
    ]),
    ("session odd shapes", [
        home_file(".cli-anything-novita/session.json", '{"messages": {"a": 1}, "history": "abcd"}'),
        sess("status"),
        sess("history", "--limit", "2"),
        chat("-p", "x", "--model", "echo"),
        sess("status"),
    ]),
    ("--describe", [["--describe"]]),
    ("interactive mode", [[], ["repl"]]),
]

ACCEPTED = {
    "--describe": ("Blood answers --describe with its own description", answers_describe("cli-anything-novita", [
        "chat", "config delete", "config get", "config path", "config set", "models",
        "session clear", "session history", "session status", "stream", "test",
    ])),
    "interactive mode": ("the interactive mode is not ported", interactive_not_ported("cli-anything-novita")),
}

IO = {
    "plain": ["config", "path"], "json": ["--json", "config", "path"], "bad": ["chat", "-p", "x"],
    "own": [
        {"name": "stream stdout /dev/full", "args": ["stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "full", "exit": 120},
        {"name": "stream stdout closed pipe", "args": ["stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "closed", "exit": 1},
        {"name": "stream json stdout /dev/full", "args": ["--json", "stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "full", "exit": 120},
        {"name": "stream json stdout closed pipe", "args": ["--json", "stream", "-p", "hola"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "closed", "exit": 1},
        {"name": "models stdout /dev/full", "args": ["models"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "full", "exit": 120},
        {"name": "models stdout closed pipe", "args": ["models"], "env": {"NOVITA_API_BASE": BASE, "NOVITA_API_KEY": "sk-test"}, "out": "closed", "exit": 1},
        {"name": "error json stdout closed pipe", "args": ["--json", "chat", "-p", "x"], "out": "closed", "exit": 1},
        {"name": "error plain stderr closed pipe", "args": ["chat", "-p", "x"], "err": "closed", "exit": 120},
    ],
}
