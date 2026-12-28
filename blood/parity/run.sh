#!/usr/bin/env bash
# run.sh NAME [parity.py options]   with the pinned Python dependencies, plus adapters/NAME/requirements.txt if it exists,
# and without the packages of the system's Python: see tools/py.sh
cd "$(dirname "$0")/.."; extra=(); [ -f "adapters/$1/requirements.txt" ] && extra=(--with "adapters/$1/requirements.txt")
exec tools/py.sh ${extra[@]+"${extra[@]}"} python parity/parity.py "$@"
