#!/usr/bin/env bash
# py.sh [--with FILE]... [--pythonpath DIR] COMMAND [ARG...]   runs COMMAND (normally `python ...`) with Python 3.12 and
# only the packages fixed by tools/requirements.txt and each --with requirements file.
# The environment is isolated (`uv run --isolated`): the compared harness never sees packages from the system's Python
# (Debian's dist-packages), an activated virtual environment or a .venv in the current folder, even when uv falls back
# to the system's Python. --pythonpath DIR is the only way to add a folder: spec.sh needs it to import the harness.
set -euo pipefail; here="$(cd "$(dirname "$0")/.." && pwd -P)"; req=(--with-requirements "$here/tools/requirements.txt"); pypath=""
unset PYTHONPATH PYTHONHOME
while :; do case "${1:-}" in
  --with) req+=(--with-requirements "$2"); shift 2 ;;
  --pythonpath) pypath="$2"; shift 2 ;;
  *) break ;;
esac; done
[ -z "$pypath" ] || export PYTHONPATH="$pypath"
export _PY_SH=1
exec uv run -q --no-project --isolated --python 3.12 "${req[@]}" -- "$@"
