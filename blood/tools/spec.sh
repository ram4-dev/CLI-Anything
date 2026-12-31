#!/usr/bin/env bash
# spec.sh NAME [module:attr]  regenerate adapters/NAME/spec.blood from ../NAME/agent-harness, with the command name
# its setup.py declares. If the root command isn't found by itself, name it once: it's kept in adapters/NAME/spec.entry.
set -euo pipefail
command -v python3 >/dev/null 2>&1 || { echo "python3 (3.9 or newer) is required to read the harness's console script" >&2; exit 1; }
cd "$(dirname "$0")/.."; n="$1"; u="${n//-/_}"; [ -z "${2:-}" ] || echo "$2" > "adapters/$n/spec.entry"
prog="$(python3 tools/entry.py --prog "$n")"
entry="$(cat "adapters/$n/spec.entry" 2>/dev/null || { set -- $(python3 tools/entry.py "$n"); echo "$1"; })"
extra=(); [ -f "adapters/$n/requirements.txt" ] && extra=(--with "adapters/$n/requirements.txt")
PYTHONDONTWRITEBYTECODE=1 tools/py.sh ${extra[@]+"${extra[@]}"} --pythonpath "../$n/agent-harness" python tools/gen_spec.py "$entry" "$prog" "$u" > "adapters/$n/spec.blood.tmp"
mv "adapters/$n/spec.blood.tmp" "adapters/$n/spec.blood"
