"""Mermaid Live Editor harness against the stand-in renderer `parity/fake_mermaid.py`."""
from _server import start
PORT = start("fake_mermaid.py")
URL = f"http://127.0.0.1:{PORT}"
RENDER = f"{URL}/renders"
LIVE = f"{URL}/live"
ENV = {"MERMAID_RENDERER_URL": RENDER, "MERMAID_LIVE_URL": LIVE}

CASES = [
    ("help", [["--help"], ["project", "--help"], ["project", "samples", "--help"]]),
    ("samples", [["project", "samples"], ["--json", "project", "samples"]]),
]
