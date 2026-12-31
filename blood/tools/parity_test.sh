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
# A draw.io case that expects no app must search an empty PATH, and when the macOS app file exists it is left out
# and says so, using a fake app file (the real app is never started).
if out="$("$root/tools/py.sh" python - "$here" "$box" <<'PY' 2>&1
import contextlib, importlib.util, io, os, pathlib, sys
here, box = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
os.environ["HOME"] = str(box)
os.environ["TMPDIR"] = str(box / "tmp")
sys.path.insert(0, str(here / "parity" / "cases"))
sys.path.insert(0, str(here / "tools"))
import _drawio
cases = [("export without the app", []), ("other", [])]
fake = box / "Fake.app" / "drawio"; fake.parent.mkdir(); fake.write_text("#!/bin/sh\nexit 0\n")
buf = io.StringIO()
kept = _drawio.without_app(cases, mac_app=str(fake), out=buf)
assert [t for t, _ in kept] == ["other"], kept
assert "NOT RUN: export without the app" in buf.getvalue() and str(fake) in buf.getvalue(), buf.getvalue()
buf2 = io.StringIO()
assert _drawio.without_app(cases, mac_app=str(box / "absent"), out=buf2) == cases and buf2.getvalue() == ""
# Without the app, the no-app cases are present and search only an empty PATH.
_drawio.MAC_APP = str(box / "absent")
spec = importlib.util.spec_from_file_location("drawio_case", here / "parity" / "cases" / "drawio.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
no_app = [(title, steps) for title, steps in m.CASES if title.startswith("export without the app")]
assert len(no_app) == 2, [t for t, _ in m.CASES]
for title, steps in no_app:
    env = steps[0]
    assert env[0] == "env" and env[1]["PATH"] == str(m.EMPTY), (title, env)
    assert not any(m.EMPTY.iterdir()), list(m.EMPTY.iterdir())
# With the app file present, drawio.py itself must leave the no-app cases out and say so.
_drawio.MAC_APP = str(fake)
err = io.StringIO()
with contextlib.redirect_stderr(err):
    spec = importlib.util.spec_from_file_location("drawio_case_with_app", here / "parity" / "cases" / "drawio.py")
    m2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(m2)
assert not any(title.startswith("export without the app") for title, _ in m2.CASES), [t for t, _ in m2.CASES]
assert "NOT RUN: export without the app" in err.getvalue() and str(fake) in err.getvalue(), err.getvalue()
print("drawio no-app cases hide installed programs")
# The macOS interactive crash of Python is accepted only on macOS.
spec = importlib.util.spec_from_file_location("mermaid_case", here / "parity" / "cases" / "mermaid.py")
mm = importlib.util.module_from_spec(spec); spec.loader.exec_module(mm)
assert not mm.macos_crash_allowed(1, "banner\n", "CRASH OSError: [Errno 22] Invalid argument\n", platform="linux")
assert not mm.macos_crash_allowed(1, "banner\n", "CRASH OSError: [Errno 22] Invalid argument\n", platform="freebsd")
assert mm.macos_crash_allowed(1, "banner\n", "CRASH OSError: [Errno 22] Invalid argument\n", platform="darwin")
spec = importlib.util.spec_from_file_location("minimax_case", here / "parity" / "cases" / "minimax.py")
mx = importlib.util.module_from_spec(spec); spec.loader.exec_module(mx)
b = "banner\n"
assert not mx.interactive_crash_allowed(1, b + "x", "CRASH OSError: [Errno 22] Invalid argument\n", b, platform="linux")
assert not mx.interactive_crash_allowed(1, b + "x", "CRASH OSError: [Errno 22] Invalid argument\n", b, platform="freebsd")
assert mx.interactive_crash_allowed(1, b + "x", "CRASH OSError: [Errno 22] Invalid argument\n", b, platform="darwin")
print("macOS interactive crash is accepted only on macOS")
# The call sites must use the real platform, not only the helpers given one as an argument.
if sys.platform == "linux":
    # On Linux, the macOS REPL crash is not accepted at the call site.
    m_args = [[], ["--json"], ["repl"]]
    m_refusal = "Error: interactive mode is not available in this build. Run 'cli-anything-mermaid --help' for the commands.\n"
    m_banner = "cli-anything-mermaid\nType help for commands, quit to exit\n"
    m_crash = "CRASH OSError: [Errno 22] Invalid argument\n"
    m_py = [(a, 1, m_banner, m_crash) for a in m_args]
    m_bl = [(a, 2, "", "No such command 'repl'\n" if a == ["repl"] else m_refusal) for a in m_args]
    assert not mm.interactive_check((m_py, {}), (m_bl, {})), "mermaid interactive_check accepts the macOS crash on Linux"
    # minimax has two call sites: the plain command and repl.
    mx_banner = ("\u256d" + "\u2500" * 54 + "\u256e\n"
        "\u2502 \u25c6  cli-anything \u00b7 Minimax                            \u2502\n"
        "\u2502    v1.0.0                                            \u2502\n"
        "\u2502                                                      \u2502\n"
        "\u2502    Type help for commands, quit to exit              \u2502\n"
        "\u2570" + "\u2500" * 54 + "\u256f\n\n")
    mx_linux_out = mx_banner + "  \x1b[38;5;80m\u25b8\x1b[0m Goodbye!\n\n"
    mx_linux_err = "Warning: Input is not a terminal (fd=0).\n"
    mx_crash = "CRASH OSError: [Errno 22] Invalid argument\n"
    mx_refusal = "Error: interactive mode is not available in this build. Run 'cli-anything-minimax --help' for the commands.\n"
    mx_repl_err = "Usage: cli-anything-minimax [OPTIONS] COMMAND [ARGS]...\nTry 'cli-anything-minimax --help' for help.\n\nError: No such command 'repl'.\n"
    mx_blood = ([([], 2, "", mx_refusal), (["repl"], 2, "", mx_repl_err)], {})
    for crash_args in ([], ["repl"]):
        py = [((a, 1, mx_banner, mx_crash) if a == crash_args else (a, 0, mx_linux_out, mx_linux_err)) for a in ([], ["repl"])]
        assert not mx.interactive_exact((py, {}), mx_blood), f"minimax interactive_exact accepts the macOS crash on Linux for {crash_args}"
    # adguardhome keeps the two non-UTF-8 file-name cases on Linux, without a notice.
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        spec = importlib.util.spec_from_file_location("adguardhome_case", here / "parity" / "cases" / "adguardhome.py")
        ag = importlib.util.module_from_spec(spec); spec.loader.exec_module(ag)
    titles = [t for t, _ in ag.CASES]
    for wanted in ("non-UTF-8 --config names the same file", "non-UTF-8 HOME names the same folder"):
        assert wanted in titles, f"adguardhome lost the case on Linux: {wanted}"
    assert "NOT RUN: non-UTF-8" not in err.getvalue(), err.getvalue()
    print("Linux call sites use the real platform")
PY
)"; then ok "$out"; else bad "drawio no-app protection: $out"; fi

[ $fail = 0 ] && echo "✔ parity.py detects a difference" || exit 1
