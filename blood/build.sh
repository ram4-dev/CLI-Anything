#!/usr/bin/env bash
# build.sh [NAME...]  compile adapters into dist/. BLOOD points at the pinned compiler (default: blood on PATH).
set -euo pipefail; cd "$(dirname "$0")"; B="${BLOOD:-blood}"; mkdir -p dist
[ $# -gt 0 ] || set -- $(ls adapters)
for n in "$@"; do "$B" ${BLOOD_DB_DIR:+--db "$BLOOD_DB_DIR"} build "${n//-/_}.main" -o "dist/cli-anything-$n"; done
