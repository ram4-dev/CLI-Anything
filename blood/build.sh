#!/usr/bin/env bash
# build.sh [NAME...]  compile adapters into dist/
set -euo pipefail; cd "$(dirname "$0")"; [ -n "${BLOOD:-}" ] || . ./env.sh; B="$BLOOD"; mkdir -p dist
[ $# -gt 0 ] || set -- $(ls adapters)
for n in "$@"; do "$B" ${BLOOD_DB_DIR:+--db "$BLOOD_DB_DIR"} build "${n//-/_}.main" -o "dist/cli-anything-$n"; done
