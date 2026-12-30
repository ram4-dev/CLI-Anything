"""WireMock admin API, compared against parity/fake_wiremock.py (the real server is tested apart)."""
from _server import start
PORT = start("fake_wiremock.py")
H = ["--host", "127.0.0.1", "--port", str(PORT)]
SERIAL = True

def sh(cmd): return ("sh", cmd)
SEED = sh(f'curl -s -X POST http://127.0.0.1:{PORT}/__admin/mappings -H "Content-Type: application/json" -d \'{{"request":{{"method":"GET","url":"/hola"}},"response":{{"status":200,"body":"hi \u00f1"}},"name":"saludo","metadata":{{"k":1}}}}\' > /dev/null')

CASES = [
    ("help", [["--help"], ["stub", "--help"], ["stub", "list", "--help"], ["status", "--help"]]),
    ("usage", [["nope"], ["stub"], ["stub", "nope"], ["stub", "list", "extra"], ["--port", "x", "status"], ["-x"]]),
    ("status", [
        sh(f'curl -s -X POST http://127.0.0.1:{PORT}/__admin/reset > /dev/null'),
        H + ["status"], ["--json"] + H + ["status"],
        ["--host", "127.0.0.1", "--port", "1", "status"], ["--json", "--host", "127.0.0.1", "--port", "1", "status"],
    ]),
    ("stub list", [
        sh(f'curl -s -X POST http://127.0.0.1:{PORT}/__admin/reset > /dev/null'),
        H + ["stub", "list"], ["--json"] + H + ["stub", "list"],
        SEED,
        H + ["stub", "list"], ["--json"] + H + ["stub", "list"],
        H + ["stub", "list", "--limit", "1"], H + ["stub", "list", "--limit", "0", "--offset", "5"],
        ["--host", "127.0.0.1", "--port", "1", "stub", "list"], ["--json", "--host", "127.0.0.1", "--port", "1", "stub", "list"],
    ]),
]
