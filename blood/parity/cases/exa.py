from _server import start
from _checks import answers_describe, interactive_not_ported
PORT = start("fake_exa.py")
BASE = f"http://127.0.0.1:{PORT}"
ENV = {"EXA_API_KEY": "testkey", "EXA_BASE_URL": BASE}
both = lambda *a: [list(a), ["--json", *a]]
def env_both(extra, *a):
    return [("env", extra), *both(*a)]

CASES = [
    ("help everywhere", [["--help"], ["search", "--help"], ["contents", "--help"], ["server", "--help"], ["server", "status", "--help"]]),
    ("usage errors", [["search"], ["contents"], ["nope"], ["server"], ["server", "nope"], ["search", "q", "extra"],
        ["search", "q", "--type", "bogus"], ["search", "q", "--content", "bogus"], ["search", "q", "--freshness", "bogus"],
        ["search", "q", "--category", "bogus"], ["search", "q", "-n", "0"], ["search", "q", "-n", "101"], ["search", "q", "--num-results"], ["search", "q", "--include-domains"],
        ["search", "--jsn", "q"], ["search", "q", "-zq"], ["contents", "u", "--content"], ["contents", "u", "--freshness", "bogus"],
        ["contents", "u", "--content", "none"], ["--json", "nope"], ["--jsn", "search", "q"],
        ["search", "q", "--json"], ["contents", "u", "--json"], ["search", "q", "--json=true"], ["search", "q", "-n", "-5"],
        ["search", "q", "--num-results", "-5"], ["-n", "5", "search", "q"]]),
    ("non-integer range wording", [["search", "q", "-n", "x"], ["search", "q", "--num-results", "1.5"]]),
    ("search basic", both("search", "q") + [step for t in ("auto", "fast", "instant", "deep", "deep-reasoning", "DEEP") for step in both("search", "q", "--type", t)]
        + both("search", "q", "-n", "3") + both("search", "q", "--num-results", "1") + both("search", "q", "-n", "100")
        + both("search", "hola ñ 🗺️") + both("search", "") + both("search", "-ñ 🗺️")),
    ("search contents and freshness", [step for m in ("highlights", "text", "summary", "none") for step in both("search", "q", "--content", m)]
        + [step for f in ("smart", "always", "never") for step in both("search", "q", "--freshness", f)]
        + [step for m in ("highlights", "text", "summary") for step in both("search", "q", "--content", m, "--freshness", "never")]),
    ("search filters", [step for c in ("company", "people", "research-paper", "news", "personal-site", "financial-report") for step in both("search", "q", "--category", c)]
        + both("search", "q", "--include-domains", "a.com", "--include-domains", "b.com", "--exclude-domains", "c.com")
        + both("search", "q", "--from", "2024-01-01", "--to", "2024-02-01", "--location", "US")
        + both("search", "q", "--include-domains", "") + both("search", "q", "--location", "")),
    ("contents basic", both("contents", "https://example.com") + both("contents", "https://a.com", "https://b.com")
        + [step for m in ("text", "highlights", "summary") for step in both("contents", "https://a.com", "--content", m)]
        + [step for f in ("smart", "always", "never") for step in both("contents", "https://a.com", "--freshness", f)]
        + [step for m in ("text", "highlights", "summary") for f in ("always", "never") for step in both("contents", "https://a.com", "--content", m, "--freshness", f)]
        + both("contents", "hola ñ 🗺️")),
    ("server status", both("server", "status") + [("env", {"EXA_API_KEY": "badkey"}), *both("server", "status"),
        ("env", {"EXA_API_KEY": ""}), *both("server", "status"), ("env", {"EXA_API_KEY": "   "}), *both("server", "status")]),
    ("missing key search and contents", [("env", {"EXA_API_KEY": ""}), *both("search", "q"), *both("contents", "u"),
        ("env", {"EXA_API_KEY": "   "}), *both("search", "q"), ("env", {"EXA_API_KEY": "  testkey  "}), *both("search", "q")]),
    ("http and body errors", [step for q in ("http500", "http401", "badjson", "longbad", "emptybody", "spaces", "noresults",
        "nullresults", "strresults", "intresults", "bigresults", "resultnum", "badcost", "nullcost") for step in both("search", q)]
        + [step for u in ("http500", "badjson", "emptybody", "noresults", "resultnum") for step in both("contents", u)]),
    ("results shapes", both("search", "multi") + both("search", "odd") + both("search", "long")
        + both("contents", "https://multi") + both("contents", "https://odd") + both("contents", "https://empty")),
    ("server absent", [("env", {"EXA_BASE_URL": "http://127.0.0.1:1"}), *both("search", "q"), *both("contents", "https://x"), *both("server", "status")]),
    ("stdin ignored", [("stdin", "hola ñ\n"), ["--json", "search", "q"], ("stdin", None), ["contents", "https://a"]]),
    ("interactive mode", [[], ["--json"], ["repl"], ["--json", "repl"]]),
    ("--describe", [["--describe"]]),
]

def integer_range_wording(python, blood):
    """Only the shared kit's word differs: Click says 'integer range' for a non-integer in an IntRange option."""
    (pl, _), (bl, _) = python, blood
    if len(pl) != len(bl) or len(pl) != 2: return False
    for (pa, pc, po, pe), (ba, bc, bo, be) in zip(pl, bl):
        if pa != ba or pc != bc or pc != 2 or po != bo or po != "": return False
        if be != pe.replace(" is not a valid integer range.", " is not a valid integer."): return False
    return True

ACCEPTED = {
    "non-integer range wording": ("shared kit/click.blood says 'is not a valid integer' where Click says 'integer range'", integer_range_wording),
    "interactive mode": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-exa")),
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-exa", ["contents", "search", "server status"])),
}

IO = {
    "plain": ["server", "status"], "json": ["--json", "server", "status"], "bad": ["nope"], "env": ENV,
    "own": [
        {"name": "missing key plain", "args": ["search", "q"], "env": {"EXA_API_KEY": ""}, "exit": 1, "contains": "Error: EXA_API_KEY environment variable is not set."},
        {"name": "missing key plain stderr /dev/full", "args": ["search", "q"], "env": {"EXA_API_KEY": ""}, "err": "full", "exit": 120},
        {"name": "missing key plain stderr closed pipe", "args": ["search", "q"], "env": {"EXA_API_KEY": ""}, "err": "closed", "exit": 1},
        {"name": "missing key --json", "args": ["--json", "search", "q"], "env": {"EXA_API_KEY": ""}, "exit": 1, "contains": "\"error\": \"EXA_API_KEY"},
        {"name": "missing key --json stdout /dev/full", "args": ["--json", "search", "q"], "env": {"EXA_API_KEY": ""}, "out": "full", "exit": 120},
        {"name": "missing key --json stdout closed pipe", "args": ["--json", "search", "q"], "env": {"EXA_API_KEY": ""}, "out": "closed", "exit": 1},
        {"name": "bad json error stderr closed pipe", "args": ["search", "badjson"], "env": ENV, "err": "closed", "exit": 1},
        {"name": "search result stdout /dev/full", "args": ["--json", "search", "q"], "env": ENV, "out": "full", "exit": 120},
        {"name": "search result stdout closed pipe", "args": ["--json", "search", "q"], "env": ENV, "out": "closed", "exit": 1},
    ],
}
