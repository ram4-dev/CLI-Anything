"""entry.py NAME: prints "module function" of the program cli-anything-NAME, from the harness's setup.py or pyproject.toml."""
import pathlib, re, sys
def entry(name):
    h = pathlib.Path(__file__).resolve().parents[2] / name / "agent-harness"
    for f in ("setup.py", "pyproject.toml"):
        if (h / f).exists():
            m = re.search(r"cli-anything-[\w-]+[\"']?\s*=\s*[\"']?([\w.]+):(\w+)", (h / f).read_text())
            if m: return m[1], m[2]
    u = name.replace("-", "_"); return f"cli_anything.{u}.{u}_cli", "main"
if __name__ == "__main__": print(*entry(sys.argv[1]))
