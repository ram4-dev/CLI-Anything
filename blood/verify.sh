#!/usr/bin/env bash
# verify.sh [NAME...]  everything a change must pass. Without names: the adapters changed since the base branch, or all
# of them when something shared changed. BASE (default origin/blood) is what it compares with. JOBS runs parity in parallel.
set -euo pipefail; cd "$(dirname "$0")"; . ./env.sh
if [ $# -eq 0 ]; then
  base="$(git merge-base HEAD "${BASE:-origin/blood}")"; changed="$(git diff --name-only "$base" -- . ; git ls-files --others --exclude-standard -- .)"
  if printf '%s\n' "$changed" | grep -qE '^blood/(kit|net|mcp|tools|parity/parity\.py|parity/run\.sh|workspace\.blood|package\.lock|build\.sh|env\.sh|verify\.sh)'; then set -- $(ls adapters)
  else set -- $(printf '%s\n' "$changed" | sed -nE 's#^blood/adapters/([^/]+)/.*#\1#p; s#^blood/parity/cases/([^_/][^/]*)\.py#\1#p' | sort -u); fi
fi
b() { "$BLOOD" --db "$BLOOD_DB_DIR" "$@"; }
echo "== lock";  "$BLOOD" pkg lock; git diff --exit-code --stat -- package.lock || { echo "package.lock is stale: commit it"; exit 1; }
echo "== check"; b check --all-errors
echo "== test";  b test
echo "== python"; tools/py_test.sh
echo "== fuzz";  b build kitcheck.main -o dist/kitcheck; tools/py.sh python tools/fuzz_kit.py dist/kitcheck "${SEED:-1}" 2000 > dist/fuzz.log 2>&1 || { tail -40 dist/fuzz.log; echo "fuzz FAILED"; exit 1; }
tail -1 dist/fuzz.log
echo "== sort"; tools/py.sh python tools/check_sort.py dist/kitcheck > dist/sort.log 2>&1 || { tail -40 dist/sort.log; echo "sort FAILED"; exit 1; }
tail -1 dist/sort.log
echo "== errors"; tools/py.sh python tools/check_errors.py dist/kitcheck > dist/errors.log 2>&1 || { tail -40 dist/errors.log; echo "errors FAILED"; exit 1; }
tail -1 dist/errors.log
echo "== net"
"$BLOOD" --db "$BLOOD_DB_DIR" build net.main -o dist/netcheck
fail=0
tools/py.sh python parity/net_parity.py dist/netcheck > dist/net.log 2>&1 || { cat dist/net.log; fail=1; }
grep -vE '^✔' dist/net.log || true
for n in "$@"; do
  [ -d "adapters/$n" ] || { echo "no adapter $n"; exit 2; }
  echo "== $n"; ./build.sh "$n"
  cp "adapters/$n/spec.blood" "dist/$n.spec"; tools/spec.sh "$n"
  cmp -s "adapters/$n/spec.blood" "dist/$n.spec" || { echo "spec.blood was edited or is stale"; cp "dist/$n.spec" "adapters/$n/spec.blood"; fail=1; }
  [ -f "adapters/$n/NOTES.md" ] || { echo "missing adapters/$n/NOTES.md"; fail=1; }
  parity/run.sh "$n" -j "${JOBS:-2}" > "dist/$n.log" 2>&1 || { fail=1; echo "parity FAILED: $n"; }
  grep -vE '^✔' "dist/$n.log" || true
done
if printf '%s\n' "$@" | grep -qx blender; then
  echo "== blender cross"
  tools/py.sh python parity/blender_live_cross.py > dist/blender_live_cross.log 2>&1 || { fail=1; echo "blender live cross FAILED"; tail -40 dist/blender_live_cross.log; }
  grep -E '^[✔✖]' dist/blender_live_cross.log || true
  tools/py.sh python parity/blender_trajectory_cross.py > dist/blender_trajectory_cross.log 2>&1 || { fail=1; echo "blender trajectory cross FAILED"; tail -40 dist/blender_trajectory_cross.log; }
  grep -E '^[✖]|^Differences|^ - ' dist/blender_trajectory_cross.log | head -40 || true
fi
if [ $# -gt 0 ] && [ "$1" != "no adapters changed" ]; then
  echo "== io"; tools/py.sh python tools/io_test.py "$@" > dist/io.log 2>&1 || { cat dist/io.log; fail=1; echo "io FAILED"; }
  cat dist/io.log
fi
[ $fail = 0 ] && echo "ALL GREEN: ${*:-no adapters changed}" || { echo "FAILED"; exit 1; }
