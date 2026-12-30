"""Every command against parity/fake_minimax.py; the MINIMAX_BASE_URL override always points at it."""
import atexit, json, os, pathlib, shutil, sys
from tmpdir import mkdtemp
from _server import start
from _checks import interactive_not_ported, answers_describe

PORT = start("fake_minimax.py")
PORT2 = start("fake_minimax.py")
BASE = f"http://127.0.0.1:{PORT}"
KEY = "sk-test-key-1234567890"
ENV = {"MINIMAX_BASE_URL": BASE, "MINIMAX_API_KEY": KEY}

def setenv(**k):
    return ("env", {**ENV, **k})

both = lambda *a: [list(a), ["--json", *a]]
def tts2(text, name, *extra):
    return [["tts", "-t", text, "-o", name + "-p.mp3", *extra], ["--json", "tts", "-t", text, "-o", name + "-j.mp3", *extra]]
ALL_ARGS = []

def only_request_detail(python, blood):
    """The connection error detail from requests and from Blood differ; the prefix, exit code and absence of the key match."""
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != len(bl) or pf != bf:
        return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or pc != 1:
            return False
        if "sk-secreto" in po + pe + bo + be:
            return False
        if po == bo and pe == be:
            continue
        is_stream = "stream" in pa
        prefix = "MiniMax streaming error: " if is_stream else "MiniMax TTS error: "
        if "--json" in pa:
            if pe != "" or be != "":
                return False
            try:
                pj, bj = json.loads(po), json.loads(bo)
            except ValueError:
                return False
            if pj.get("type") != "RuntimeError" or bj.get("type") != "RuntimeError":
                return False
            if not pj.get("error", "").startswith(prefix) or not bj.get("error", "").startswith(prefix):
                return False
        else:
            if po != "" or bo != "":
                return False
            if not pe.startswith("Error: " + prefix) or not be.startswith("Error: " + prefix):
                return False
    return True

def int_range_message(python, blood):
    (pl, pf), (bl, bf) = python, blood
    if len(pl) != 1 or len(bl) != 1 or pf != bf:
        return False
    (pa, pc, po, pe), (ba, bc, bo, be) = pl[0], bl[0]
    return pa == ba == ["tts", "-t", "x", "--pitch", "1.5"] and pc == bc == 2 and po == bo == "" and pe.endswith("'1.5' is not a valid integer range.\n") and be == pe.replace("integer range.", "integer.")

CASES = [
    ("help everywhere", [["--help"], ["chat", "--help"], ["stream", "--help"], ["tts", "--help"],
        ["config", "--help"], ["config", "set", "--help"], ["config", "get", "--help"], ["config", "delete", "--help"],
        ["config", "path", "--help"], ["session", "--help"], ["session", "status", "--help"],
        ["session", "history", "--help"], ["session", "clear", "--help"], ["models", "--help"], ["voices", "--help"],
        ["test", "--help"], ["--json", "--help"], ["--help", "--json"]]),
    ("usage errors", [["nope"], ["chat"], ["chat", "-p"], ["tts"], ["tts", "-t", "x", "--speed", "0.4"],
        ["tts", "-t", "x", "--speed", "2.1"], ["tts", "-t", "x", "--vol", "-0.1"], ["tts", "-t", "x", "--pitch", "13"],
        ["tts", "-t", "x", "--sample-rate", "123"],
        ["tts", "-t", "x", "--bitrate", "123"], ["tts", "-t", "x", "--format", "wav"], ["tts", "-t", "x", "--channel", "3"],
        ["chat", "-p", "x", "--temperature", "hot"], ["chat", "-p", "x", "--max-tokens", "1.5"],
        ["--api-key"], ["-x"], ["config"], ["config", "set", "bad", "v"], ["config", "set", "api_key"],
        ["config", "delete"], ["session", "nope"], ["--json=1", "models"], ["chat", "-p", "x", "--model"]]),
    ("catalogues", both("models") + both("models", "--tts") + both("voices") + [["models", "extra"]]),
    ("chat", [setenv(), *both("chat", "-p", "hola"), *both("chat", "-p", "hola", "--model", "MiniMax-M2.7"),
        *both("--model", "RAIZ", "chat", "-p", "echo"), *both("--model", "RAIZ", "chat", "-p", "echo", "--model", "CMD"),
        *both("chat", "-p", "echo", "--temperature", "0.25", "--max-tokens", "9", "--model", "echomodel"),
        *both("chat", "-p", "echo", "--temperature", "1"), *both("chat", "-p", "echo", "--max-tokens", "-3"),
        *both("--api-key", "sk-otra-clave", "chat", "-p", "echo"), *both("chat", "-p", "echo", "--model", "")]),
    ("chat shapes", [setenv(), *[step for p in ["usage-empty", "usage-null", "no-choices", "choices-null", "choices-empty",
        "msg-missing", "content-num", "content-dict", "content-multiline", "result-list"] for step in both("chat", "-p", p)]]),
    ("chat errors", [setenv(), *[step for p in ["bad-json", "bad-json-long", "status-404", "status-500", "status-204"]
        for step in both("chat", "-p", p)]]),
    ("session work", [setenv(), ["chat", "-p", "uno"], ["chat", "-p", "dos"], *both("session", "status"),
        *both("session", "history"), *both("session", "history", "--limit", "1"), *both("session", "history", "--limit", "0"),
        *both("session", "history", "-n", "-1"), *both("session", "history", "--limit", "99"),
        *both("session", "clear"), *both("session", "status"), *both("session", "history"), ["chat", "-p", "tres"]]),
    ("stream", [setenv(), ["stream", "-p", "hola"], ["--json", "stream", "-p", "hola"],
        ["stream", "-p", "hola", "--model", "M2", "--temperature", "0.5", "--max-tokens", "4"],
        ["--model", "RAIZ", "stream", "-p", "hola"], ["stream", "-p", "no-data-prefix"], ["stream", "-p", "nodelta"],
        ["stream", "-p", "empty"], ["stream", "-p", "nochoices"], ["stream", "-p", "content-num"],
        ["--json", "stream", "-p", "nochoices"], ["stream", "-p", "status-500"], ["--json", "stream", "-p", "status-404"],
        ["session", "status"], ["session", "history"]]),
    ("tts", [setenv(), *tts2("hola", "hola"), *tts2("hola", "out2", "--model", "speech-2.6-hd",
        "--voice", "English_Lucky_Robot", "--speed", "1.5", "--vol", "0.5", "--pitch", "-5", "--sample-rate", "44100",
        "--bitrate", "256000", "--format", "pcm", "--channel", "2"),
        *tts2("echo-request", "req"),
        *tts2("empty", "empty1"),
        *tts2("api-error", "e1"), *tts2("api-error-missing", "e2"),
        *tts2("api-error-string", "e3"), *tts2("api-error-zero-float", "e4"),
        *tts2("badhex", "h1"), *tts2("oddhex", "h2"),
        *tts2("mixed", "h3"), *tts2("data-null", "h4"),
        *tts2("audio-num", "h5"), *tts2("bad-event", "h6"),
        *tts2("status-500", "h7"), *tts2("status-404", "h8")]),
    ("session broken files", [setenv(),
        ("write", ".cli-anything-minimax/session.json", "{"), *both("session", "status"), *both("session", "history"),
        ["chat", "-p", "hola"], *both("session", "status"),
        ("write", ".cli-anything-minimax/session.json", '{"messages": 5}'), *both("session", "status"), ["session", "clear"],
        ("write", ".cli-anything-minimax/session.json", '{"messages": "abc", "history": "xyz"}'), *both("session", "status"),
        *both("session", "history", "--limit", "2"), ["chat", "-p", "hola"],
        ("write", ".cli-anything-minimax/session.json", "[1, 2]"), *both("session", "status"), ["chat", "-p", "hola"],
        ("write", ".cli-anything-minimax/session.json", b"\xff\xfe"), *both("session", "status"), *both("session", "history")]),
    ("config", [setenv(),
        *both("config", "path"), *both("config", "get"), *both("config", "get", "api_key"), *both("config", "get", ""),
        *both("config", "set", "default_model", "MiniMax-M2.7"), *both("config", "get"), *both("config", "get", "default_model"),
        *both("config", "get", "api_key"), *both("config", "set", "api_key", "sk-corta"),
        *both("config", "get"), *both("config", "get", "api_key"),
        *both("config", "set", "api_key", "sk-una-clave-muy-larga-123456"),
        *both("config", "get"), *both("config", "get", "api_key"),
        *both("config", "delete", "default_model"), *both("config", "delete", "default_model"),
        *both("config", "delete", "api_key"), *both("config", "get"), *both("config", "delete", "api_key"),
        ("write", ".config/cli-anything-minimax/config.json", "{"), *both("config", "get"), *both("config", "set", "default_model", "x"),
        ("write", ".config/cli-anything-minimax/config.json", b"\xff"), *both("config", "get"), *both("config", "set", "default_model", "x")]),
    ("api key and base", [setenv(MINIMAX_API_KEY=""),
        ["chat", "-p", "echo"], ["--json", "chat", "-p", "echo"],
        ("write", ".config/cli-anything-minimax/config.json", '{"api_key": "sk-de-config"}'),
        ["chat", "-p", "echo"], ["--json", "chat", "-p", "echo"],
        *both("--api-key", "sk-cli", "chat", "-p", "echo"),
        *both("config", "set", "api_key", "sk-nueva-clave-larga"),
        setenv(MINIMAX_API_KEY="sk-de-env"),
        *both("chat", "-p", "echo"),
        *both("--model", "MROOT", "chat", "-p", "echo", "--model", ""),
        ("env", {**ENV, "MINIMAX_API_KEY": "", "MINIMAX_BASE_URL": BASE + "///"}),
        *both("chat", "-p", "echo"),
        ("env", {**ENV, "MINIMAX_API_KEY": "", "MINIMAX_BASE_URL": BASE + "/prefijo/"}),
        *both("chat", "-p", "echo"),
        ("write", "s.txt", b"\x00")]),
    ("base url not utf-8", [setenv(MINIMAX_BASE_URL=BASE + "/caf\udce9"),
        *both("chat", "-p", "echo"),
        setenv(MINIMAX_BASE_URL=BASE + "/\udce9/"),
        ["--json", "chat", "-p", "echo"],
        ["tts", "-t", "echo-request", "-o", "u8-p.mp3"], ["--json", "tts", "-t", "echo-request", "-o", "u8-j.mp3"]]),
    ("redirects drop the key", [setenv(),
        ["chat", "-p", "redirect-same"],
        ["chat", "-p", f"redirect:{PORT2}"],
        ["--json", "chat", "-p", f"redirect:{PORT2}"],
        ["stream", "-p", "redirect-same"],
        ["stream", "-p", f"redirect:{PORT2}"],
        ["tts", "-t", "redirect-same", "-o", "r1.mp3"],
        ["tts", "-t", f"redirect:{PORT2}", "-o", "r2.mp3"]]),
    ("server absent", [setenv(MINIMAX_BASE_URL="http://127.0.0.1:1"),
        *both("chat", "-p", "x"), *both("--api-key", "sk-secreto", "chat", "-p", "x")]),
    ("server absent streaming", [setenv(MINIMAX_BASE_URL="http://127.0.0.1:1"),
        ["stream", "-p", "x"], ["--json", "--api-key", "sk-secreto", "stream", "-p", "x"],
        ["tts", "-t", "x", "-o", "down.mp3"], ["--json", "--api-key", "sk-secreto", "tts", "-t", "x", "-o", "down2.mp3"]]),
    ("IntRange float message", [["tts", "-t", "x", "--pitch", "1.5"]]),
    ("missing key", [setenv(MINIMAX_API_KEY="", MINIMAX_BASE_URL=""),
        ["chat", "-p", "x"], ["--json", "chat", "-p", "x"], ["stream", "-p", "x"],
        ["tts", "-t", "x", "-o", "nope.mp3"], ["test"], ["--json", "test"],
        ["models"], ["voices"], ["config", "get", "api_key"]]),
    ("stdin is ignored", [setenv(), ("stdin", "texto de entrada\n"), ["chat", "-p", "echo"],
        ("stdin", None), ["chat", "-p", "hola"], ("stdin", ""), ["tts", "-t", "hola", "-o", "stdin.mp3"]]),
    ("interactive", [[], ["repl"]]),
    ("--describe", [["--describe"]]),
]

ACCEPTED = {
    "interactive": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-minimax")),
    "server absent streaming": ("requests' connection error text differs from Blood's detail", only_request_detail),
    "IntRange float message": ("Click 8.3 says 'integer range' for a float given to an IntRange; kit's Click says 'integer'", int_range_message),
    "--describe": ("Blood answers its own description; Python has no such option", answers_describe("cli-anything-minimax", [
        "chat", "config delete", "config get", "config path", "config set", "models",
        "session clear", "session history", "session status", "stream", "test", "tts", "voices",
    ])),
}

IO = {
    "plain": ["models"],
    "json": ["--json", "models"],
    "bad": ["nope"],
    "env": {"PATH": "/usr/bin:/bin"},
}
