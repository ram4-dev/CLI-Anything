#!/usr/bin/env bash
# io_test_test.sh   proves tools/io_test.py rejects a wrong IO declaration instead of passing with fewer checks:
#   - an unknown key at the top or inside an own case ("jsno", "bda", "contain"), an empty command list or "own",
#     only some of plain/json/bad, a mode that isn't pipe/full/closed, or no commands at all: exit 1 naming the key,
#     file and adapter;
#   - a right declaration runs its checks and passes.
# It uses a copy of the tools in a temporary folder and the built blender as the adapter under test.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd -P)"   # blood/
. "$here/env.sh"
[ -x "$here/dist/cli-anything-blender" ] || "$here/build.sh" blender >/dev/null
box="$(mktemp -d "${TMPDIR:-/tmp}/io-test-test.XXXXXX")"
cleanup() { rm -rf "$box"; }
trap cleanup EXIT
fail=0; ok() { echo "✔ $*"; }; bad() { echo "✖ $*"; fail=1; }
root="$box/blood"
mkdir -p "$root/tools" "$root/parity/cases" "$root/dist"
cp "$here/tools/io_test.py" "$here/tools/entry.py" "$here/tools/py_iso.py" "$here/tools/tmpdir.py" "$here/tools/py.sh" "$here/tools/requirements.txt" "$root/tools/"
cp "$here/dist/cli-anything-blender" "$root/dist/cli-anything-zz"
# mkharness NAME: that harness's setup.py, declaring cli-anything-NAME as its console script.
mkharness() { # NAME
  mkdir -p "$box/$1/agent-harness"
  cat > "$box/$1/agent-harness/setup.py" <<PY
from setuptools import setup
setup(name="cli-anything-$1", version="0.1.0",
      entry_points={"console_scripts": ["cli-anything-$1=cli_anything.x.x_cli:main"]})
PY
}
# write NAME TEXT: a case file with this IO declaration (evaluated as Python source text after IO =), and a binary
# with that name (the blender one, which answers the generic commands).
write() { printf '%s\n' "$2" > "$root/parity/cases/$1.py"; ln -sf cli-anything-zz "$root/dist/cli-anything-$1"; mkharness "$1"; }
# rejects NAME TEXT WHY: io_test.py must exit 1 and say WHY.
rejects() {
  local name="$1" text="$2" why="$3" out
  write "$name" "$text"
  if out="$(cd "$root" && "$root/tools/py.sh" python "$root/tools/io_test.py" "$name" 2>&1)"; then
    bad "$name: a wrong IO passed ($(printf '%s' "$out" | tail -1))"
  elif printf '%s' "$out" | grep -q -- "$why"; then ok "$name: rejected, says $why"
  else bad "$name: rejected without saying $why: $out"; fi
}
GOOD='{"plain": ["render", "presets"], "json": ["--json", "render", "presets"], "bad": ["nope"]}'
write zzok "IO = $GOOD"
if out="$(cd "$root" && "$root/tools/py.sh" python "$root/tools/io_test.py" zzok 2>&1)"; then
  printf '%s' "$out" | grep -q 'io: 1 adapters, 10 checks' && ok "a right IO runs its checks: $(printf '%s' "$out" | tail -1)" || bad "a right IO ran other checks: $out"
else bad "a right IO failed: $out"; fi

# A binary that exits 0 even when its write fails must be caught (otherwise expect could stop reporting failures).
printf '%s\n' "IO = $GOOD" > "$root/parity/cases/zzlie.py"
cat > "$root/dist/cli-anything-zzlie" <<'EOF'
#!/bin/sh
trap '' PIPE
printf 'ok\n' 2>/dev/null || true
exit 0
EOF
chmod +x "$root/dist/cli-anything-zzlie"
mkharness zzlie
if out="$(cd "$root" && "$root/tools/py.sh" python "$root/tools/io_test.py" zzlie 2>&1)"; then
  bad "a binary that exits 0 after a failed write passed io_test"
elif printf '%s' "$out" | grep -q '✖ zzlie'; then
  ok "a binary that exits 0 after a failed write is reported"
else bad "io_test failed without naming zzlie: $out"; fi

write zzoutbad 'IO = {"own": [{"name": "x", "args": ["render", "presets"], "exit": 0, "output": "not this\n"}]}'
if out="$(cd "$root" && "$root/tools/py.sh" python "$root/tools/io_test.py" zzoutbad 2>&1)"; then
  bad "a wrong exact output passed io_test"
elif printf '%s' "$out" | grep -q '✖ zzoutbad x'; then
  ok "a wrong exact output is reported"
else bad "wrong exact output failed without naming it: $out"; fi

rejects zzjsno 'IO = {"jsno": ["render", "presets"], "json": ["--json", "render", "presets"], "bad": ["nope"]}' "unknown key 'jsno'"
rejects zzbda 'IO = {"plain": [], "json": [], "bda": ["nope"]}' "unknown key 'bda'"
rejects zzownkey 'IO = {"own": [{"name": "x", "args": ["render", "presets"], "exit": 0, "contain": "y"}]}' "unknown key 'contain'"
rejects zzempty 'IO = {"plain": [], "json": [], "bad": ["nope"]}' '"plain" must be a non-empty list'
rejects zzownempty 'IO = {"plain": ["render", "presets"], "json": ["--json", "render", "presets"], "bad": ["nope"], "own": []}' '"own" must be a non-empty list'
rejects zzpartial 'IO = {"plain": ["render", "presets"]}' 'but not all of "plain", "json" and "bad"'
rejects zzmode 'IO = {"own": [{"name": "x", "args": ["render", "presets"], "out": "ful", "exit": 0}]}' "out='ful'"
rejects zznoname 'IO = {"own": [{"args": ["render", "presets"], "exit": 0}]}' 'needs a "name"'
rejects zznoexit 'IO = {"own": [{"name": "x", "args": ["render", "presets"]}]}' 'needs "exit"'
rejects zznothing 'IO = {}' 'needs "plain", "json" and "bad" commands, or "own" cases'
rejects zznotdict 'IO = []' 'has no IO = {...}'
rejects zzouttype 'IO = {"own": [{"name": "x", "args": ["render", "presets"], "exit": 0, "output": 1}]}' 'needs "output" as text'

[ $fail = 0 ] && echo "✔ io_test.py rejects a wrong IO declaration and runs a right one" || exit 1
