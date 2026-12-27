#!/usr/bin/env bash
# run.sh NAME [parity.py options]   with the pinned Python dependencies, plus adapters/NAME/requirements.txt if it exists
cd "$(dirname "$0")/.."; extra=(); [ -f "adapters/$1/requirements.txt" ] && extra=(--with-requirements "adapters/$1/requirements.txt")
exec uv run -q --no-project --python 3.12 --with-requirements tools/requirements.txt ${extra[@]+"${extra[@]}"} python parity/parity.py "$@"
