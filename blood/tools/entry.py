"""Where a harness's command comes from: the console script in its setup.py or pyproject.toml.
  entry.py NAME          prints "module function" of the command
  entry.py --prog NAME   prints the command name
  from entry import entry, program
The console script is read from the AST of setup.py (never run) or [project.scripts] in pyproject.toml.
A harness that declares no console script is an error naming its folder; so is one whose console script
isn't written out literally (a variable, or setup.cfg). tomllib is imported only when a pyproject.toml is read
and needs Python 3.11+. The harnesses in NOT_PYTHON aren't Python packages and have no console script to read."""
import ast, pathlib, sys

# Harnesses in this repo that aren't Python packages: pip installs no command for them.
NOT_PYTHON = {
    "sketch": "a Node package (its command is sketch-cli)",
}

def _fail(name, why):
    raise SystemExit(f"{name}: {why}")

def _split_entry(name, s, where):
    if not isinstance(s, str) or "=" not in s or ":" not in s:
        _fail(name, f"cannot read console script {s!r} in {where} (expected name=module:function)")
    cmd, _, target = s.partition("=")
    mod, _, fn = target.partition(":")
    cmd, mod, fn = cmd.strip(), mod.strip(), fn.strip()
    if not cmd or not mod or not fn:
        _fail(name, f"cannot read console script {s!r} in {where} (expected name=module:function)")
    return cmd, mod, fn

def _setup_py_scripts(name, p):
    """The first console script declared literally in setup.py, or None if there is none."""
    try:
        tree = ast.parse(p.read_text(), filename=str(p))
    except (OSError, SyntaxError) as e:
        _fail(name, f"cannot read {p}: {e}")
    found = None; uncertain = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call): continue
        f = node.func
        if not ((isinstance(f, ast.Name) and f.id == "setup") or (isinstance(f, ast.Attribute) and f.attr == "setup")):
            continue
        for kw in node.keywords:
            if kw.arg != "entry_points": continue
            val = kw.value
            if not isinstance(val, ast.Dict):
                _fail(name, f"entry_points in {p} is not written out as a literal dictionary")
            for k, v in zip(val.keys, val.values):
                if k is None or not isinstance(k, ast.Constant) or not isinstance(k.value, str):
                    uncertain = f"entry_points in {p} has a key that isn't a literal string"; continue
                if k.value != "console_scripts": continue
                if not isinstance(v, (ast.List, ast.Tuple)):
                    _fail(name, f"console_scripts in {p} is not written out as a literal list")
                items = []
                for el in v.elts:
                    if not (isinstance(el, ast.Constant) and isinstance(el.value, str)):
                        _fail(name, f"console_scripts in {p} is not written out as string literals")
                    items.append(el.value)
                if items and found is None:
                    found = _split_entry(name, items[0], str(p))
    if found is None and uncertain: _fail(name, uncertain)
    return found

def _pyproject_scripts(name, p):
    """The first console script in [project.scripts] of pyproject.toml, or None if there is none."""
    try:
        text = p.read_text()
    except OSError as e:
        _fail(name, f"cannot read {p}: {e}")
    try:
        import tomllib
    except ImportError:
        _fail(name, f"cannot read {p}: tomllib is missing (needs Python 3.11 or newer; this is {sys.version.split()[0]})")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        _fail(name, f"cannot read {p}: {e}")
    project = data.get("project")
    if project is None: return None
    if not isinstance(project, dict): _fail(name, f"[project] in {p} is not a table")
    scripts = project.get("scripts")
    if scripts is None: return None
    if not isinstance(scripts, dict): _fail(name, f"[project.scripts] in {p} is not a table")
    for cmd, target in scripts.items():
        if not isinstance(target, str) or ":" not in target:
            _fail(name, f"cannot read console script {cmd!r} in [project.scripts] of {p} (expected module:function)")
        mod, _, fn = target.partition(":")
        mod, fn = mod.strip(), fn.strip()
        if not str(cmd).strip() or not mod or not fn:
            _fail(name, f"cannot read console script {cmd!r} in [project.scripts] of {p} (expected module:function)")
        return str(cmd).strip(), mod, fn
    return None

def _declared(name):
    if name in NOT_PYTHON:
        _fail(name, f"not a Python harness ({NOT_PYTHON[name]}); there is no console script to read")
    h = pathlib.Path(__file__).resolve().parents[2] / name / "agent-harness"
    setup = h / "setup.py"
    if setup.exists():
        got = _setup_py_scripts(name, setup)
        if got: return got
    pyproject = h / "pyproject.toml"
    if pyproject.exists():
        got = _pyproject_scripts(name, pyproject)
        if got: return got
    if (h / "setup.cfg").exists():
        _fail(name, f"declares no literal console script in setup.py or [project.scripts] in pyproject.toml; setup.cfg is not read")
    _fail(name, f"declares no console script in setup.py or pyproject.toml")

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
