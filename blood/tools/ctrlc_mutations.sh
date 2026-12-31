#!/usr/bin/env bash
# Repeats the four broken versions of kit's Ctrl-C piece and shows tools/ctrlc_test.py catches each one:
#   no_cancel     - no cancellation while an operation runs
#   no_read_watch - read_line does not watch Ctrl-C while it waits
#   no_precheck   - cancelable has no check before the operation
#   no_postcheck  - cancelable has no check after the operation
# Each one copies blood/ to a temporary folder, patches kit/interrupt.blood there, builds kitcheck and runs the
# one check that guards it. Usage: blood/tools/ctrlc_mutations.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd -P)"
root="$(cd "$here/../.." && pwd -P)"
. "$root/blood/env.sh"
work="$(mktemp -d "${TMPDIR:-/tmp}/ctrlc-mutations-XXXXXX")"
cleanup() {
  case "$work" in
    */ctrlc-mutations-*) rm -rf -- "$work" ;;
    *) echo "refusing to remove $work" >&2 ;;
  esac
}
trap cleanup EXIT
export BLOOD_DB_DIR="$work/db"
mkdir -p "$BLOOD_DB_DIR" "$work/blood"
cp -a "$root/blood/." "$work/blood/"
rm -rf -- "$work/blood/dist"

patch_one() {
  local which="$1"
  python3 - "$root/blood/kit/interrupt.blood" "$work/blood/kit/interrupt.blood" "$which" <<'PY'
import pathlib, sys
src, dst, which = sys.argv[1], sys.argv[2], sys.argv[3]
s = pathlib.Path(src).read_text()
pairs = {
    "no_cancel": (
        "        if hit && !tok.is_cancelled() {\n            tok.cancel()\n            return\n        }",
        "        if hit && !tok.is_cancelled() {\n            return\n        }",
    ),
    "no_read_watch": (
        "let got = wait_read(0, inv.ctrl_fd, .None)",
        "let got = wait_read(0, -1i32, .None)",
    ),
    "no_precheck": (
        "    if interrupted_fd(ctrl_fd) { return .Err(aborted()) }\n    let pair = std.sys.PipePair",
        "    let pair = std.sys.PipePair",
    ),
    "no_postcheck": (
        "    if has_pipe { std.sys.Fs.close_quiet(std.os.from_raw(pair.read)) }\n    if interrupted_fd(ctrl_fd) { return .Err(aborted()) }\n    result",
        "    if has_pipe { std.sys.Fs.close_quiet(std.os.from_raw(pair.read)) }\n    result",
    ),
}
old, new = pairs[which]
if s.count(old) != 1:
    raise SystemExit(f"{which}: pattern found {s.count(old)} times")
pathlib.Path(dst).write_text(s.replace(old, new))
PY
}

run_one() {
  local which="$1" check="$2"
  echo "== $which: expects '$check' to fail"
  patch_one "$which"
  ( cd "$work/blood" && "$BLOOD" --db "$BLOOD_DB_DIR" build kitcheck.main -o dist/kitcheck >/dev/null )
  if "$root/blood/tools/py.sh" python "$work/blood/tools/ctrlc_test.py" -k "$check" -v > "$work/$which.log" 2>&1; then
    echo "FAIL: mutation $which was not caught by '$check'"
    cat "$work/$which.log"
    return 1
  fi
  grep -E '^✖ normal:' "$work/$which.log" | head -3 || true
  echo "ok: $which fails"
}

run_one no_cancel "cancels a wait"
run_one no_read_watch "cuts stdin"
run_one no_precheck "pending before cancelable"
run_one no_postcheck "finishes aborts"
echo "all four broken versions fail"
