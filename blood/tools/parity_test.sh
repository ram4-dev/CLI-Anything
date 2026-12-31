#!/usr/bin/env bash
# parity_test.sh   proves parity.py reports a difference and exits non-zero, instead of passing quietly:
#   - a fake adapter whose Python and Blood sides print the same thing passes that case;
#   - a case where they print different things is reported as ✖ and parity.py exits 1.
# It copies parity.py and its helpers into a throwaway folder and uses tiny shell/Python stand-ins.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd -P)"
. "$here/env.sh"
tmp_base="$(python3 "$here/tools/tmpdir.py" 2>/dev/null || true)"
[ -n "$tmp_base" ] || tmp_base="${TMPDIR:-/tmp}"
case "$tmp_base" in /*) ;; *) tmp_base="$PWD/$tmp_base" ;; esac
mkdir -p "$tmp_base"
tmp_base="$(cd "$tmp_base" && pwd -P)"
box="$(mktemp -d "$tmp_base/parity-test.XXXXXX")"
cleanup() {
  local rc=$?
  trap - EXIT
  case "$box" in
    "$tmp_base"/parity-test.*)
      if [ -n "$box" ] && [ -d "$box" ] && [ ! -L "$box" ]; then rm -rf -- "$box" || echo "could not remove $box" >&2; fi ;;
    *) echo "refusing to remove $box" >&2 ;;
  esac
  exit "$rc"
}
trap cleanup EXIT
fail=0; ok() { echo "✔ $*"; }; bad() { echo "✖ $*"; fail=1; }

root="$box/blood"; mkdir -p "$root/parity/cases" "$root/tools" "$root/dist" "$box/tmp"
cp "$here/parity/parity.py" "$root/parity/parity.py"
cp "$here/tools/py_iso.py" "$here/tools/entry.py" "$here/tools/tmpdir.py" "$here/tools/py.sh" "$here/tools/requirements.txt" "$root/tools/"
mkdir -p "$box/zz/agent-harness/cli_anything/zz"
cat > "$box/zz/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="cli-anything-zz", version="0.1.0",
      entry_points={"console_scripts": ["cli-anything-zz=cli_anything.zz.zz_cli:main"]})
PY
: > "$box/zz/agent-harness/cli_anything/__init__.py"
: > "$box/zz/agent-harness/cli_anything/zz/__init__.py"
cat > "$box/zz/agent-harness/cli_anything/zz/zz_cli.py" <<'PY'
import sys
def main():
    print("same" if sys.argv[1:] == ["same"] else "python")
    return 0
PY
cat > "$root/parity/cases/zz.py" <<'PY'
CASES = [("same", [["same"]]), ("diff", [["hello"]])]
PY
cat > "$root/dist/cli-anything-zz" <<'SH_ZZ'
#!/bin/sh
if [ "$1" = same ]; then echo same; else echo blood; fi
SH_ZZ
chmod +x "$root/dist/cli-anything-zz"

out="$(cd "$root" && env TMPDIR="$box/tmp" "$here/tools/py.sh" python "$root/parity/parity.py" zz 2>&1)" && rc=0 || rc=$?
if [ "$rc" != 0 ] && printf '%s' "$out" | grep -q '✖ diff' && printf '%s' "$out" | grep -q '✔ same'; then
  ok "parity.py passes the same output and fails with ✖ on a difference"
else
  bad "parity.py did not report the expected difference (rc=$rc): $(printf '%s' "$out" | tail -n 5)"
fi
[ $fail = 0 ] && echo "✔ parity.py detects a difference" || exit 1
