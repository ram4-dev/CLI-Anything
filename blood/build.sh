#!/usr/bin/env bash
# build.sh [NAME...]  compile adapters into dist/<command name from the harness's setup.py>
set -euo pipefail; cd "$(dirname "$0")"; [ -n "${BLOOD:-}" ] || . ./env.sh; B="$BLOOD"; mkdir -p dist
[ $# -gt 0 ] || set -- $(ls adapters)
for n in "$@"; do
  prog="$(python3 tools/entry.py --prog "$n")"
  case "$prog" in ''|*/*) echo "bad command name '$prog' for $n" >&2; exit 1 ;; esac
  "$B" ${BLOOD_DB_DIR:+--db "$BLOOD_DB_DIR"} build "${n//-/_}.main" -o "dist/$prog"
done
