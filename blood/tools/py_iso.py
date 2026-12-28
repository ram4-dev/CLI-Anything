"""Keep the Python entry points that compare against Blood on the isolated interpreter of tools/py.sh, even when
somebody runs them directly with a Python that sees the system's packages (Debian's dist-packages, an active virtual
environment that shares them, a .venv in the working directory, packages beside the interpreter). Comparisons must see
only the standard library and the packages pinned by tools/requirements.txt, the same on every machine. Add, before
importing anything that is not the standard library:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))   # whatever folder holds this file
    from py_iso import ensure; ensure()"""
import os, pathlib, site, sys

def isolated():
    """True only when tools/py.sh started this Python and it really sees nothing outside the standard library and the
    pinned packages: no system site-packages shared with the interpreter (pyvenv.cfg), no dist-packages or user
    site-packages on sys.path, and no packages beside the interpreter (sys.base_prefix)."""
    if os.environ.get("_PY_SH") != "1": return False
    cfg = pathlib.Path(sys.prefix) / "pyvenv.cfg"
    if not cfg.is_file(): return False
    for line in cfg.read_text().splitlines():
        key, _, value = line.partition("=")
        if key.strip().lower() == "include-system-site-packages" and value.strip().lower() == "true": return False
    user = site.getusersitepackages()
    base = sys.base_prefix + os.sep
    for p in sys.path:
        if not p: continue
        if p.endswith("dist-packages"): return False
        if p == user or p.startswith(user + os.sep): return False
        if p.startswith(base) and p.endswith("site-packages"): return False
    return True

def ensure(*with_files, pythonpath=None):
    """Replace this process with `tools/py.sh [--with FILE]... [--pythonpath DIR] python THIS_SCRIPT ARGS...` unless this
    is already the isolated Python of tools/py.sh. with_files: requirements files needed besides
    tools/requirements.txt, such as an adapter's requirements.txt (None and empty values are skipped). pythonpath: a
    folder the script needs to import from, such as the harness gen_spec.py reads. Whatever PYTHONPATH the shell had is
    dropped: it is a way for the system's packages to get back in."""
    if isolated(): return
    if os.environ.get("_PY_SH") == "1":
        raise SystemExit("this script already runs under tools/py.sh, and its Python still sees packages outside the "
                         "standard library and tools/requirements.txt: " + repr(sys.path))
    script = sys.argv[0]
    if not os.path.isfile(script):
        raise SystemExit("run this script through tools/py.sh: it can only re-run a script file, not " + repr(script))
    root = pathlib.Path(__file__).resolve().parent.parent
    args = [str(root / "tools/py.sh")]
    for f in with_files:
        if f: args += ["--with", str(f)]
    if pythonpath: args += ["--pythonpath", str(pythonpath)]
    os.execv(args[0], [*args, "python", os.path.abspath(script), *sys.argv[1:]])
