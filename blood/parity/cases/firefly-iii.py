"""Every command against parity/fake_firefly-iii.py."""
import atexit, json, pathlib, urllib.request
from _server import start
from _checks import answers_describe
from tmpdir import mkdtemp

PORT = start("fake_firefly-iii.py")
U = f"http://127.0.0.1:{PORT}"
SERIAL = True
ENV = {"FIREFLY_III_BASE_URL": U, "FIREFLY_III_PAT": "testtoken"}
both = lambda *a: [list(a), ["--json", *a]]

CASES = [
    ("accounts list", both("accounts", "list") + both("accounts", "list", "--type", "asset", "--limit", "2", "--page", "3")
        + both("accounts", "list", "--type", "all") + both("accounts", "list", "--type", "bogus")),
    ("missing config", [("env", {"FIREFLY_III_BASE_URL": "", "FIREFLY_III_PAT": ""}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": U, "FIREFLY_III_PAT": ""}), *both("accounts", "list"),
        ("env", {"FIREFLY_III_BASE_URL": "", "FIREFLY_III_PAT": "testtoken"}), *both("accounts", "list")]),
]

ACCEPTED = {}

IO = {
    "plain": ["accounts", "list"], "json": ["--json", "accounts", "list"], "bad": ["nope"], "env": ENV,
}
