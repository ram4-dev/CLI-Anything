#!/usr/bin/env bash
# spec.sh NAME [module:attr]  regenerate adapters/NAME/spec.blood from ../NAME/agent-harness. If the root command isn't
# found by itself, name it once: it's kept in adapters/NAME/spec.entry.
set -euo pipefail; cd "$(dirname "$0")/.."; n="$1"; u="${n//-/_}"; [ -z "${2:-}" ] || echo "$2" > "adapters/$n/spec.entry"
entry="$(cat "adapters/$n/spec.entry" 2>/dev/null || { set -- $(python3 tools/entry.py "$n"); echo "$1"; })"
extra=(); [ -f "adapters/$n/requirements.txt" ] && extra=(--with-requirements "adapters/$n/requirements.txt")
PYTHONPATH="../$n/agent-harness" PYTHONDONTWRITEBYTECODE=1 uv run -q --no-project --python 3.12 --with-requirements tools/requirements.txt ${extra[@]+"${extra[@]}"} python tools/gen_spec.py "$entry" "cli-anything-$n" "$u" > "adapters/$n/spec.blood.tmp"
mv "adapters/$n/spec.blood.tmp" "adapters/$n/spec.blood"
