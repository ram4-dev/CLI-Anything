#!/usr/bin/env bash
# py.sh [--with FILE]... [--pythonpath DIR] COMMAND [ARG...]   runs COMMAND (normally `python ...`) with Python 3.12.13
# and only the packages fixed by tools/requirements.txt and each --with requirements file.
# 3.12.13 is the one version that compares: it is set here, once, in python_version (tools/py_test.sh reads it from
# here). uv uses only the Pythons it manages (`UV_PYTHON_PREFERENCE=only-managed`), downloads 3.12.13 if it's missing,
# and never falls back to another Python or the system's; if it can't download it, uv's error names the version.
# The environment is isolated (`uv run --isolated`): the compared harness never sees packages from the system's Python
# (Debian's dist-packages), an activated virtual environment or a .venv in the current folder.
# --pythonpath DIR is the only way to add a folder: spec.sh needs it to import the harness.
set -euo pipefail; here="$(cd "$(dirname "$0")/.." && pwd -P)"; req=(--with-requirements "$here/tools/requirements.txt"); pypath=""
python_version=3.12.13
unset PYTHONPATH PYTHONHOME
while :; do case "${1:-}" in
  --with) req+=(--with-requirements "$2"); shift 2 ;;
  --pythonpath) pypath="$2"; shift 2 ;;
  *) break ;;
esac; done
[ -z "$pypath" ] || export PYTHONPATH="$pypath"
export UV_PYTHON_PREFERENCE=only-managed _PY_SH=1
exec uv run -q --no-project --isolated --python "$python_version" "${req[@]}" -- "$@"
