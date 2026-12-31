#!/usr/bin/env bash
# py_test.sh   proves the Python that compares against Blood (tools/py.sh, and the entry points that call
# tools/py_iso.py) is the exact version set in tools/py.sh (python_version, 3.12.13) and sees only the standard library
# and the packages pinned by tools/requirements.txt, on every machine:
#   - it is that exact version, not another 3.12 or the system's, even with uv's preference forced to only-system;
#   - a package planted in a virtual environment that shares the system's site-packages (what Debian's dist-packages
#     are) is not importable from the comparison Python, active in the shell or not, neither by the process nor by a
#     child of it (parity.py starts a harness per command), nor from a .venv in the working directory;
#   - with uv forced to the system's Python, none of its dist-packages folders reach sys.path;
#   - nothing beside the interpreter (sys.base_prefix) reaches sys.path either;
#   - a script that calls py_iso.ensure() re-runs itself isolated when started by a Python that sees those packages, and
#     does not loop when it is already isolated;
#   - --with FILE adds a requirements file besides tools/requirements.txt, the way a tool with its own dependencies
#     (store/fuzz_store.py and its requirements.txt) needs to be run, without giving up the isolation.
# The plain `uv run` that tools/py.sh replaced fails every one of these checks.
set -euo pipefail; cd "$(dirname "$0")/.."; root="$PWD"
python_version="$(sed -n 's/^python_version=//p' "$root/tools/py.sh")"
case "$python_version" in ''|*[!0-9.]*) echo "tools/py.sh doesn't set python_version (got '$python_version')" >&2; exit 1 ;; esac
export UV_PYTHON_PREFERENCE=only-managed
tmp_base="$(python3 "$root/tools/tmpdir.py" 2>/dev/null || echo "${TMPDIR:-/tmp}")"
box="$(mktemp -d "$tmp_base/py-test.XXXXXX")"; trap 'rm -rf "$box"' EXIT
fail=0; ok() { echo "✔ $*"; }; bad() { echo "✖ $*"; fail=1; }
if got="$("$root/tools/py.sh" python -c 'import platform; print(platform.python_version())' 2>&1)"; then got="$(printf '%s\n' "$got" | tail -1)"; else got="failed: $(printf '%s\n' "$got" | tail -1)"; fi
[ "$got" = "$python_version" ] && ok "the comparison Python is $python_version" || bad "the comparison Python is $got, not $python_version"
uv venv -q --no-project --python "$python_version" --system-site-packages "$box/leaky"
printf 'VALUE = 1\n' > "$(ls -d "$box"/leaky/lib/python*/site-packages | head -1)/cli_anything_shadow.py"
"$box/leaky/bin/python" -c 'import cli_anything_shadow' || { echo "the planted virtual environment can't see its own package"; exit 1; }
mkdir -p "$box/proj"; uv venv -q --no-project --python "$python_version" --system-site-packages "$box/proj/.venv"
printf 'VALUE = 1\n' > "$(ls -d "$box"/proj/.venv/lib/python*/site-packages | head -1)/cli_anything_shadow.py"

# run DIR SCRIPT: tools/py.sh python -c SCRIPT from DIR with the planted environment active; true when it exits 0.
run() { (export VIRTUAL_ENV="$box/leaky" PATH="$box/leaky/bin:$PATH"; cd "$1"; "$root/tools/py.sh" python -c "$2" >/dev/null 2>&1); }
run "$box" 'import cli_anything_shadow' && bad "a package of the active virtual environment reached the Python" || ok "an active virtual environment with the system's packages is ignored"
run "$box" 'import subprocess, sys
sys.exit(0 if subprocess.run([sys.executable, "-c", "import cli_anything_shadow"], capture_output=True).returncode == 0 else 1)' \
  && bad "a package of the active virtual environment reached a child Python" || ok "its child processes are clean too"
run "$box/proj" 'import cli_anything_shadow' && bad "a package of ./.venv reached the Python" || ok "./.venv in the working directory is ignored"
run "$box" 'import click, requests, mcp, defusedxml, prompt_toolkit' || bad "the pinned packages are missing"
run "$box" 'import sys
bad = [p for p in sys.path if p.endswith("dist-packages") or (p.startswith(sys.base_prefix) and p.endswith("site-packages"))]
assert not bad, bad' && ok "dist-packages and the packages beside the interpreter stay off sys.path" || bad "sys.path holds dist-packages or packages beside the interpreter"
run_system() { (export VIRTUAL_ENV="$box/leaky" PATH="$box/leaky/bin:$PATH" UV_PYTHON_PREFERENCE=only-system; cd "$box"; "$root/tools/py.sh" python -c "$1" >/dev/null 2>&1); }
run_system 'import sys
assert sys.version.split()[0] == "'"$python_version"'", sys.version
bad = [p for p in sys.path if p.endswith("dist-packages") or (p.startswith(sys.base_prefix) and p.endswith("site-packages"))]
assert not bad, bad' && ok "with uv forced to the system's Python, the managed $python_version runs and its dist-packages stay off sys.path" || bad "with uv forced to the system's Python, the managed $python_version or its clean sys.path failed"

# The guard entry points call: a script re-runs itself under tools/py.sh, and stops when already there.
cat > "$box/probe.py" <<'EOF'
import os, sys
sys.path.insert(0, os.environ["BLOOD_TOOLS"])
from py_iso import ensure; ensure()
try:
    import cli_anything_shadow; state = "leaked"
except ImportError:
    state = "clean"
print("ran", os.environ.get("_PY_SH"), state)
EOF
export BLOOD_TOOLS="$root/tools"
leaky_out="$(cd "$box"; VIRTUAL_ENV="$box/leaky" PATH="$box/leaky/bin:$PATH" "$box/leaky/bin/python" "$box/probe.py" 2>&1 | tail -1 || true)"
[ "$leaky_out" = "ran 1 clean" ] && ok "py_iso.ensure() moves a leaky Python to the isolated one" || bad "py_iso.ensure() did not isolate a leaky Python: $leaky_out"
iso_out="$(cd "$box"; "$root/tools/py.sh" python "$box/probe.py" 2>&1 | tail -1 || true)"
[ "$iso_out" = "ran 1 clean" ] && ok "py_iso.ensure() does nothing when already isolated" || bad "py_iso.ensure() under tools/py.sh: $iso_out"

# --with FILE adds a requirements file besides tools/requirements.txt; nothing else comes along.
printf 'pyyaml==6.0.5\n' > "$box/extra.txt"
"$root/tools/py.sh" python -c 'import yaml' >/dev/null 2>&1 && bad "a package outside the pinned requirements is importable" || ok "only the pinned packages are importable by default"
"$root/tools/py.sh" --with "$box/extra.txt" python -c 'import yaml, click, requests' >/dev/null 2>&1 \
  && ok "--with FILE adds its requirements on top of the pinned ones" || bad "--with FILE did not add its requirements"
(cd "$box"; VIRTUAL_ENV="$box/leaky" PATH="$box/leaky/bin:$PATH" "$root/tools/py.sh" --with extra.txt python -c 'import yaml' >/dev/null 2>&1) \
  && ok "--with FILE takes a path relative to the caller's folder" || bad "--with FILE did not take a relative path"
"$root/tools/py.sh" --with "$box/extra.txt" python -c 'import cli_anything_shadow' >/dev/null 2>&1 \
  && bad "--with FILE let a system package in" || ok "--with FILE keeps the isolation"

[ $fail = 0 ] && echo "✔ the comparison Python sees only the standard library and the pinned packages" || exit 1
