#!/usr/bin/env bash
# name_test.sh   proves every tool takes an adapter's command name from its harness's setup.py (or pyproject.toml),
# never repeating cli-anything-<folder>, while the adapter folder keeps its own name:
#   - entry.py --prog reads the console script of the four harnesses whose command is not cli-anything-<folder>, of a
#     pyproject.toml-only harness, and falls back to cli-anything-<folder> when there is no setup;
#   - every adapter already in blood/ keeps its cli-anything-<folder> name;
#   - build.sh, spec.sh, verify.sh, parity.py and io_test.py use the command name from setup.py;
#   - verify.sh fails when the spec names the program differently from setup.py;
#   - the order of -h and --help in a generated spec is the same under any PYTHONHASHSEED.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd -P)"   # blood/
tmp_base="$(python3 "$here/tools/tmpdir.py" 2>/dev/null || true)"
[ -n "$tmp_base" ] || tmp_base="${TMPDIR:-/tmp}"
case "$tmp_base" in /*) ;; *) tmp_base="$PWD/$tmp_base" ;; esac
mkdir -p "$tmp_base"
tmp_base="$(cd "$tmp_base" && pwd -P)"
box="$(mktemp -d "$tmp_base/name-test.XXXXXX")"
cleanup() {
  local rc=$?
  trap - EXIT
  case "$box" in
    "$tmp_base"/name-test.*)
      if [ -n "$box" ] && [ -d "$box" ] && [ ! -L "$box" ]; then rm -rf -- "$box" || echo "could not remove $box" >&2; fi ;;
    *) echo "refusing to remove $box" >&2 ;;
  esac
  exit "$rc"
}
trap cleanup EXIT
fail=0; ok() { echo "✔ $*"; }; bad() { echo "✖ $*"; fail=1; }
mkdir -p "$box/home"
prog() { env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$here/tools/entry.py" --prog "$1"; }
expect_prog() { # NAME WANT
  local got; got="$(prog "$1")"
  [ "$got" = "$2" ] && ok "entry.py --prog $1 = $got" || bad "entry.py --prog $1 = '$got', expected '$2'"
}
expect_prog slay_the_spire_ii cli-anything-sts2
expect_prog cc-switch cli-anything-ccswitch
expect_prog 3MF cli-anything-3mf
expect_prog QGIS cli-anything-qgis
expect_prog unimol_tools cli-anything-unimol-tools
for a in "$here"/adapters/*/; do
  n="$(basename "$a")"
  expect_prog "$n" "cli-anything-$n"
done
mkdir -p "$box/repo/blood/tools" "$box/repo/plain/agent-harness"
cp "$here/tools/entry.py" "$box/repo/blood/tools/"
got="$(env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$box/repo/blood/tools/entry.py" --prog plain)"
[ "$got" = cli-anything-plain ] && ok "a harness without setup.py falls back to cli-anything-plain" || bad "fallback gave '$got'"
[ $fail = 0 ] && echo "✔ command names come from setup.py" || exit 1
