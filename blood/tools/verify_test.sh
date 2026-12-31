#!/usr/bin/env bash
# verify_test.sh   proves verify.sh picks which adapters to run, on a throwaway copy of the repository:
#   - changing one adapter's own files (adapters/NAME/, parity/cases/NAME.py, parity/cases/_NAME.py when that
#     adapter exists, parity/fake_NAME.py when it exists) runs only that adapter;
#   - anything shared runs every adapter: kit, net, mcp, store, tools, the scripts, and any other file under
#     parity/ (parity.py, run.sh, cases/_checks.py, a fake of no adapter, a new file), also one added later;
#   - a file that names one adapter but isn't its own (`cases/fake_NAME.py` is the stand-in, not a module), and a file
#     inside a subfolder such as `parity/fake_pm2/pm2.py` or `parity/cases/helpers/pm2.py`, is shared;
#   - two adapters changed, or no base at all (BASE that isn't a commit), runs all.
# It never runs a build: it asks verify.sh __names, which prints the selection and exits.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd -P)"   # blood/
box="$(mktemp -d "${TMPDIR:-/tmp}/verify-test.XXXXXX")"
cleanup() { rm -rf "$box"; }
trap cleanup EXIT
fail=0; ok() { echo "✔ $*"; }; bad() { echo "✖ $*"; fail=1; }
# A copy of the files verify.sh reads: the scripts, env.sh, adapters (only their folders), parity and tools.
mkdir -p "$box/repo/blood"
cp "$here/verify.sh" "$here/build.sh" "$here/workspace.blood" "$here/package.lock" "$here/env.sh" "$box/repo/blood/"
mkdir -p "$box/repo/blood/tools" "$box/repo/blood/parity/cases" "$box/repo/blood/adapters"
cp "$here/tools/tmpdir.py" "$box/repo/blood/tools/"
cp "$here/parity/run.sh" "$here/parity/parity.py" "$here/parity/fake_blender.py" "$here/parity/fake_domshell.py" "$here/parity/fake_net.py" "$here/parity/fake_obsidian.py" "$box/repo/blood/parity/" 2>/dev/null || true
cp "$here/tools/requirements.txt" "$box/repo/blood/tools/"
for a in "$here"/adapters/*/; do n="$(basename "$a")"; mkdir -p "$box/repo/blood/adapters/$n"; touch "$box/repo/blood/adapters/$n/NOTES.md"; done
for c in "$here"/parity/cases/*.py; do cp "$c" "$box/repo/blood/parity/cases/"; done
# A fake env.sh: the real one downloads a compiler. verify.sh only needs $BLOOD and $BLOOD_DB_DIR.
printf 'BLOOD=${BLOOD:-/bin/true}\nBLOOD_DB_DIR=${BLOOD_DB_DIR:-%s/db}\n' "$box" > "$box/repo/blood/env.sh"
cd "$box/repo"
g() { git -c user.email=t@t -c user.name=t "$@"; }
g init -q . && g add -A && g commit -qm base
# names: what verify.sh selects for the change on top of the base commit, as a sorted list on one line.
names() { (cd blood && BASE="${1:-HEAD~1}" "$BASH" ./verify.sh __names) | sort | tr '\n' ' ' | sed 's/ $//'; }
all="$(cd blood/adapters && ls | sort | tr '\n' ' ' | sed 's/ $//')"
one() { # file [expected...]: change FILE (touch it with content) and check the selection; no expected = all, docs = none
  local f="$1"; shift
  local want
  if [ "${1:-}" = docs ]; then want=""; else want="${*:-$all}"; fi
  mkdir -p "$(dirname "$f")"; printf 'x\n' >> "$f"
  g add -A; g commit -qm "change $f"
  local got; got="$(names)"
  if [ "$got" = "$want" ]; then ok "changes in $f run: ${got:-no adapters}"; else bad "changes in $f ran '${got:-no adapters}', expected '${want:-no adapters}'"; fi
  g reset -q --hard HEAD~1; g clean -qfd
}

one blood/adapters/pm2/main.blood pm2
one blood/parity/cases/pm2.py pm2
one blood/parity/cases/_checks.py
one blood/parity/cases/_pm2.py pm2
one blood/parity/cases/_nope.py
one blood/parity/cases/fake_pm2.py
one blood/parity/fake_pm2.py pm2
one blood/parity/fake_nope.py
one blood/parity/fake_programs/x
one blood/parity/fake_pm2/pm2.py
one blood/parity/fake_programs/pm2.py
one blood/parity/cases/helpers/pm2.py
one blood/parity/parity.py
one blood/parity/run.sh
one blood/parity/new_thing.py
one blood/parity/cases/new_case.txt
one blood/tools/io_test.py
one blood/tools/anything_new
one blood/store/sqlite.blood
one blood/kit/py.blood
one blood/net/http.blood
one blood/mcp/client.blood
one blood/README.md docs
one blood/PILOT.md docs
one blood/DIFFERENCES.md docs
one blood/AGENTS.md docs
one blood/SUMMARY.txt

# Two adapters in one change: both, not all.
printf 'x\n' >> blood/adapters/pm2/main.blood; printf 'x\n' >> blood/parity/cases/ollama.py
g add -A; g commit -qm two
got="$(names)"
[ "$got" = "ollama pm2" ] && ok "two adapters changed run both: $got" || bad "two adapters changed ran '$got'"
# A base that isn't a commit: every adapter.
got="$(names no-such-base)"
[ "$got" = "$all" ] && ok "a base that isn't a commit runs all" || bad "a base that isn't a commit ran '$got'"
# An explicit name is kept; none of the selection logic applies.
got="$(cd blood && BASE=HEAD~1 "$BASH" ./verify.sh __names pm2 | tr '\n' ' ' | sed 's/ $//')"
[ "$got" = "pm2" ] && ok "an explicit name runs that adapter" || bad "explicit names ran '$got'"

[ $fail = 0 ] && echo "✔ verify.sh picks adapters: own files run theirs, anything shared or unknown runs all" || exit 1
