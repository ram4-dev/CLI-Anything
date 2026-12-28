#!/usr/bin/env python3
"""Compares the browser harness's validate_url with its Blood port on random URLs made of the pieces that matter.
  "$BLOOD" build urlcheck.main -o dist/urlcheck && tools/py.sh python tools/fuzz_urls.py [COUNT] [SEED]
Python must be the version parity/run.sh uses: urllib's rules change between patch releases."""
import importlib, json, os, pathlib, random, subprocess, sys, unicodedata
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from py_iso import ensure; ensure()

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "browser/agent-harness")); sys.dont_write_bytecode = True
count, seed = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000, int(sys.argv[2]) if len(sys.argv) > 2 else 1
R = random.Random(seed); pick = R.choice
FOLDS = [chr(c) for c in range(128, 0x30000) if not 0xD800 <= c < 0xE000 and set(unicodedata.normalize("NFKC", chr(c))) & set("/?#@:[]%.0127")]
DIGITS = [chr(c) for c in range(0x30000) if chr(c).isdecimal()]
ODD = list("\t\r\n \x00\x01\x1f\x7f\x85\xa0\u2003\u3000\u200bñÉİΣßK🗺") + list(":/?#@[]%.;,\\'\"-_+!v") + list("0123456789abfzAF")
SCHEMES = ["http", "https", "HTTP", "file", "javascript", "data", "chrome-extension", "about", "ftp", "a+b.c", "x_y", "1a", "", "vbscript", "ñ", "brave"]
def digits(n=3): return "".join(pick(DIGITS) if R.random() < .1 else pick("0123456789") for _ in range(R.randint(1, n)))
def v4(): return pick(["127.", "10.", "192.168.", "169.254.", "172.16.", "172.2" + digits(1) + ".", "172.31.", "172.1", "172.", "0.0.0.0", "1.", "127.0.0.1", "10.0.0.1"]) + ".".join(digits() for _ in range(R.randint(0, 3)))
def v6():
    parts = [pick(["", "", "0", "1", "fe80", "fd00", "fc00", "FDab", "fd1", "ffff", "12345", "g", "٣", v4()]) for _ in range(R.randint(1, 10))]
    return pick(["", "", "::"]) + ":".join(parts) + pick(["", "", "::", "%eth0", "%25En0", "%", "%a%b"])
def host(): return pick([v4, v4, v6, lambda: f"[{v6()}]", lambda: f"[{v6()}]", lambda: f"[{v4()}]", lambda: "[v" + pick(["1", "F", "z", ""]) + pick([".", ""]) + pick(["a", "", ":"]) + "]",
    lambda: pick(["localhost", "LOCALHOST", "localhost.", "a.es", "fd12", "fe80", "fc00", "fdab", "", "münchen.de", "[::1]", "[::]", "::1", "::"])])()
def url():
    s = pick(["", "", " ", "\n"]) + pick(SCHEMES) + pick([":", ":", ":", ":", ""]) + pick(["//"] * 8 + ["", "/", "///"]) + pick([""] * 4 + ["u@", "u:p@", "[x]@", "@", "a@b@", "127.0.0.1@", "É@"]) + host() + pick([""] * 3 + [":80", ":", ":x", "x", "É"]) + pick(["", "/", "/a?b#c", "?q", "#f", "/@x", "/[", "/℀", "?:["])
    for _ in range(pick([0, 0, 1, 1, 2, 4])):
        i = R.randint(0, len(s)); c = pick(FOLDS if R.random() < .15 else ODD); s = s[:i] + c + s[i + pick([0, 0, 1]):]
    return s
urls = [url() for _ in range(count)]
bad = 0
for env in ({}, {"BLOCK_PRIVATE": "true"}, {"BLOCK_PRIVATE": "1", "ALLOWED_SCHEMES": " HTTP, a+b.c,file,,ftp,É"}):
    os.environ.update({"CLI_ANYTHING_BROWSER_BLOCK_PRIVATE": "", "CLI_ANYTHING_BROWSER_ALLOWED_SCHEMES": "http,https", **{f"CLI_ANYTHING_BROWSER_{k}": v for k, v in env.items()}})
    security = importlib.reload(importlib.import_module("cli_anything.browser.utils.security"))
    want = [None if ok else why for ok, why in map(security.validate_url, urls)]
    p = subprocess.run([ROOT / "dist/urlcheck"], input="".join(json.dumps(u) + "\n" for u in urls).encode(), capture_output=True)
    got = [json.loads(l) for l in p.stdout.splitlines()]
    assert len(got) == len(want), (len(got), len(want), p.stderr[-500:])
    wrong = [(u, w, g) for u, w, g in zip(urls, want, got) if w != g]; bad += len(wrong)
    kinds = {}
    for w in want: k = (w or "allowed").split(":")[0]; kinds[k] = kinds.get(k, 0) + 1
    print(f"{env or 'defaults'}: {len(urls)} URLs, {len(wrong)} differ; Python said {kinds}")
    for u, w, g in wrong[:8]: print("   ", ascii(u), "\n      python", ascii(w), "\n      blood ", ascii(g))
sys.exit(bool(bad))
