"""Where a harness's command comes from: its setup.py (or pyproject.toml) console script.
  entry.py NAME          prints "module function" of the command
  entry.py --prog NAME   prints the command name
  from entry import entry, program
If the harness declares no console script, the command is cli-anything-NAME and the entry is
cli_anything.<NAME>.<NAME>_cli:main."""
import pathlib, re, sys

def _declared(name):
    h = pathlib.Path(__file__).resolve().parents[2] / name / "agent-harness"
    for f in ("setup.py", "pyproject.toml"):
        p = h / f
        if p.exists():
            m = re.search(r"""["']?(cli-anything-[\w.-]+)["']?\s*=\s*["']?([\w.]+):(\w+)""", p.read_text())
            if m: return m[1], m[2], m[3]
    u = name.replace("-", "_")
    return f"cli-anything-{name}", f"cli_anything.{u}.{u}_cli", "main"

def program(name):
    """The command name the harness installs, from its setup.py or pyproject.toml."""
    return _declared(name)[0]

def entry(name):
    """The module and function the harness's command starts."""
    return _declared(name)[1:]

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] in ("--prog", "-p"):
        print(program(args[1]))
    elif len(args) == 1:
        print(*entry(args[0]))
    else:
        sys.exit("usage: entry.py NAME | entry.py --prog NAME")
