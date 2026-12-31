"""Every command against parity/fake_mailchimp.py; the stand-in replaces the API base through
MAILCHIMP_BASE_URL, and a sitecustomize redirects the Python side's mailchimp.com requests to it."""
import json, pathlib, sys
from _server import start
from _checks import answers_describe, interactive_not_ported
from tmpdir import mkdtemp

PORT = start("fake_mailchimp.py")
BASE = f"http://127.0.0.1:{PORT}"
HARNESS = pathlib.Path(__file__).resolve().parents[3] / "mailchimp" / "agent-harness"
BOOT = pathlib.Path(mkdtemp("mailchimp-boot-"))
SITECUSTOMIZE = r'''
import os, site, sys
from urllib.parse import urlsplit
site.addsitedir(__HARNESS__)
import requests
_orig = requests.adapters.HTTPAdapter.send
def _send(self, request, **kwargs):
    base = os.environb.get(b"MAILCHIMP_BASE_URL")
    if base is not None:
        try:
            base_s = base.decode("utf-8")
        except UnicodeDecodeError:
            raise requests.exceptions.InvalidURL("MAILCHIMP_BASE_URL is not valid UTF-8")
        if base_s == "":
            raise requests.exceptions.InvalidURL("MAILCHIMP_BASE_URL is empty")
        b = base_s.rstrip("/")
        if b == "":
            raise requests.exceptions.InvalidURL("MAILCHIMP_BASE_URL is empty")
        parts = urlsplit(request.url)
        if parts.scheme == "https" and parts.hostname and parts.hostname.endswith(".api.mailchimp.com") and parts.path.startswith("/3.0"):
            suffix = parts.path[4:]
            request.url = b + suffix + (("?" + parts.query) if parts.query else "")
    parts = urlsplit(request.url)
    if parts.hostname not in ("127.0.0.1", "localhost", "::1", None):
        raise requests.exceptions.ConnectionError("non-local host blocked in tests")
    return _orig(self, request, **kwargs)
requests.adapters.HTTPAdapter.send = _send
'''.replace("__HARNESS__", repr(str(HARNESS)))
(BOOT / "sitecustomize.py").write_text(SITECUSTOMIZE)

ENV = {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE, "PYTHONPATH": str(BOOT)}
both = lambda *a: [list(a), ["--json", *a]]

CASES = [
    ("first commands", [
        *both("ping"),
        *both("ping", "list"),
        *both("lists", "list"),
        *both("lists", "list", "--count", "5", "--offset", "0"),
    ]),
    ("missing key", [
        ("env", {"MAILCHIMP_API_KEY": ""}), *both("ping"),
        ("env", {"MAILCHIMP_API_KEY": "nodash"}), *both("ping"),
        ("env", {"MAILCHIMP_API_KEY": "testkey-us1"}),
    ]),
]

ACCEPTED = {
    "--describe": ("Blood answers --describe with its own description; Python's Click has no such option", answers_describe("cli-anything-mailchimp", [])),
    "interactive mode": ("Blood refuses the interactive mode (kit.no_repl, exit 2) where Python opens the REPL", interactive_not_ported("cli-anything-mailchimp")),
}

IO = {
    "plain": ["ping"], "json": ["--json", "ping"], "bad": ["nope"],
    "env": {"MAILCHIMP_API_KEY": "testkey-us1", "MAILCHIMP_BASE_URL": BASE},
}
