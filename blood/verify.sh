#!/usr/bin/env bash
# verify.sh [NAME...]  everything a change must pass. Without names: the adapters changed since the base branch, or all
# of them when something shared changed. BASE (default origin/blood) is what it compares with.
# Adapters run in parallel, as many as the cores and the memory allow; JOBS overrides the cases each adapter runs at once.
# ADAPTER_TIMEOUT (seconds, default 1800) stops an adapter that hangs, its io checks included; it ends FAILED with its
# name. The adapter runs in its own process group: on a timeout, after 10 s, the whole group is killed, and its temporary folder (TMPDIR /
# verify-adapter-NAME-*) is removed. The Blender cross scripts run the same way, each in its own group and temporary
# folder, with the same deadline and cleanup. Ctrl-C, SIGTERM and SIGHUP to verify.sh (alone or its whole group) stop
# every worker's group the same way and remove its folder. A worker killed with kill -9 is noticed by the parent, which
# still kills what is left of its group and removes its folder; if verify.sh itself is killed with kill -9, nothing
# can: the processes and folders of its adapters stay.
set -euo pipefail
self="$(cd "$(dirname "$0")" && pwd -P)/$(basename "$0")"; cd "$(dirname "$0")"; . ./env.sh
mode="${1:-}"
# Keep temporary files out of a small or quota-limited /tmp unless TMPDIR is already set.
if [ -z "${TMPDIR:-}" ]; then tmp_base="$(python3 "$PWD/tools/tmpdir.py" 2>/dev/null || true)"; [ -n "$tmp_base" ] && export TMPDIR="$tmp_base"; fi

run_adapter() {
  n="$2"; inner="$3"; adir="$4"; section="dist/$n.verify.log"; f=0
  mkdir -p dist
  : > "$section"
  # All temporary files of this adapter go in its own folder, which the parent made and removes once the worker is
  # gone (also after a timeout or kill -9).
  export TMPDIR="$adir"
  if ! ./build.sh "$n" >> "$section" 2>&1; then echo 1 > "dist/$n.fail"; return; fi
  cp "adapters/$n/spec.blood" "dist/$n.spec"
  if tools/spec.sh "$n" >> "$section" 2>&1; then
    if ! cmp -s "adapters/$n/spec.blood" "dist/$n.spec"; then echo "spec.blood was edited or is stale" >> "$section"; cp "dist/$n.spec" "adapters/$n/spec.blood"; f=1; fi
  else f=1; fi
  prog="$(python3 tools/entry.py --prog "$n")"
  if [ ! -x "dist/$prog" ]; then echo "build.sh did not build dist/$prog, the command name in ../$n/agent-harness/setup.py" >> "$section"; f=1; fi
  if [ -d "../$n/agent-harness" ] && ! grep -qF "\"prog\":\"$prog\"" "adapters/$n/spec.blood"; then
    echo "adapters/$n/spec.blood names its program differently from ../$n/agent-harness/setup.py ($prog)" >> "$section"; f=1
  fi
  if [ ! -f "adapters/$n/NOTES.md" ]; then echo "missing adapters/$n/NOTES.md" >> "$section"; f=1; fi
  if ! parity/run.sh "$n" -j "$inner" > "dist/$n.log" 2>&1; then f=1; echo "parity FAILED: $n" >> "$section"; fi
  grep -vE '^✔' "dist/$n.log" >> "$section" || true
  if ! tools/py.sh python tools/io_test.py "$n" > "dist/$n.io.log" 2>&1; then f=1; echo "io FAILED: $n" >> "$section"; fi
  echo "$f" > "dist/$n.fail"
}
if [ "$mode" = "__adapter" ]; then run_adapter "$@"; exit 0; fi
if [ "$mode" = "__cross" ]; then
  n="$2"; script="$3"; adir="$4"
  mkdir -p dist
  export TMPDIR="$adir"
  exec tools/py.sh python "parity/$script" > "dist/$n.log" 2>&1
fi
if [ "$mode" = "__names" ]; then shift; fi

# BASE may not exist (a push that creates the branch, a force-push): then there is no base to diff
# against, every adapter runs when no names are given, and the store fuzz still runs.
base="$(git merge-base HEAD "${BASE:-origin/blood}" 2>/dev/null)" || base=""
changed=""
if [ -n "$base" ]; then
  changed="$(git diff --name-only "$base" -- . ; git ls-files --others --exclude-standard -- .)"
fi
store_changed=0
if [ -z "$base" ] || printf '%s\n' "$changed" | grep -qE '^blood/(store/|package\.lock$|workspace\.blood$)'; then store_changed=1; fi
if [ $# -eq 0 ]; then
  # A change in one adapter's own files runs that adapter: blood/adapters/NAME/, blood/parity/cases/NAME.py,
  # blood/parity/cases/_NAME.py (an optional module for adapter NAME) and blood/parity/fake_NAME.py (its
  # stand-in), the last two only when adapters/NAME exists. Documentation alone runs nothing. Anything else
  # under blood/ is shared and runs every adapter, also files and folders added later: when in doubt, all.
  all=0
  if [ -z "$base" ]; then all=1; fi
  for f in $changed; do
    [ "$all" = 1 ] && break
    case "$f" in
      blood/adapters/*/*) continue ;;
      blood/README.md|blood/AGENTS.md|blood/DIFFERENCES.md|blood/PILOT.md|blood/SUMMARY.md) continue ;;
      blood/parity/cases/_*.py)
        own="${f#blood/parity/cases/}"
        case "$own" in */*) ;; *)
          own="${own%.py}"; own="${own#_}"; [ -d "adapters/$own" ] && continue ;;
        esac ;;
      blood/parity/cases/*.py)
        own="${f#blood/parity/cases/}"
        case "$own" in */*) ;; *)
          own="${own%.py}"; [ -d "adapters/$own" ] && continue ;;
        esac ;;
      blood/parity/fake_*.py)
        own="${f#blood/parity/}"
        case "$own" in */*) ;; *)
          own="${own%.py}"; own="${own#fake_}"; [ -d "adapters/$own" ] && continue ;;
        esac ;;
      # The test of this script and the selection it proves: in blood/tools/, and running every adapter is right.
    esac
    all=1
  done
  if [ "$all" = 1 ]; then set -- $(ls adapters)
  else set -- $(printf '%s\n' "$changed" | sed -nE 's#^blood/adapters/([^/]+)/.*#\1#p; s#^blood/parity/cases/_?([^_/][^/]*)\.py#\1#p; s#^blood/parity/fake_([^_/][^/]*)\.py#\1#p' | sort -u); fi
fi
if [ "$mode" = "__names" ]; then printf '%s\n' "$@"; exit 0; fi
b() { "$BLOOD" --db "$BLOOD_DB_DIR" "$@"; }
echo "== lock";  "$BLOOD" pkg lock; git diff --exit-code --stat -- package.lock || { echo "package.lock is stale: commit it"; exit 1; }
echo "== check"; b check --all-errors
echo "== test";  b test
echo "== python"; tools/py_test.sh
echo "== verify"; tools/verify_test.sh
echo "== verify_runtime"; tools/verify_runtime_test.sh
echo "== io_test"; tools/io_test_test.sh
echo "== parity_test"; tools/parity_test.sh
echo "== name"; tools/name_test.sh
echo "== cache";  tools/db_gc_test.sh
echo "== fuzz";  b build kitcheck.main -o dist/kitcheck; tools/py.sh python tools/fuzz_kit.py dist/kitcheck "${SEED:-1}" 2000 > dist/fuzz.log 2>&1 || { tail -40 dist/fuzz.log; echo "fuzz FAILED"; exit 1; }
tail -1 dist/fuzz.log
if [ "$store_changed" = 1 ]; then
  echo "== store fuzz"; b build store.fuzzcheck.main -o dist/storecheck
  for seed in "${SEED:-1}" 27; do
    tools/py.sh --with store/requirements.txt python store/fuzz_store.py dist/storecheck "$seed" "${STORE_FUZZ_N:-400}" > "dist/store_fuzz_$seed.log" 2>&1 || { tail -40 "dist/store_fuzz_$seed.log"; echo "store fuzz FAILED (seed $seed)"; exit 1; }
    echo "seed $seed: $(tail -1 "dist/store_fuzz_$seed.log")"
  done
fi
echo "== sort"; tools/py.sh python tools/check_sort.py dist/kitcheck > dist/sort.log 2>&1 || { tail -40 dist/sort.log; echo "sort FAILED"; exit 1; }
tail -1 dist/sort.log
echo "== errors"; tools/py.sh python tools/check_errors.py dist/kitcheck > dist/errors.log 2>&1 || { tail -40 dist/errors.log; echo "errors FAILED"; exit 1; }
tail -1 dist/errors.log
echo "== net"
"$BLOOD" --db "$BLOOD_DB_DIR" build net.main -o dist/netcheck
fail=0
tools/py.sh python parity/net_parity.py dist/netcheck > dist/net.log 2>&1 || { cat dist/net.log; fail=1; }
grep -vE '^✔' dist/net.log || true

# Cores and memory decide how many adapters run at once; each adapter runs JOBS cases at once (2 by default).
cores="$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 1)"
mem_mb=""
if [ "$(uname -s)" = Darwin ]; then
  mem_mb="$(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1048576 ))"
elif [ -r /proc/meminfo ]; then
  read -r total avail < <(awk '/^MemTotal:/ {t=$2} /^MemAvailable:/ {a=$2} END {printf "%d %d\n", t / 1024, a / 1024}' /proc/meminfo)
  mem_mb="$avail"
  group="$(sed -n 's/^0:://p' /proc/self/cgroup 2>/dev/null || true)"
  for f in "/sys/fs/cgroup$group/memory.max" /sys/fs/cgroup/memory.max; do
    if [ -r "$f" ]; then
      v="$(cat "$f" 2>/dev/null || true)"
      case "$v" in ''|max|*[!0-9]*) ;; *) v="$(( v / 1048576 ))"; [ "$v" -lt "$mem_mb" ] && mem_mb="$v"; break ;; esac
    fi
  done
fi
case "$mem_mb" in ''|*[!0-9]*) mem_mb=2048 ;; esac
slots="$(( mem_mb / 512 ))"; [ "$slots" -gt "$cores" ] && slots="$cores"; [ "$slots" -lt 1 ] && slots=1
if [ -n "${JOBS:-}" ]; then
  # JOBS is the cases per adapter at most; with more than one adapter it leaves at least two adapters at once so CI
  # (JOBS=4 on 4 cores) still runs 2 adapters x 2 cases, and a single adapter gets all slots.
  if [ $# -ge 2 ] && [ "$JOBS" -gt $(( slots / 2 )) ] && [ $(( slots / 2 )) -ge 1 ]; then inner=$(( slots / 2 )); else inner="$JOBS"; fi
  [ "$inner" -gt "$slots" ] && inner="$slots"
  case "$inner" in ''|*[!0-9]*|0) inner=1 ;; esac
  outer="$(( slots / inner ))"; [ "$outer" -lt 1 ] && outer=1
else inner=2; [ "$inner" -gt "$slots" ] && inner="$slots"; outer="$(( slots / inner ))" ; fi
ADAPTER_TIMEOUT="${ADAPTER_TIMEOUT:-1800}"
case "$ADAPTER_TIMEOUT" in ''|*[!0-9]*|0) echo "ADAPTER_TIMEOUT must be a positive number of seconds"; exit 64 ;; esac

for n in "$@"; do [ -d "adapters/$n" ] || { echo "no adapter $n"; exit 2; }; done
# One adapter at a time per slot, each in its own process group; when it passes ADAPTER_TIMEOUT the whole group gets
# TERM and 10 s later KILL (exit 124 in dist/NAME.status). After the worker is gone, whatever is left of its group is
# killed too, and its temporary folder is removed. Works the same with or without timeout(1).
tmp_root="$(python3 "$PWD/tools/tmpdir.py" 2>/dev/null || true)"
[ -n "$tmp_root" ] || tmp_root="${TMPDIR:-/tmp}"
case "$tmp_root" in /*) ;; *) tmp_root="$PWD/$tmp_root" ;; esac
if [ ! -d "$tmp_root" ]; then mkdir -p "$tmp_root" 2>/dev/null || true; fi
if [ -d "$tmp_root" ]; then tmp_root="$(cd "$tmp_root" && pwd -P)"; else echo "can't use temporary folder $tmp_root" >&2; exit 1; fi

remove_adir() {
  local d="${1:-}"
  case "$d" in
    '') echo "refusing to remove an empty temporary folder path" >&2 ;;
    "$tmp_root"/verify-adapter-*)
      if [ -L "$d" ]; then echo "refusing to remove symlink $d" >&2
      elif [ -d "$d" ]; then rm -rf -- "$d" || echo "could not remove temporary folder $d" >&2
      fi ;;
    *) echo "refusing to remove $d: not inside $tmp_root" >&2 ;;
  esac
}

# Stop one adapter's process group (the pid is the worker this run started) and wait for the group to go.
terminate_group() {
  local pid="$1" ticks="${2:-25}" i=0
  [ -n "$pid" ] || return 0
  if ! kill -0 -- "-$pid" 2>/dev/null; then
    wait "$pid" 2>/dev/null || true
    return 0
  fi
  kill -TERM -- "-$pid" 2>/dev/null || true
  while [ "$i" -lt "$ticks" ]; do
    if ! kill -0 "$pid" 2>/dev/null; then
      wait "$pid" 2>/dev/null || true
      if ! kill -0 -- "-$pid" 2>/dev/null; then return 0; fi
    fi
    sleep 0.2; i=$((i + 1))
  done
  if kill -0 -- "-$pid" 2>/dev/null; then kill -KILL -- "-$pid" 2>/dev/null || true; fi
  wait "$pid" 2>/dev/null || true
  i=0
  while kill -0 -- "-$pid" 2>/dev/null && [ "$i" -lt 25 ]; do
    wait "$pid" 2>/dev/null || true
    if kill -0 -- "-$pid" 2>/dev/null; then sleep 0.2; i=$((i + 1)); fi
  done
}

# Runs one Blender cross script like an adapter: its own process group, deadline and temporary folder, tracked in
# slot 0 so the traps and timeouts stop it and remove its folder too.
run_cross() {
  local n="$1" script="$2" adir pid rc=0
  adir="$(mktemp -d "$tmp_root/verify-adapter-$n-XXXXXX")"
  adir="$(cd "$adir" && pwd -P)"
  slot_n[0]="$n"; slot_pid[0]=""; slot_adir[0]="$adir"; slot_deadline[0]=$(( $(date +%s) + ADAPTER_TIMEOUT ))
  set -m
  "$BASH" "$self" __cross "$n" "$script" "$adir" &
  pid=$!
  set +m
  slot_pid[0]="$pid"
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$(date +%s)" -ge "${slot_deadline[0]}" ]; then
      terminate_group "$pid" 50
      wait "$pid" 2>/dev/null || true
      remove_adir "$adir"
      slot_n[0]=""; slot_pid[0]=""; slot_adir[0]=""; slot_deadline[0]=0
      return 124
    fi
    sleep 0.2
  done
  rc=0; wait "$pid" || rc=$?
  terminate_group "$pid" 25
  remove_adir "$adir"
  slot_n[0]=""; slot_pid[0]=""; slot_adir[0]=""; slot_deadline[0]=0
  return "$rc"
}

slot_n=(); slot_pid=(); slot_adir=(); slot_deadline=()
for ((s = 0; s < outer; s++)); do
  slot_n[$s]=""; slot_pid[$s]=""; slot_adir[$s]=""; slot_deadline[$s]=0
done
cleaning=0
cleanup_active() {
  local ticks="$1" s pid adir
  for ((s = 0; s < outer; s++)); do
    pid="${slot_pid[$s]:-}"; adir="${slot_adir[$s]:-}"
    if [ -n "$pid" ]; then
      terminate_group "$pid" "$ticks"
      wait "$pid" 2>/dev/null || true
    fi
    if [ -n "$adir" ]; then remove_adir "$adir"; fi
    slot_n[$s]=""; slot_pid[$s]=""; slot_adir[$s]=""; slot_deadline[$s]=0
  done
}
on_signal() {
  local sig="$1" code="$2"
  if [ "$cleaning" = 1 ]; then return 0; fi
  cleaning=1
  trap '' INT TERM HUP
  set +e
  cleanup_active 10
  echo "verify.sh: $sig, stopped its adapters and removed their folders" >&2
  exit "$code"
}
on_exit() {
  local rc=$?
  trap - EXIT
  if [ "$cleaning" = 1 ]; then exit "$rc"; fi
  cleaning=1
  trap '' INT TERM HUP
  set +e
  cleanup_active 25
  exit "$rc"
}
trap 'on_signal INT 130' INT
trap 'on_signal TERM 143' TERM
trap 'on_signal HUP 129' HUP
trap 'on_exit' EXIT

for n in "$@"; do
  rm -f "dist/$n.fail" "dist/$n.status" "dist/$n.log" "dist/$n.io.log"
done
names=("$@")
next=0
while :; do
  for ((s = 0; s < outer; s++)); do
    if [ -z "${slot_pid[$s]:-}" ] && [ "$next" -lt "${#names[@]}" ]; then
      n="${names[$next]}"; next=$((next + 1))
      adir="$(mktemp -d "$tmp_root/verify-adapter-$n-XXXXXX")"
      adir="$(cd "$adir" && pwd -P)"
      set -m
      "$BASH" "$self" __adapter "$n" "$inner" "$adir" &
      pid=$!
      set +m
      slot_n[$s]="$n"; slot_pid[$s]="$pid"; slot_adir[$s]="$adir"
      slot_deadline[$s]=$(( $(date +%s) + ADAPTER_TIMEOUT ))
    fi
  done
  for ((s = 0; s < outer; s++)); do
    pid="${slot_pid[$s]:-}"
    [ -n "$pid" ] || continue
    n="${slot_n[$s]}"; adir="${slot_adir[$s]}"
    if [ "$(date +%s)" -ge "${slot_deadline[$s]}" ]; then
      terminate_group "$pid" 50
      wait "$pid" 2>/dev/null || true
      remove_adir "$adir"
      echo 124 > "dist/$n.status"
      slot_n[$s]=""; slot_pid[$s]=""; slot_adir[$s]=""; slot_deadline[$s]=0
    elif ! kill -0 "$pid" 2>/dev/null; then
      rc=0; wait "$pid" || rc=$?
      terminate_group "$pid" 25
      remove_adir "$adir"
      echo "$rc" > "dist/$n.status"
      slot_n[$s]=""; slot_pid[$s]=""; slot_adir[$s]=""; slot_deadline[$s]=0
    fi
  done
  any=0
  if [ "$next" -lt "${#names[@]}" ]; then any=1; fi
  for ((s = 0; s < outer; s++)); do
    if [ -n "${slot_pid[$s]:-}" ]; then any=1; fi
  done
  if [ "$any" = 0 ]; then break; fi
  sleep 0.2
done
wait || true
for n in "$@"; do
  echo "== $n"
  cat "dist/$n.verify.log" 2>/dev/null || true
  rc="$(cat "dist/$n.status" 2>/dev/null || echo '?')"
  f="$(cat "dist/$n.fail" 2>/dev/null || echo '')"
  if [ "$rc" = 124 ]; then
    echo "FAILED: $n (timed out after ${ADAPTER_TIMEOUT}s)"; fail=1
    if [ -s "dist/$n.log" ]; then
      echo "--- last lines of parity ($n)"
      tail -n 20 "dist/$n.log"
    fi
  elif [ "$rc" != 0 ]; then
    echo "FAILED: $n (worker exited $rc)"; fail=1
  elif [ "$f" != 0 ]; then
    echo "FAILED: $n"; fail=1
  fi
done
if printf '%s
' "$@" | grep -qx blender; then
  echo "== blender cross"
  for cross in blender_live_cross:"blender live cross" blender_trajectory_cross:"blender trajectory cross"; do
    cname="${cross%%:*}"; clabel="${cross#*:}"
    crc=0
    run_cross "$cname" "$cname.py" || crc=$?
    if [ "$crc" = 124 ]; then
      fail=1; echo "$clabel FAILED (timed out after ${ADAPTER_TIMEOUT}s)"; tail -40 "dist/$cname.log" || true
    elif [ "$crc" != 0 ]; then
      fail=1; echo "$clabel FAILED"; tail -40 "dist/$cname.log" || true
    fi
    case "$cname" in
      blender_live_cross) grep -E '^[✔✖]' "dist/$cname.log" || true ;;
      *) grep -E '^[✖]|^Differences|^ - ' "dist/$cname.log" | head -40 || true ;;
    esac
  done
fi
if [ $# -gt 0 ] && [ "$1" != "no adapters changed" ]; then
  echo "== io"
  for n in "$@"; do
    if [ -f "dist/$n.io.log" ]; then cat "dist/$n.io.log"; fi
  done
fi
[ $fail = 0 ] && echo "ALL GREEN: ${*:-no adapters changed}" || { echo "FAILED"; exit 1; }
