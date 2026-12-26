#!/usr/bin/env bash
# run.sh NAME [parity.py options]   with the pinned Python dependencies
cd "$(dirname "$0")/.."; exec uv run -q --no-project --python 3.12 --with-requirements tools/requirements.txt python parity/parity.py "$@"
