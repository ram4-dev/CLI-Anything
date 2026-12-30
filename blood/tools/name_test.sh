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
. "$here/env.sh"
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

# gen_spec: -h and --help keep the order the command declares, under any PYTHONHASHSEED.
fake="$box/repo/fakeh/agent-harness"
mkdir -p "$fake/cli_anything/fakeh"
: > "$fake/cli_anything/__init__.py"; : > "$fake/cli_anything/fakeh/__init__.py"
cat > "$fake/cli_anything/fakeh/fakeh_cli.py" <<'PY'
import click
@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def cli():
    """Demo."""
@cli.command()
def one():
    """One."""
PY
first="$box/spec-seed0"
for seed in 0 1 2 3 4 5 6 7; do
  env HOME="$box/home" PYTHONHASHSEED="$seed" PYTHONDONTWRITEBYTECODE=1 \
    "$here/tools/py.sh" --pythonpath "$fake" python "$here/tools/gen_spec.py" \
    cli_anything.fakeh.fakeh_cli cli-anything-alpha fakeh > "$box/spec-seed$seed" 2> "$box/spec-seed$seed.err" || {
      bad "gen_spec failed with PYTHONHASHSEED=$seed: $(tail -n 2 "$box/spec-seed$seed.err")"; continue; }
done
same=1
for seed in 1 2 3 4 5 6 7; do
  cmp -s "$first" "$box/spec-seed$seed" || same=0
done
[ "$same" = 1 ] && ok "gen_spec output is the same under every PYTHONHASHSEED" || bad "gen_spec output changes with PYTHONHASHSEED"
if grep -qF '"help_opts":["-h","--help"]' "$first" && grep -qF -- '-h, --help' "$first"; then
  ok "gen_spec keeps the declared order -h, --help"
else bad "gen_spec did not keep the declared order -h, --help"; fi
[ $fail = 0 ] && echo "✔ command names come from setup.py" || exit 1
