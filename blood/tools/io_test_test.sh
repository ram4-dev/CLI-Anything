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
cp "$here/tools/io_test.py" "$here/tools/py_iso.py" "$here/tools/tmpdir.py" "$here/tools/py.sh" "$here/tools/requirements.txt" "$root/tools/"
cp "$here/dist/cli-anything-blender" "$root/dist/cli-anything-zz"
# write NAME TEXT: a case file with this IO declaration (evaluated as Python source text after IO =), and a binary
# with that name (the blender one, which answers the generic commands).
write() { printf '%s\n' "$2" > "$root/parity/cases/$1.py"; ln -sf cli-anything-zz "$root/dist/cli-anything-$1"; }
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
  need=10; [ -e /dev/full ] || need=7   # macOS has no /dev/full: its checks are skipped
  printf '%s' "$out" | grep -q "io: 1 adapters, $need checks" && ok "a right IO runs its checks: $(printf '%s' "$out" | tail -1)" || bad "a right IO ran other checks: $out"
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

# The pm2 case must never run a pm2 installed in the folders the harness adds to PATH. Fake install folders stand in
# for one, with runnable, non-runnable and folder fakes: with a runnable one, the missing-pm2 own cases and the parity
# cases whose PATH would reach it are left out (saying so), and every other own case puts the stand-in ahead of it.
if out="$("$root/tools/py.sh" python - "$here" "$box" <<'PY' 2>&1
import contextlib, importlib.util, io, os, pathlib, sys
here, box = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(here / "parity" / "cases"))
sys.path.insert(0, str(here / "tools"))
import _pm2

def mkdir(name):
    d = box / name; d.mkdir(); return d
def load(dirs, n):
    _pm2.EXTRA_DIRS = tuple(str(d) for d in dirs)
    buf = io.StringIO()
    name = f"pm2_case_{n}"
    spec = importlib.util.spec_from_file_location(name, here / "parity" / "cases" / "pm2.py")
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m
    with contextlib.redirect_stderr(buf): spec.loader.exec_module(m)
    return m, buf.getvalue()
def first_on(path, dirs):
    aug, dirs = path, [str(d) for d in dirs]
    for d in dirs:
        if d not in aug: aug = f"{d}:{aug}"
    for d in aug.split(":"):
        if d and _pm2.runnable(f"{d}/pm2"): return f"{d}/pm2"
    return None

empty1, empty2 = mkdir("extra-empty1"), mkdir("extra-empty2")
noexec = mkdir("extra-noexec"); (noexec / "pm2").write_text("#!/bin/sh\nexit 0\n"); (noexec / "pm2").chmod(0o644)
isdir = mkdir("extra-dir"); (isdir / "pm2").mkdir()
inst = mkdir("extra-installed"); (inst / "pm2").write_text("#!/bin/sh\necho installed-pm2-was-run >&2\nexit 0\n"); (inst / "pm2").chmod(0o755)

m, err = load([empty1, empty2], 1)
assert "NOT RUN" not in err, err
names = [c["name"] for c in m.IO["own"]]
assert any(n.startswith("missing pm2") for n in names), names
assert not m.installed
for c in m.IO["own"]:
    first = first_on(c["env"]["PATH"], [empty1, empty2])
    if c["name"].startswith("missing pm2"): assert first is None, (c["name"], first)
    else: assert first == f"{m.BIN}/pm2", (c["name"], first)

m, _ = load([noexec, isdir], 2)
assert not m.installed
assert any(c["name"].startswith("missing pm2") for c in m.IO["own"])

m, err = load([inst], 3)
assert "NOT RUN: io_test 'missing pm2' cases" in err and str(inst / "pm2") in err, err
names = [c["name"] for c in m.IO["own"]]
assert names and not any(n.startswith("missing pm2") for n in names), names
assert "without pm2" not in [t for t, _ in m.CASES], [t for t, _ in m.CASES]
assert any("NOT RUN: without pm2" in line for line in err.splitlines()), err
for c in m.IO["own"]:
    first = first_on(c["env"]["PATH"], [inst])
    assert first is None or first == f"{m.BIN}/pm2", (c["name"], first)
hit = _pm2.reaches_installed([("env", {"PATH": "/nonexistent"}), ["process", "list"]], m.installed, m.BIN)
assert hit == f"{inst}/pm2", hit
print("pm2 cases never reach a fake installed pm2")
PY
)"; then ok "$out"; else bad "pm2 installed-pm2 protection: $out"; fi

[ $fail = 0 ] && echo "✔ io_test.py rejects a wrong IO declaration and runs a right one" || exit 1
