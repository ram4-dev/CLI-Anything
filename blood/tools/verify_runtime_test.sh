#!/usr/bin/env bash
# verify_runtime_test.sh   runs verify.sh in a throwaway copy of the repository with fake adapters, and proves:
#   - Ctrl-C (INT), SIGTERM and SIGHUP to verify.sh, alone or to its whole process group, make it exit non-zero in a
#     few seconds, with no worker, parity or child process left alive and no verify-adapter-* folder left;
#   - an adapter whose io checks hang ends FAILED with its name after ADAPTER_TIMEOUT, leaves no child, and the other
#     adapters still run and pass;
#   - a parity timeout shows the last lines parity wrote;
#   - a failed build never runs io_test on an old binary.
# It uses only /bin/sh, bash and sleep in the fake repository; it never builds Blood.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd -P)"
tmp_base="$(python3 "$here/tools/tmpdir.py" 2>/dev/null || true)"
[ -n "$tmp_base" ] || tmp_base="${TMPDIR:-/tmp}"
case "$tmp_base" in /*) ;; *) tmp_base="$PWD/$tmp_base" ;; esac
mkdir -p "$tmp_base"
tmp_base="$(cd "$tmp_base" && pwd -P)"
box="$(mktemp -d "$tmp_base/verify-runtime-test.XXXXXX")"
cleanup() {
  local rc=$?
  trap - EXIT
  case "$box" in
    "$tmp_base"/verify-runtime-test.*)
      if [ -n "$box" ] && [ -d "$box" ] && [ ! -L "$box" ]; then rm -rf -- "$box" || echo "could not remove $box" >&2; fi ;;
    *) echo "refusing to remove $box" >&2 ;;
  esac
  exit "$rc"
}
trap cleanup EXIT
fail=0; ok() { echo "✔ $*"; }; bad() { echo "✖ $*"; fail=1; }
# Start the fake verify in its own process group with default INT/HUP/TERM dispositions, even when this test itself
# was started in the background (where shells ignore INT and HUP).
launcher='import os, signal, sys; os.setpgrp(); signal.signal(signal.SIGINT, signal.SIG_DFL); signal.signal(signal.SIGHUP, signal.SIG_DFL); signal.signal(signal.SIGTERM, signal.SIG_DFL); os.execvp(sys.argv[1], sys.argv[1:])'

repo="$box/repo"; blood="$repo/blood"
mkdir -p "$blood/tools" "$blood/parity" "$blood/adapters" "$blood/dist"
cp "$here/verify.sh" "$blood/verify.sh"
cp "$here/tools/tmpdir.py" "$here/tools/entry.py" "$blood/tools/"
printf "BLOOD='%s'\nBLOOD_DB_DIR='%s'\n" "$box/fakeblood" "$box/db" > "$blood/env.sh"
cat > "$box/fakeblood" <<'EOF'
#!/bin/sh
mkdir -p dist 2>/dev/null || true
exit 0
EOF
chmod +x "$box/fakeblood"
for f in py_test.sh verify_test.sh io_test_test.sh parity_test.sh name_test.sh verify_runtime_test.sh db_gc_test.sh; do
  printf '#!/bin/sh\nexit 0\n' > "$blood/tools/$f"; chmod +x "$blood/tools/$f"
done
printf '#!/bin/sh\nexit 0\n' > "$blood/tools/spec.sh"; chmod +x "$blood/tools/spec.sh"
cat > "$blood/build.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
n="${1:-}"
ctl="${TEST_DIR:-/nonexistent}"
if [ -f "$ctl/build_fail" ] && grep -qxF "$n" "$ctl/build_fail"; then
  echo "compile error in $n" >&2
  exit 1
fi
mkdir -p dist
printf '#!/bin/sh\nexit 0\n' > "dist/cli-anything-$n"
chmod +x "dist/cli-anything-$n"
EOF
chmod +x "$blood/build.sh"
cat > "$blood/parity/run.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
n="${1:-}"; shift || true
ctl="${TEST_DIR:-/nonexistent}"
if [ -f "$ctl/parity_hang" ] && grep -qxF "$n" "$ctl/parity_hang"; then
  echo "parity for $n: line before the hang"
  sleep 300 &
  child=$!
  printf '%s %s %s\n' "$PPID" "$$" "$child" > "$ctl/pids-$n"
  wait "$child"
fi
printf '✔ %s fake case\n' "$n"
exit 0
EOF
chmod +x "$blood/parity/run.sh"
cat > "$blood/tools/py.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
if [ "${1:-}" = python ]; then shift; fi
script="${1:-}"; if [ $# -gt 0 ]; then shift; fi
ctl="${TEST_DIR:-/nonexistent}"
case "$script" in
  *tools/fuzz_kit.py) echo "20364/20364 identical" ;;
  *tools/check_sort.py) echo "11891/11891 identical" ;;
  *tools/check_errors.py) echo "78 classes, 632 Naming.label" ;;
  *parity/net_parity.py) echo "net scenarios ok" ;;
  *parity/blender_live_cross.py|*parity/blender_trajectory_cross.py)
    cname="$(basename "$script" .py)"
    if [ -f "$ctl/cross_hang" ] && grep -qxF "$cname" "$ctl/cross_hang"; then
      mkdir -p "${TMPDIR:?}/blender-cross-left"
      /bin/sh -c 'sleep 300 & c=$!; printf "%s %s %s\n" "$1" "$$" "$c" > "$2"; wait "$c"' sh "$$" "$ctl/pids-$cname" &
      wait $!
    else
      echo "✔ $cname fake cross"
      exit 0
    fi
    ;;
  *io_test.py)
    n="${1:-}"
    mkdir -p "$ctl"
    printf '%s\n' "$n" >> "$ctl/io-called"
    if [ -f "$ctl/io_hang" ] && grep -qxF "$n" "$ctl/io_hang"; then
      echo "io for $n: line before the hang"
      sleep 300 &
      child=$!
      printf '%s %s %s\n' "$PPID" "$$" "$child" > "$ctl/pids-io-$n"
      wait "$child"
    fi
    if [ -f "$ctl/io_fail" ] && grep -qxF "$n" "$ctl/io_fail"; then
      echo "✖ $n fake io failure"
      exit 1
    fi
    echo "io: 1 adapters, 1 checks, all write failures exit non-zero"
    ;;
  *) echo "ok" ;;
esac
EOF
chmod +x "$blood/tools/py.sh"
for name in zzhang zzok zzio zzold zztail blender; do
  mkdir -p "$blood/adapters/$name" "$repo/$name/agent-harness"
  cat > "$repo/$name/agent-harness/setup.py" <<PY
from setuptools import setup
setup(name="cli-anything-$name", version="0.1.0",
      entry_points={"console_scripts": ["cli-anything-$name=cli_anything.x.x_cli:main"]})
PY
  printf 'namespace %s\n\npub const SPEC: str = r####"{\"prog\":\"cli-anything-%s\",\"nodes\":[]}"####\n' "$name" "$name" \
    > "$blood/adapters/$name/spec.blood"
  printf '# %s\n' "$name" > "$blood/adapters/$name/NOTES.md"
done
: > "$blood/workspace.blood"; : > "$blood/package.lock"
printf 'dist/\n' > "$repo/.gitignore"
( cd "$repo" && git init -q . && git -c user.email=t@t -c user.name=t add -A && git -c user.email=t@t -c user.name=t commit -qm base )

# wait_file FILE SECONDS: true when FILE appears before the deadline.
wait_file() {
  local f="$1" deadline=$(( $(date +%s) + $2 ))
  while [ ! -e "$f" ] && [ "$(date +%s)" -lt "$deadline" ]; do sleep 0.1; done
  [ -e "$f" ]
}
# wait_gone PIDS...: true once none of the numbered processes is still alive (within 3 s).
wait_gone() {
  local deadline=$(( $(date +%s) + 3 )) p alive
  while :; do
    alive=0
    for p in "$@"; do
      if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then alive=1; fi
    done
    [ "$alive" = 0 ] && return 0
    [ "$(date +%s)" -ge "$deadline" ] && return 1
    sleep 0.1
  done
}
# stop_launched VPID WORKER [PID...]: cleanup for a failed case; only the pids this test started or read from its run.
stop_launched() {
  local vpid="${1:-}" worker="${2:-}"; shift 2 2>/dev/null || shift $#
  if [ -n "$vpid" ] && kill -0 -- "-$vpid" 2>/dev/null; then kill -TERM -- "-$vpid" 2>/dev/null || true; fi
  if [ -n "$worker" ] && kill -0 -- "-$worker" 2>/dev/null; then kill -TERM -- "-$worker" 2>/dev/null || true; fi
  for p in "$@"; do
    if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then kill -TERM "$p" 2>/dev/null || true; fi
  done
  sleep 0.3
  if [ -n "$vpid" ] && kill -0 -- "-$vpid" 2>/dev/null; then kill -KILL -- "-$vpid" 2>/dev/null || true; fi
  if [ -n "$worker" ] && kill -0 -- "-$worker" 2>/dev/null; then kill -KILL -- "-$worker" 2>/dev/null || true; fi
  for p in "$@"; do
    if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then kill -KILL "$p" 2>/dev/null || true; fi
  done
  if [ -n "$vpid" ]; then wait "$vpid" 2>/dev/null || true; fi
}

# 1. Signals to verify.sh while a fake adapter's parity hangs.
for spec in INT:pid INT:group TERM:pid TERM:group HUP:pid HUP:group; do
  sig="${spec%%:*}"; mode="${spec#*:}"
  label="$sig-$mode"
  ctl="$box/ctl-sig-$label"; rtmp="$box/tmp-sig-$label"; rlog="$box/log-sig-$label"
  mkdir -p "$ctl" "$rtmp"; printf 'zzhang\n' > "$ctl/parity_hang"
  env BASE=HEAD TEST_DIR="$ctl" TMPDIR="$rtmp" ADAPTER_TIMEOUT=30 JOBS=1 \
    python3 -c "$launcher" "$BASH" "$blood/verify.sh" zzhang > "$rlog" 2>&1 &
  vpid=$!
  if ! wait_file "$ctl/pids-zzhang" 15; then
    bad "$label: parity did not start"
    stop_launched "$vpid" ""
    continue
  fi
  read -r worker parity child < "$ctl/pids-zzhang"
  start=$SECONDS
  if [ "$mode" = pid ]; then kill -s "$sig" "$vpid" 2>/dev/null || true
  else kill -s "$sig" -- "-$vpid" 2>/dev/null || true; fi
  deadline=$(( SECONDS + 6 )); gone=0
  while [ "$SECONDS" -lt "$deadline" ]; do
    if ! kill -0 "$vpid" 2>/dev/null; then gone=1; break; fi
    sleep 0.1
  done
  if [ "$gone" != 1 ]; then
    bad "$label: verify.sh still running after 6 s"
    stop_launched "$vpid" "$worker" "$parity" "$child"
    continue
  fi
  rc=0; wait "$vpid" || rc=$?
  elapsed=$(( SECONDS - start ))
  left=""
  if ! wait_gone "$worker" "$parity" "$child"; then left="$worker $parity $child"; fi
  folders="$(find "$rtmp" -maxdepth 1 -type d -name 'verify-adapter-*' 2>/dev/null || true)"
  if [ "$rc" != 0 ] && [ -z "$left" ] && [ -z "$folders" ] && [ "$elapsed" -le 6 ]; then
    ok "$label: verify.sh exited $rc in ${elapsed}s, no processes or folders left"
  else
    bad "$label: rc=$rc elapsed=${elapsed}s left='${left}' folders='${folders}'"
    stop_launched "" "$worker"
  fi
done

# 2. io checks hang: that adapter ends FAILED by timeout, no child stays, the other adapter runs and passes.
ctl="$box/ctl-io"; rtmp="$box/tmp-io"; rlog="$box/log-io"
mkdir -p "$ctl" "$rtmp"; printf 'zzio\n' > "$ctl/io_hang"
env BASE=HEAD TEST_DIR="$ctl" TMPDIR="$rtmp" ADAPTER_TIMEOUT=3 JOBS=1 \
  python3 -c "$launcher" "$BASH" "$blood/verify.sh" zzio zzok > "$rlog" 2>&1 &
vpid=$!
deadline=$(( SECONDS + 12 )); gone=0
while [ "$SECONDS" -lt "$deadline" ]; do
  if ! kill -0 "$vpid" 2>/dev/null; then gone=1; break; fi
  sleep 0.1
done
io_pids=""; io_worker=""; io_py=""; io_child=""
if [ -f "$ctl/pids-io-zzio" ]; then
  read -r io_worker io_py io_child < "$ctl/pids-io-zzio"
  io_pids="$io_worker $io_py $io_child"
fi
if [ "$gone" != 1 ]; then
  bad "io timeout: verify.sh still running after 12 s"
  stop_launched "$vpid" "$io_worker" "$io_py" "$io_child"
else
  rc=0; wait "$vpid" || rc=$?
  left=""
  if [ -n "$io_pids" ] && ! wait_gone $io_pids; then left="$io_pids"; fi
  folders="$(find "$rtmp" -maxdepth 1 -type d -name 'verify-adapter-*' 2>/dev/null || true)"
  called="$(cat "$ctl/io-called" 2>/dev/null || true)"
  if [ "$rc" != 0 ] && grep -q 'FAILED: zzio' "$rlog" && ! grep -q 'FAILED: zzok' "$rlog" \
     && printf '%s\n' "$called" | grep -qxF zzok && [ -z "$left" ] && [ -z "$folders" ]; then
    ok "io timeout: zzio FAILED with its name, zzok ran and passed, no processes or folders left"
  else
    bad "io timeout: rc=$rc left='${left}' folders='${folders}' called='$(printf '%s' "$called" | tr '\n' ' ')' log='$(tail -n 3 "$rlog" | tr '\n' ' ')'"
    if [ -n "$io_worker" ]; then stop_launched "" "$io_worker" "$io_py" "$io_child"; fi
  fi
fi

# 3. A parity timeout shows the end of what parity wrote.
ctl="$box/ctl-tail"; rtmp="$box/tmp-tail"; rlog="$box/log-tail"
mkdir -p "$ctl" "$rtmp"; printf 'zztail\n' > "$ctl/parity_hang"
env BASE=HEAD TEST_DIR="$ctl" TMPDIR="$rtmp" ADAPTER_TIMEOUT=2 JOBS=1 \
  python3 -c "$launcher" "$BASH" "$blood/verify.sh" zztail > "$rlog" 2>&1 &
vpid=$!
deadline=$(( SECONDS + 10 )); gone=0
while [ "$SECONDS" -lt "$deadline" ]; do
  if ! kill -0 "$vpid" 2>/dev/null; then gone=1; break; fi
  sleep 0.1
done
if [ "$gone" != 1 ]; then
  bad "parity timeout tail: verify.sh still running after 10 s"
  stop_launched "$vpid" ""
else
  rc=0; wait "$vpid" || rc=$?
  worker=""; parity=""; child=""
  if [ -f "$ctl/pids-zztail" ]; then read -r worker parity child < "$ctl/pids-zztail"; fi
  left=""
  if [ -n "$worker" ] && ! wait_gone "$worker" "$parity" "$child"; then left="$worker $parity $child"; fi
  folders="$(find "$rtmp" -maxdepth 1 -type d -name 'verify-adapter-*' 2>/dev/null || true)"
  if [ "$rc" != 0 ] && grep -q 'FAILED: zztail' "$rlog" && grep -q 'line before the hang' "$rlog" \
     && [ -z "$left" ] && [ -z "$folders" ]; then
    ok "parity timeout: shows the last lines parity wrote"
  else
    bad "parity timeout: rc=$rc left='${left}' folders='${folders}' log='$(tail -n 5 "$rlog" | tr '\n' ' ')'"
    if [ -n "$worker" ]; then stop_launched "" "$worker" "$parity" "$child"; fi
  fi
fi

# 4. A failed build does not run io on a stale binary.
ctl="$box/ctl-build"; rtmp="$box/tmp-build"; rlog="$box/log-build"
mkdir -p "$ctl" "$rtmp" "$blood/dist"; printf 'zzold\n' > "$ctl/build_fail"
printf '#!/bin/sh\nexit 0\n' > "$blood/dist/cli-anything-zzold"; chmod +x "$blood/dist/cli-anything-zzold"
env BASE=HEAD TEST_DIR="$ctl" TMPDIR="$rtmp" ADAPTER_TIMEOUT=5 JOBS=1 \
  python3 -c "$launcher" "$BASH" "$blood/verify.sh" zzold > "$rlog" 2>&1 &
vpid=$!
deadline=$(( SECONDS + 10 )); gone=0
while [ "$SECONDS" -lt "$deadline" ]; do
  if ! kill -0 "$vpid" 2>/dev/null; then gone=1; break; fi
  sleep 0.1
done
if [ "$gone" != 1 ]; then
  bad "stale io: verify.sh still running after 10 s"
  stop_launched "$vpid" ""
else
  rc=0; wait "$vpid" || rc=$?
  called="$(cat "$ctl/io-called" 2>/dev/null || true)"
  folders="$(find "$rtmp" -maxdepth 1 -type d -name 'verify-adapter-*' 2>/dev/null || true)"
  if [ "$rc" != 0 ] && ! printf '%s\n' "$called" | grep -qxF zzold && [ -z "$folders" ]; then
    ok "failed build: io does not run on the old binary"
  else
    bad "failed build: rc=$rc called='$(printf '%s' "$called" | tr '\n' ' ')' folders='${folders}'"
  fi
fi

# 5. Blender cross scripts run in their own process group, with the same deadline and cleanup, and stop on signals.
for script in blender_live_cross blender_trajectory_cross; do
  for spec in INT:pid INT:group TERM:pid TERM:group HUP:pid HUP:group; do
    sig="${spec%%:*}"; mode="${spec#*:}"
    label="cross-$script-$sig-$mode"
    ctl="$box/ctl-$label"; rtmp="$box/tmp-$label"; rlog="$box/log-$label"
    mkdir -p "$ctl" "$rtmp"; printf '%s\n' "$script" > "$ctl/cross_hang"
    env BASE=HEAD TEST_DIR="$ctl" TMPDIR="$rtmp" ADAPTER_TIMEOUT=30 JOBS=1 \
      python3 -c "$launcher" "$BASH" "$blood/verify.sh" blender > "$rlog" 2>&1 &
    vpid=$!
    if ! wait_file "$ctl/pids-$script" 15; then
      bad "$label: cross script did not start"
      stop_launched "$vpid" ""
      continue
    fi
    read -r worker wrapper child < "$ctl/pids-$script"
    start=$SECONDS
    if [ "$mode" = pid ]; then kill -s "$sig" "$vpid" 2>/dev/null || true
    else kill -s "$sig" -- "-$vpid" 2>/dev/null || true; fi
    deadline=$(( SECONDS + 6 )); gone=0
    while [ "$SECONDS" -lt "$deadline" ]; do
      if ! kill -0 "$vpid" 2>/dev/null; then gone=1; break; fi
      sleep 0.1
    done
    if [ "$gone" != 1 ]; then
      bad "$label: verify.sh still running after 6 s"
      stop_launched "$vpid" "$worker" "$wrapper" "$child"
      continue
    fi
    rc=0; wait "$vpid" || rc=$?
    elapsed=$(( SECONDS - start ))
    left=""
    if ! wait_gone "$worker" "$wrapper" "$child"; then left="$worker $wrapper $child"; fi
    folders="$(find "$rtmp" -maxdepth 2 \( -name 'verify-adapter-*' -o -name 'blender-cross-left' \) 2>/dev/null || true)"
    if [ "$rc" != 0 ] && [ -z "$left" ] && [ -z "$folders" ] && [ "$elapsed" -le 6 ]; then
      ok "$label: verify.sh exited $rc in ${elapsed}s, no processes or folders left"
    else
      bad "$label: rc=$rc elapsed=${elapsed}s left='${left}' folders='${folders}'"
      stop_launched "" "$worker" "$wrapper" "$child"
    fi
  done
done

# A hanging cross script is cut by ADAPTER_TIMEOUT like an adapter, leaving no process or folder.
ctl="$box/ctl-cross-timeout"; rtmp="$box/tmp-cross-timeout"; rlog="$box/log-cross-timeout"
mkdir -p "$ctl" "$rtmp"; printf 'blender_live_cross\n' > "$ctl/cross_hang"
env BASE=HEAD TEST_DIR="$ctl" TMPDIR="$rtmp" ADAPTER_TIMEOUT=2 JOBS=1 \
  python3 -c "$launcher" "$BASH" "$blood/verify.sh" blender > "$rlog" 2>&1 &
vpid=$!
deadline=$(( SECONDS + 15 )); gone=0
while [ "$SECONDS" -lt "$deadline" ]; do
  if ! kill -0 "$vpid" 2>/dev/null; then gone=1; break; fi
  sleep 0.1
done
if [ "$gone" != 1 ]; then
  bad "cross timeout: verify.sh still running after 15 s"
  stop_launched "$vpid" ""
else
  rc=0; wait "$vpid" || rc=$?
  worker=""; wrapper=""; child=""
  if [ -f "$ctl/pids-blender_live_cross" ]; then read -r worker wrapper child < "$ctl/pids-blender_live_cross"; fi
  left=""
  if [ -n "$worker" ] && ! wait_gone "$worker" "$wrapper" "$child"; then left="$worker $wrapper $child"; fi
  folders="$(find "$rtmp" -maxdepth 2 \( -name 'verify-adapter-*' -o -name 'blender-cross-left' \) 2>/dev/null || true)"
  if [ "$rc" != 0 ] && grep -q 'blender live cross FAILED (timed out after 2s)' "$rlog" && [ -z "$left" ] && [ -z "$folders" ]; then
    ok "cross timeout: blender live cross FAILED with its name, no processes or folders left"
  else
    bad "cross timeout: rc=$rc left='${left}' folders='${folders}' log='$(tail -n 5 "$rlog" | tr '\n' ' ')'"
    if [ -n "$worker" ]; then stop_launched "" "$worker" "$wrapper" "$child"; fi
  fi
fi

[ $fail = 0 ] && echo "✔ verify.sh stops its adapters and cross scripts on signals, cuts hung checks and does not reuse old binaries" || exit 1
