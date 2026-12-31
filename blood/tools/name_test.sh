#!/usr/bin/env bash
# name_test.sh   proves every tool takes an adapter's command name from its harness's setup.py (or pyproject.toml),
# never repeating cli-anything-<folder>, while the adapter folder keeps its own name:
#   - entry.py --prog reads the console script of the four harnesses whose command is not cli-anything-<folder>, of a
#     pyproject.toml-only harness, and from setup.py (AST) or pyproject.toml (tomllib): a harness with no literal
#     console script, with it in setup.cfg, or whose declaration can't be read without guessing (** unpacking, two
#     setup() calls, an alias, or setup.py and pyproject.toml that disagree) fails saying so; sketch is listed as
#     not a Python harness; tomllib is imported only when a pyproject.toml is read, so entry.py works on Python 3.9;
#     build.sh and spec.sh say in one line when python3 is missing;
#   - every adapter already in blood/ keeps its cli-anything-<folder> name, and every harness command starts with
#     cli-anything- so the distribution archive's glob finds every binary;
#   - build.sh, spec.sh, check_specs.py, parity.py and io_test.py use the command name from setup.py;
#   - verify.sh fails when the built binary is missing or the spec names the program differently from setup.py;
#   - the order of -h and --help in a generated spec is the same under any PYTHONHASHSEED.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd -P)"   # blood/
root="$(cd "$here/.." && pwd -P)"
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
expect_fail() { # ENTRY NAME
  local out
  if out="$(env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$1" --prog "$2" 2>&1)"; then
    bad "entry.py --prog $2 succeeded with '$out'"
  elif printf '%s' "$out" | grep -qF "$2"; then
    ok "entry.py --prog $2 fails, naming the folder"
  else bad "entry.py --prog $2 failed without naming $2: $out"; fi
}
expect_fail_saying() { # ENTRY NAME TEXT
  local out
  if out="$(env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$1" --prog "$2" 2>&1)"; then
    bad "entry.py --prog $2 succeeded with '$out'"
  elif printf '%s' "$out" | grep -qF "$2" && printf '%s' "$out" | grep -qiF "$3"; then
    ok "entry.py --prog $2 fails: $3"
  else bad "entry.py --prog $2 failed without '$3': $out"; fi
}
expect_custom() { # ENTRY NAME WANT
  local got
  if got="$(env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$1" --prog "$2" 2>&1)"; then
    [ "$got" = "$3" ] && ok "entry.py --prog $2 = $got" || bad "entry.py --prog $2 = '$got', expected '$3'"
  else bad "entry.py --prog $2 failed: $got"; fi
}

# 1. The command name comes from the harness's setup.py or pyproject.toml.
expect_prog slay_the_spire_ii cli-anything-sts2
expect_prog cc-switch cli-anything-ccswitch
expect_prog 3MF cli-anything-3mf
expect_prog QGIS cli-anything-qgis
expect_prog unimol_tools cli-anything-unimol-tools
for a in "$here"/adapters/*/; do
  n="$(basename "$a")"
  expect_prog "$n" "cli-anything-$n"
  if ! grep -qF "\"prog\":\"cli-anything-$n\"" "$a/spec.blood"; then bad "adapters/$n/spec.blood does not name cli-anything-$n"; fi
done
env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 -c '
import pathlib, sys
sys.path.insert(0, sys.argv[1])
from entry import program, NOT_PYTHON
bad = [(h.parent.name, program(h.parent.name)) for h in sorted(pathlib.Path(sys.argv[2]).glob("*/agent-harness"))
       if h.parent.name not in NOT_PYTHON and not program(h.parent.name).startswith("cli-anything-")]
assert not bad, bad
' "$here/tools" "$root" && ok "every harness command starts with cli-anything- (the archive glob finds it)" \
  || bad "some harness command does not start with cli-anything-"
mkdir -p "$box/repo/blood/tools" "$box/repo/plain/agent-harness"
cp "$here/tools/entry.py" "$box/repo/blood/tools/"
eb="$box/repo/blood/tools/entry.py"
expect_fail "$eb" plain
expect_fail_saying "$here/tools/entry.py" sketch "not a Python harness"
# The console script is read safely: comments, gui_scripts and the folder name don't confuse it.
mkdir -p "$box/repo/comment/agent-harness" "$box/repo/guiscript/agent-harness" "$box/repo/variable/agent-harness" \
  "$box/repo/cfg/agent-harness" "$box/repo/noprefix/agent-harness"
cat > "$box/repo/comment/agent-harness/setup.py" <<'PY'
# Old name was cli-anything-old=cli_anything.old.old_cli:main
from setuptools import setup
setup(name="x", entry_points={"console_scripts": ["cli-anything-new=cli_anything.new.new_cli:main"]})
PY
expect_custom "$eb" comment cli-anything-new
cat > "$box/repo/guiscript/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="x", entry_points={
    "gui_scripts": ["gui-anything-gui=cli_anything.gui.gui_cli:main"],
    "console_scripts": ["cli-anything-gui=cli_anything.gui.gui_cli:main"],
})
PY
expect_custom "$eb" guiscript cli-anything-gui
cat > "$box/repo/variable/agent-harness/setup.py" <<'PY'
from setuptools import setup
SCRIPTS = ["cli-anything-var=cli_anything.var.var_cli:main"]
setup(name="x", entry_points={"console_scripts": SCRIPTS})
PY
expect_fail "$eb" variable
cat > "$box/repo/cfg/agent-harness/setup.cfg" <<'CFG'
[options.entry_points]
console_scripts =
    cli-anything-cfg = cli_anything.cfg.cfg_cli:main
CFG
expect_fail "$eb" cfg
cat > "$box/repo/noprefix/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="x", entry_points={"console_scripts": ["othertool=cli_anything.other.other_cli:main"]})
PY
expect_custom "$eb" noprefix othertool
# Ambiguous or conflicting declarations fail saying they can't be read, never guess another name.
mkdir -p "$box/repo/unpack/agent-harness" "$box/repo/branches/agent-harness" "$box/repo/alias/agent-harness" \
  "$box/repo/kwargs/agent-harness" "$box/repo/mismatch/agent-harness" "$box/repo/matching/agent-harness"
cat > "$box/repo/unpack/agent-harness/setup.py" <<'PY'
from setuptools import setup
BASE = {}
setup(name="x", entry_points={"console_scripts": ["cli-anything-unpack=cli_anything.u.u_cli:main"], **BASE})
PY
expect_fail_saying "$eb" unpack "cannot read"
cat > "$box/repo/branches/agent-harness/setup.py" <<'PY'
import sys
from setuptools import setup
if sys.platform == "win32":
    setup(name="x", entry_points={"console_scripts": ["cli-anything-win=cli_anything.w.w_cli:main"]})
else:
    setup(name="x", entry_points={"console_scripts": ["cli-anything-posix=cli_anything.p.p_cli:main"]})
PY
expect_fail_saying "$eb" branches "cannot read"
cat > "$box/repo/alias/agent-harness/setup.py" <<'PY'
from setuptools import setup as s
s(name="x", entry_points={"console_scripts": ["cli-anything-alias=cli_anything.a.a_cli:main"]})
PY
expect_fail_saying "$eb" alias "cannot read"
cat > "$box/repo/kwargs/agent-harness/setup.py" <<'PY'
from setuptools import setup
kw = {"name": "x"}
setup(**kw)
PY
expect_fail_saying "$eb" kwargs "cannot read"
cat > "$box/repo/mismatch/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="x", entry_points={"console_scripts": ["cli-anything-one=cli_anything.one.one_cli:main"]})
PY
cat > "$box/repo/mismatch/agent-harness/pyproject.toml" <<'TOML'
[project]
name = "x"
[project.scripts]
cli-anything-two = "cli_anything.two.two_cli:main"
TOML
expect_fail_saying "$eb" mismatch "cannot read"
cat > "$box/repo/matching/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="x", entry_points={"console_scripts": ["cli-anything-same=cli_anything.same.same_cli:main"]})
PY
cat > "$box/repo/matching/agent-harness/pyproject.toml" <<'TOML'
[project]
name = "x"
[project.scripts]
cli-anything-same = "cli_anything.same.same_cli:main"
TOML
expect_custom "$eb" matching cli-anything-same

# tomllib is imported only when a pyproject.toml is read: setup.py works without it (Python 3.9/3.10), and a
# pyproject.toml that needs it says in one line what is missing.
cat > "$box/no_tomllib.py" <<'PY'
import runpy, sys
sys.modules["tomllib"] = None
script = sys.argv[1]
sys.argv = [script] + sys.argv[2:]
runpy.run_path(script, run_name="__main__")
PY
if got="$(env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$box/no_tomllib.py" "$here/tools/entry.py" --prog slay_the_spire_ii 2>&1)" \
   && [ "$got" = cli-anything-sts2 ]; then
  ok "entry.py reads setup.py without tomllib"
else bad "entry.py needed tomllib for setup.py: $got"; fi
if got="$(env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$box/no_tomllib.py" "$here/tools/entry.py" --prog mubu 2>&1)" \
   && [ "$got" = cli-anything-mubu ]; then
  ok "entry.py reads setup.py without tomllib when pyproject.toml declares no scripts"
else bad "entry.py needed tomllib for setup.py with a pyproject.toml without scripts: $got"; fi
out="$(env HOME="$box/home" PYTHONDONTWRITEBYTECODE=1 python3 "$box/no_tomllib.py" "$here/tools/entry.py" --prog unimol_tools 2>&1)" && out_rc=0 || out_rc=$?
if [ "$out_rc" != 0 ] && printf '%s' "$out" | grep -qF unimol_tools \
   && printf '%s' "$out" | grep -qiF tomllib && printf '%s' "$out" | grep -qF "3.11" \
   && [ "$(printf '%s\n' "$out" | wc -l | tr -d ' ')" = 1 ]; then
  ok "entry.py says in one line that tomllib (Python 3.11+) is missing for pyproject.toml"
else bad "entry.py without tomllib on pyproject.toml: rc=$out_rc out='$out'"; fi

# 2. gen_spec: -h and --help keep the order the command declares, under any PYTHONHASHSEED.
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
  env PYTHONHASHSEED="$seed" PYTHONDONTWRITEBYTECODE=1 \
    "$here/tools/py.sh" --pythonpath "$fake" python "$here/tools/gen_spec.py" \
    cli_anything.fakeh.fakeh_cli cli-anything-alpha fakeh > "$box/spec-seed$seed" 2> "$box/spec-seed$seed.err" || {
      bad "gen_spec failed with PYTHONHASHSEED=$seed: $(tail -n 2 "$box/spec-seed$seed.err")"; continue; }
done
same=1
for seed in 1 2 3 4 5 6 7; do cmp -s "$first" "$box/spec-seed$seed" || same=0; done
[ "$same" = 1 ] && ok "gen_spec output is the same under every PYTHONHASHSEED" || bad "gen_spec output changes with PYTHONHASHSEED"
if grep -qF '"help_opts":["-h","--help"]' "$first" && grep -qF -- '-h, --help' "$first"; then
  ok "gen_spec keeps the declared order -h, --help"
else bad "gen_spec did not keep the declared order -h, --help"; fi

# A fake compiler: build MODULE -o OUT writes a shell program at OUT.
mkdir -p "$box/bin"
cat > "$box/fakeblood" <<'SH'
#!/bin/sh
out=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift 2 ;; *) shift ;; esac
done
[ -n "$out" ] || exit 1
mkdir -p "$(dirname "$out")"
printf '#!/bin/sh\necho "Usage: %s [OPTIONS]"\n' "$(basename "$out")" > "$out"
chmod +x "$out"
SH
chmod +x "$box/fakeblood"

# 3. build.sh and spec.sh use the command name from setup.py, not the adapter folder's name.
srepo="$box/spec-repo"
mkdir -p "$srepo/blood/tools" "$srepo/blood/adapters/folder-x" "$srepo/folder-x/agent-harness/cli_anything/fx"
cp "$here/build.sh" "$srepo/blood/"
cp "$here/tools/spec.sh" "$here/tools/entry.py" "$here/tools/gen_spec.py" \
  "$here/tools/py_iso.py" "$here/tools/py.sh" "$here/tools/requirements.txt" "$here/tools/tmpdir.py" "$srepo/blood/tools/"
: > "$srepo/folder-x/agent-harness/cli_anything/__init__.py"
: > "$srepo/folder-x/agent-harness/cli_anything/fx/__init__.py"
cat > "$srepo/folder-x/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(
    name="cli-anything-brand",
    version="0.1.0",
    entry_points={"console_scripts": ["cli-anything-brand=cli_anything.fx.fx_cli:main"]},
)
PY
cat > "$srepo/folder-x/agent-harness/cli_anything/fx/fx_cli.py" <<'PY'
import click
@click.group()
def main():
    """A demo."""
@main.command()
def one():
    """One."""
PY
if (cd "$srepo/blood" && env PYTHONDONTWRITEBYTECODE=1 tools/spec.sh folder-x > "$box/spec.log" 2>&1); then
  if grep -qF '"prog":"cli-anything-brand"' "$srepo/blood/adapters/folder-x/spec.blood" \
     && grep -qF 'Usage: cli-anything-brand' "$srepo/blood/adapters/folder-x/spec.blood"; then
    ok "spec.sh writes the command name from setup.py"
  else bad "spec.sh did not write the command name cli-anything-brand"; fi
else bad "spec.sh failed: $(tail -n 3 "$box/spec.log")"; fi
if (cd "$srepo/blood" && env BLOOD="$box/fakeblood" BLOOD_DB_DIR="$box/db" ./build.sh folder-x > "$box/build.log" 2>&1); then
  if [ -x "$srepo/blood/dist/cli-anything-brand" ] && [ ! -e "$srepo/blood/dist/cli-anything-folder-x" ]; then
    ok "build.sh builds dist/cli-anything-brand, not dist/cli-anything-folder-x"
  else bad "build.sh built $(ls "$srepo/blood/dist")"; fi
else bad "build.sh failed: $(tail -n 3 "$box/build.log")"; fi
# Without python3 in PATH, build.sh and spec.sh say in one line what is missing.
nopy="$box/nopy"; mkdir -p "$nopy"
for script in build.sh tools/spec.sh; do
  out="$(cd "$srepo/blood" && env PATH="$nopy" HOME="$box/home" BLOOD="$box/fakeblood" BLOOD_DB_DIR="$box/db" \
    "$BASH" "./$script" folder-x 2>&1)" && rc=0 || rc=$?
  if [ "$rc" != 0 ] && printf '%s' "$out" | grep -qF python3 && printf '%s' "$out" | grep -qF "3.9" \
     && [ "$(printf '%s\n' "$out" | wc -l | tr -d ' ')" = 1 ]; then
    ok "$script says in one line that python3 (3.9+) is missing"
  else bad "$script without python3: rc=$rc out='$out'"; fi
done

# 4. parity.py names the Python console script and finds the Blood binary by the command name from setup.py.
prepo="$box/parity-repo"
mkdir -p "$prepo/blood/tools" "$prepo/blood/parity/cases" "$prepo/blood/dist" "$prepo/folder-x/agent-harness/cli_anything/fx"
cp "$here/parity/parity.py" "$here/tools/entry.py" "$here/tools/py_iso.py" "$here/tools/tmpdir.py" "$prepo/blood/tools/"
cp "$here/parity/parity.py" "$prepo/blood/parity/"
: > "$prepo/folder-x/agent-harness/cli_anything/__init__.py"
: > "$prepo/folder-x/agent-harness/cli_anything/fx/__init__.py"
cat > "$prepo/folder-x/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="cli-anything-brand", version="0.1.0",
      entry_points={"console_scripts": ["cli-anything-brand=cli_anything.fx.fx_cli:main"]})
PY
cat > "$prepo/folder-x/agent-harness/cli_anything/fx/fx_cli.py" <<'PY'
import os, sys
def main():
    print("program=" + os.path.basename(sys.argv[0]))
    return 0
PY
cat > "$prepo/blood/parity/cases/folder-x.py" <<'PY'
from entry import program
assert program("folder-x") == "cli-anything-brand"
CASES = [("name", [[], ["--help"]])]
PY
printf '#!/bin/sh\necho "program=cli-anything-brand"\n' > "$prepo/blood/dist/cli-anything-brand"
chmod +x "$prepo/blood/dist/cli-anything-brand"
if (cd "$prepo/blood" && env PYTHONDONTWRITEBYTECODE=1 "$here/tools/py.sh" python "$prepo/blood/parity/parity.py" folder-x > "$box/parity.log" 2>&1); then
  ok "parity.py compares using cli-anything-brand for both sides"
else bad "parity.py failed: $(tail -n 6 "$box/parity.log")"; fi

# 5. io_test.py finds the built binary by the command name from setup.py.
irepo="$box/io-repo"
mkdir -p "$irepo/blood/tools" "$irepo/blood/parity/cases" "$irepo/blood/dist" "$irepo/folder-x/agent-harness"
cp "$here/tools/io_test.py" "$here/tools/entry.py" "$here/tools/py_iso.py" "$here/tools/tmpdir.py" "$irepo/blood/tools/"
cat > "$irepo/folder-x/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="cli-anything-brand", version="0.1.0",
      entry_points={"console_scripts": ["cli-anything-brand=cli_anything.fx.fx_cli:main"]})
PY
cat > "$irepo/blood/parity/cases/folder-x.py" <<'PY'
IO = {"own": [{"name": "help", "args": ["--help"], "exit": 0, "nonempty": True}]}
PY
printf '#!/bin/sh\necho "Usage: cli-anything-brand [OPTIONS]"\n' > "$irepo/blood/dist/cli-anything-brand"
chmod +x "$irepo/blood/dist/cli-anything-brand"
if (cd "$irepo/blood" && env PYTHONDONTWRITEBYTECODE=1 "$here/tools/py.sh" python "$irepo/blood/tools/io_test.py" folder-x > "$box/io.log" 2>&1); then
  ok "io_test.py checks dist/cli-anything-brand"
else bad "io_test.py failed: $(tail -n 4 "$box/io.log")"; fi

# 6. check_specs.py generates the spec with the command name from setup.py, not cli-anything-<folder>.
crepo="$box/check-specs-repo"
mkdir -p "$crepo/blood/tools" "$crepo/blood/dist" "$crepo/folder-x/agent-harness"
cp "$here/tools/check_specs.py" "$here/tools/entry.py" "$here/tools/py_iso.py" "$crepo/blood/tools/"
cat > "$crepo/folder-x/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="cli-anything-brand", version="0.1.0",
      entry_points={"console_scripts": ["cli-anything-brand=cli_anything.fx.fx_cli:main"]})
PY
cat > "$crepo/blood/tools/gen_spec.py" <<'PY'
import json, sys
if sys.argv[2] != "cli-anything-brand":
    sys.exit(f"gen_spec got prog {sys.argv[2]!r}, expected 'cli-anything-brand'")
spec = json.dumps({"prog": sys.argv[2], "nodes": [{"path": "", "group": False, "params": [], "loose": False}]}, separators=(",", ":"))
print("// Generated by tools/gen_spec.py from the Click definition. Do not edit.")
print(f'namespace {sys.argv[3]}\n\npub const SPEC: str = r####"{spec}"####')
PY
cat > "$crepo/blood/dist/kitcheck" <<'PY'
#!/usr/bin/env python3
import json, sys
req = json.loads(sys.stdin.readline())
nodes = json.loads(req["s"])["nodes"]
n = sum(not x["group"] for x in nodes)
print(json.dumps(json.dumps({"commands": [f"c{i}" for i in range(n)]})))
PY
chmod +x "$crepo/blood/dist/kitcheck"
if (cd "$crepo/blood" && env PYTHONDONTWRITEBYTECODE=1 "$here/tools/py.sh" python "$crepo/blood/tools/check_specs.py" folder-x > "$box/check_specs.log" 2>&1); then
  ok "check_specs.py generates the spec with the command name from setup.py"
else bad "check_specs.py failed: $(tail -n 4 "$box/check_specs.log")"; fi

# 7. verify.sh checks the built binary and spec against setup.py and fails when the spec names another program.
vrepo="$box/verify-repo"
mkdir -p "$vrepo/blood/tools" "$vrepo/blood/parity" "$vrepo/blood/adapters/folder-x" "$vrepo/folder-x/agent-harness"
cp "$here/verify.sh" "$here/build.sh" "$vrepo/blood/"
cp "$here/tools/entry.py" "$here/tools/spec.sh" "$here/tools/tmpdir.py" "$vrepo/blood/tools/"
printf 'BLOOD=%s\nBLOOD_DB_DIR=%s\n' "$box/fakeblood" "$box/db" > "$vrepo/blood/env.sh"
cat > "$vrepo/folder-x/agent-harness/setup.py" <<'PY'
from setuptools import setup
setup(name="cli-anything-brand", version="0.1.0",
      entry_points={"console_scripts": ["cli-anything-brand=cli_anything.fx.fx_cli:main"]})
PY
cat > "$vrepo/blood/tools/py.sh" <<'SH'
#!/usr/bin/env bash
while :; do case "${1:-}" in --with|--pythonpath) shift 2 ;; python) shift; break ;; *) break ;; esac; done
exec python3 "$@"
SH
cat > "$vrepo/blood/tools/gen_spec.py" <<'PY'
import sys
_, prog, ns = sys.argv[1:4]
print("// Generated by tools/gen_spec.py from the Click definition. Do not edit.")
print(f'namespace {ns}\n\npub const SPEC: str = r####"{{\"prog\":\"{prog}\",\"nodes\":[]}}"####')
PY
printf 'import sys\nsys.exit(0)\n' > "$vrepo/blood/tools/io_test.py"
printf '#!/usr/bin/env bash\nexit 0\n' > "$vrepo/blood/parity/run.sh"
chmod +x "$vrepo/blood/tools/py.sh" "$vrepo/blood/tools/spec.sh" "$vrepo/blood/parity/run.sh" "$vrepo/blood/verify.sh" "$vrepo/blood/build.sh"
printf '# folder-x\n' > "$vrepo/blood/adapters/folder-x/NOTES.md"
( cd "$vrepo/blood" && env PYTHONDONTWRITEBYTECODE=1 tools/spec.sh folder-x > "$box/vspec.log" 2>&1 )
vadir="$box/vadir"; mkdir -p "$vadir"
if (cd "$vrepo/blood" && env TMPDIR="$vadir" ./verify.sh __adapter folder-x 1 "$vadir" > "$box/verify.log" 2>&1); then
  if [ "$(cat "$vrepo/blood/dist/folder-x.fail" 2>/dev/null)" = 0 ] && [ -x "$vrepo/blood/dist/cli-anything-brand" ]; then
    ok "verify.sh accepts an adapter whose build and spec name cli-anything-brand"
  else bad "verify.sh failed a good adapter: $(tail -n 5 "$vrepo/blood/dist/folder-x.verify.log" 2>/dev/null)"; fi
else bad "verify.sh __adapter errored: $(tail -n 3 "$box/verify.log")"; fi
# A build.sh that exits 0 without building dist/cli-anything-brand: verify.sh must notice the missing binary.
cp "$vrepo/blood/build.sh" "$box/real-build.sh"
printf '#!/usr/bin/env bash\nexit 0\n' > "$vrepo/blood/build.sh"
chmod +x "$vrepo/blood/build.sh"
rm -f "$vrepo/blood/dist/cli-anything-brand"
if (cd "$vrepo/blood" && env TMPDIR="$vadir" ./verify.sh __adapter folder-x 1 "$vadir" > "$box/verify_nobin.log" 2>&1); then
  if [ "$(cat "$vrepo/blood/dist/folder-x.fail" 2>/dev/null)" = 1 ] \
     && grep -q 'build.sh did not build dist/cli-anything-brand' "$vrepo/blood/dist/folder-x.verify.log"; then
    ok "verify.sh fails when build.sh does not create dist/cli-anything-brand"
  else bad "verify.sh accepted a missing binary: $(tail -n 5 "$vrepo/blood/dist/folder-x.verify.log" 2>/dev/null)"; fi
else bad "verify.sh __adapter errored on missing binary: $(tail -n 3 "$box/verify_nobin.log")"; fi
cp "$box/real-build.sh" "$vrepo/blood/build.sh"; chmod +x "$vrepo/blood/build.sh"
# A spec.sh that leaves the wrong name in place: verify.sh must notice it disagrees with setup.py.
printf '#!/usr/bin/env bash\nexit 0\n' > "$vrepo/blood/tools/spec.sh"
sed -i.bak 's/cli-anything-brand/cli-anything-folder-x/g' "$vrepo/blood/adapters/folder-x/spec.blood"
if (cd "$vrepo/blood" && env TMPDIR="$vadir" ./verify.sh __adapter folder-x 1 "$vadir" > "$box/verify_bad.log" 2>&1); then
  if [ "$(cat "$vrepo/blood/dist/folder-x.fail" 2>/dev/null)" = 1 ] \
     && grep -q 'names its program differently' "$vrepo/blood/dist/folder-x.verify.log"; then
    ok "verify.sh fails when spec.blood names a different program than setup.py"
  else bad "verify.sh accepted a mismatched program name: $(tail -n 5 "$vrepo/blood/dist/folder-x.verify.log" 2>/dev/null)"; fi
else bad "verify.sh __adapter errored on mismatch: $(tail -n 3 "$box/verify_bad.log")"; fi

[ $fail = 0 ] && echo "✔ command names come from setup.py everywhere" || exit 1
