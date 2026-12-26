#!/usr/bin/env bash
# spec.sh NAME [module:attr]  regenerate adapters/NAME/spec.blood from ../NAME/agent-harness
set -euo pipefail; cd "$(dirname "$0")/.."; n="$1"; u="${n//-/_}"
PYTHONPATH="../$n/agent-harness" uv run -q --no-project --python 3.12 --with-requirements tools/requirements.txt python tools/gen_spec.py "${2:-cli_anything.$u.${u}_cli:cli}" "cli-anything-$n" "$u" > "adapters/$n/spec.blood.tmp"
mv "adapters/$n/spec.blood.tmp" "adapters/$n/spec.blood"
