#!/usr/bin/env bash
# db_gc_test.sh   proves the cache trim of blood/env.sh, on a folder of its own and never on the machine's cache.
#   - a store remembers its checkout (.checkout) and when it was last used (.used); how recently it was used is the
#     newest of .used, the folder and its direct entries, so a store being written is never taken for old;
#   - loading env.sh removes stores of checkouts that are gone, ones unused for longer than allowed, and the oldest
#     ones while the total passes the size allowed; both limits come from the environment;
#   - it never removes the store it belongs to, nor one a compiler is using, nor anything that is not a directory of
#     db/ with a numeric name; a bad limit, a path with spaces, a link or a cache reached in a funny way leave the
#     rest alone;
#   - stores without those files (the old ones) are dropped by the newest date inside them;
#   - it works in bash and zsh, costs under 0.2 s when there is nothing to remove, and leaves the shell as it found it.
# The stand-in compiler is a script named blood in a fake toolchain: it shows up in ps with --db DIR, as the real
# one does, so the test can tell a store in use from one at rest without running a real compile.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd -P)"   # blood/
box="$(cd "$(mktemp -d "${TMPDIR:-/tmp}/db-gc-test.XXXXXX")" && pwd -P)"
kids=()
cleanup() { for p in ${kids[@]+"${kids[@]}"}; do kill "$p" 2>/dev/null || true; done; rm -rf "$box"; }
trap cleanup EXIT
fail=0; ok() { echo "✔ $*"; }; bad() { echo "✖ $*"; fail=1; }
shells=(); for s in bash zsh; do command -v "$s" >/dev/null && shells+=("$s"); done
if [ ${#shells[@]} -eq 0 ]; then echo "neither bash nor zsh here"; exit 1; fi
case " ${shells[*]} " in *" zsh "*) ;; *) echo "note: no zsh here; the zsh halves of this test were skipped" ;; esac
# ago SECONDS: a timestamp that many seconds before now, in touch's format
ago() { local t=$(( $(date +%s) - $1 )); date -r "$t" +%Y%m%d%H%M.%S 2>/dev/null || date -d "@$t" +%Y%m%d%H%M.%S; }
# kbsize PATH: kilobytes PATH takes, as du counts them
kbsize() { local kb; kb="$(du -sk "$1" 2>/dev/null)"; printf '%s' "${kb%%[!0-9]*}"; }
# age PATH SECONDS: moves the date of PATH and of everything directly in it back by SECONDS
age() { local t; t="$(ago "$2")"; touch -t "$t" "$1"/* "$1"/.[!.]* 2>/dev/null || true; touch -t "$t" "$1"; }

# A checkout with the real env.sh and a fake toolchain, so nothing is downloaded and no real compiler runs.
mk_co() { # NAME -> prints the checkout path
  local co="$box/$1" t="$box/$1/cache/cli-anything-blood/toolchain/0.0.24"
  mkdir -p "$co/blood" "$t" "$co/cache/cli-anything-blood/pkgs" "$co/cache/cli-anything-blood/db" "$co/bin"
  printf '#!/bin/sh
exit 0
' > "$co/bin/uv"; printf '#!/bin/sh
exit 0
' > "$co/bin/ffmpeg"; chmod +x "$co/bin/uv" "$co/bin/ffmpeg"
  cp "$here/env.sh" "$co/blood/env.sh"; mkdir -p "$co/blood/tools"; cp "$here/tools/db_gc" "$co/blood/tools/db_gc"
  printf '#!/bin/sh\n[ -z "${FAKE_BLOOD_SLEEP:-}" ] || sleep "$FAKE_BLOOD_SLEEP"\necho "fake blood $*"\n' > "$t/blood"
  chmod +x "$t/blood"
  printf '%s' "$co"
}
# load CO SHELL [VAR=VALUE...]: sources CO's env.sh the way a user does, with a cache of its own; prints the store.
# Unless KEEP_STAMP=1, it clears the hourly stamp first so the trim runs on this load, as it would an hour later.
load() {
  local co="$1" sh="$2"; shift 2
  [ "${KEEP_STAMP:-0}" = 1 ] || rm -f "$co/cache/cli-anything-blood/.db_gc.stamp"
  ( cd "$co" && env XDG_CACHE_HOME="$co/cache" PATH="$co/bin:$PATH" BLOOD_CC=true "$@" "$sh" -c '. ./blood/env.sh && printf "%s" "$BLOOD_DB_DIR"' )
}
dbdir() { printf '%s/cache/cli-anything-blood/db' "$1"; }
# store CO NAME KB AGE_SECONDS [GONE]: a store named NAME with KB of data, last used AGE_SECONDS ago; GONE=1 names a
# checkout that does not exist. The folder, the files in it and .used are all put back in time.
store() {
  local d; d="$(dbdir "$1")/$2"; mkdir -p "$d"
  printf '%s\n' "$(( $(date +%s) - $4 ))" > "$d/.used"
  if [ "${5:-0}" = 1 ]; then printf '%s\n' "$1/no-such-checkout" > "$d/.checkout"; else printf '%s\n' "$1" > "$d/.checkout"; fi
  dd if=/dev/zero of="$d/data.bin" bs=1024 count="$3" 2>/dev/null
  age "$d" "$4"
  printf '%s' "$d"
}
exists() { [ -e "$1" ]; }
consts() { local d; for d in "$@"; do [ -z "$(ls -A "$d" | grep -E '^\.(gc|ps|checkout|used)\.' || true)" ]; done; }

# --- 1. Remembers checkout and last use; drops gone checkouts and ones past the limit; keeps the fresh ones.
for sh in "${shells[@]}"; do
  co="$(mk_co "one-$sh")"
  d_gone="$(store "$co" 111 8 60 1)"
  d_old="$(store "$co" 222 8 $(( 25 * 3600 )) 0)"
  d_fresh="$(store "$co" 333 8 60 0)"
  own="$(load "$co" "$sh")"
  [ "$(cat "$own/.checkout" 2>/dev/null)" = "$(cd "$co/blood" && pwd -P)" ] && case "$(cat "$own/.used" 2>/dev/null)" in ''|*[!0-9]*) false ;; *) true ;; esac \
    && ok "$sh: a store remembers its checkout and when it was last used" || bad "$sh: the store has no .checkout or no .used"
  exists "$d_gone" && bad "$sh: kept the store of a checkout that is gone" || ok "$sh: dropped the store of a checkout that is gone"
  exists "$d_old" && bad "$sh: kept a store unused for 25 hours" || ok "$sh: dropped a store unused for 25 hours"
  exists "$d_fresh" && ok "$sh: kept a store used recently" || bad "$sh: dropped a store used recently"
  exists "$own" && ok "$sh: kept its own store" || bad "$sh: removed its own store"
  consts "$own" && ok "$sh: leaves no temporary file behind" || bad "$sh: left a temp file in the store"
  # The age limit comes from the environment.
  d_three="$(store "$co" 555 4 $(( 3 * 3600 )) 0)"
  load "$co" "$sh" BLOOD_DB_TTL_H=4 >/dev/null
  exists "$d_three" && ok "$sh: BLOOD_DB_TTL_H=4 keeps a 3-hour-old store" || bad "$sh: dropped a store newer than BLOOD_DB_TTL_H"
  load "$co" "$sh" BLOOD_DB_TTL_H=1 >/dev/null
  exists "$d_three" && bad "$sh: BLOOD_DB_TTL_H=1 kept a 3-hour-old store" || ok "$sh: BLOOD_DB_TTL_H=1 drops it"
  exists "$own" || bad "$sh: removed its own store after another load"
  # A store whose folder is old but has an entry written a minute ago is in use, not old: this is what the compiler
  # does to a store from before this change, and to one used by a shell that loaded env.sh days ago.
  d_busy="$(store "$co" 556 8 $(( 30 * 3600 )) 0)"
  touch -t "$(ago 60)" "$d_busy/data.bin"; touch -t "$(ago $(( 30 * 3600 )))" "$d_busy"
  load "$co" "$sh" >/dev/null
  exists "$d_busy" && ok "$sh: kept a store with a 30-hour folder and a fresh entry inside" || bad "$sh: dropped a store being written"
  # Same with a store that has no metadata at all (one from before this change).
  d_pre="$(store "$co" 557 8 $(( 30 * 3600 )) 0)"; rm -f "$d_pre/.used" "$d_pre/.checkout"
  touch -t "$(ago 60)" "$d_pre/data.bin"; touch -t "$(ago $(( 30 * 3600 )))" "$d_pre"
  load "$co" "$sh" >/dev/null
  exists "$d_pre" && ok "$sh: kept an old store with fresh contents" || bad "$sh: dropped a store being written that has no metadata"
  # And a store whose .used says old but whose contents were written now is kept too.
  d_stale="$(store "$co" 558 8 $(( 30 * 3600 )) 0)"
  touch -t "$(ago 60)" "$d_stale/data.bin"
  load "$co" "$sh" >/dev/null
  exists "$d_stale" && ok "$sh: kept a store whose .used is old but whose contents are fresh" || bad "$sh: dropped a store with stale .used and fresh contents"
  # A .used in the future (a clock that ran ahead) neither saves an old store forever nor is written back.
  d_fut="$(store "$co" 559 8 0 0)"
  printf '%s\n' "$(( $(date +%s) + 100 * 86400 ))" > "$d_fut/.used"
  age "$d_fut" $(( 30 * 3600 ))
  load "$co" "$sh" >/dev/null
  exists "$d_fut" && bad "$sh: kept a store whose .used is 100 days ahead" || ok "$sh: a future .used is not taken as last use"
  u="$(cat "$own/.used" 2>/dev/null)"; case "$u" in ''|*[!0-9]*) bad "$sh: own .used is not a number" ;; *) [ "$u" -le "$(( $(date +%s) + 60 ))" ] && ok "$sh: own .used is the clock, not ahead of it" || bad "$sh: own .used is ahead of the clock" ;; esac
done

# --- 2. Total passes the limit: the oldest go until it fits; never the one that is ours.
for sh in "${shells[@]}"; do
  co="$(mk_co "two-$sh")"; db="$(dbdir "$co")"; mkdir -p "$db"
  own="$(load "$co" "$sh")"
  dd if=/dev/zero of="$own/data.bin" bs=1024 count=600 2>/dev/null; printf '%s\n' "$(date +%s)" > "$own/.used"
  d1="$(store "$co" 10 600 50 0)"
  d2="$(store "$co" 20 600 40 0)"
  d3="$(store "$co" 30 600 30 0)"
  d4="$(store "$co" 40 600 20 0)"
  onekb="$(kbsize "$d4")"; ownkb="$(kbsize "$own")"
  want_kb=$(( ownkb + 2 * onekb + onekb / 2 ))
  gb="$(awk -v k="$want_kb" 'BEGIN { printf "%.6f", k / 1048576 }')"
  limit_kb="$(awk -v g="$gb" 'BEGIN { printf "%d", g * 1048576 }')"
  load "$co" "$sh" BLOOD_DB_TTL_H=100 BLOOD_DB_MAX_GB="$gb" >/dev/null
  exists "$own" && ok "$sh: the size limit never drops its own store" || bad "$sh: the size limit dropped its own store"
  exists "$d1" && bad "$sh: kept the oldest store while over the limit" || ok "$sh: dropped the oldest store"
  exists "$d2" && bad "$sh: kept the second oldest store while over the limit" || ok "$sh: dropped the second oldest store"
  exists "$d3" && exists "$d4" && ok "$sh: kept the newer stores, trimming stopped as soon as it fit" || bad "$sh: dropped a newer store it had room for"
  total="$(kbsize "$db")"
  [ "$total" -le "$limit_kb" ] && ok "$sh: the total is now under BLOOD_DB_MAX_GB (${total} KB <= ${limit_kb} KB)" || bad "$sh: total ${total} KB is still over ${limit_kb} KB"
  d5="$(store "$co" 50 4 $(( 48 * 3600 )) 0)"
  load "$co" "$sh" BLOOD_DB_TTL_H=100 BLOOD_DB_MAX_GB=100 >/dev/null
  exists "$d5" && ok "$sh: generous limits keep an old store" || bad "$sh: removed a store under generous limits"
done

# --- 3. Never removes a store in use, even when it is old and the total is over the limit.
for sh in "${shells[@]}"; do
  co="$(mk_co "three-$sh")"; db="$(dbdir "$co")"; mkdir -p "$db"
  own="$(load "$co" "$sh")"
  d_busy="$(store "$co" 60 900 $(( 48 * 3600 )) 0)"
  d_free="$(store "$co" 61 900 $(( 48 * 3600 )) 0)"
  d_gone="$(store "$co" 62 900 60 1)"
  FAKE_BLOOD_SLEEP=60 "$co/cache/cli-anything-blood/toolchain/0.0.24/blood" --db "$d_busy" build >/dev/null 2>&1 &
  busy=$!; kids+=("$busy")
  sleep 0.4
  load "$co" "$sh" BLOOD_DB_TTL_H=1 BLOOD_DB_MAX_GB=1 >/dev/null
  exists "$d_busy" && ok "$sh: kept the store a running compiler holds" || bad "$sh: removed the store a running compiler holds"
  exists "$d_free" && bad "$sh: kept an old store while over the limit" || ok "$sh: dropped the old store nobody holds"
  exists "$d_gone" && bad "$sh: kept the gone checkout's store" || ok "$sh: dropped the gone checkout's store"
  kill "$busy" 2>/dev/null || true; wait "$busy" 2>/dev/null || true
  load "$co" "$sh" BLOOD_DB_TTL_H=1 BLOOD_DB_MAX_GB=1 >/dev/null
  exists "$d_busy" && bad "$sh: kept a store after the compiler let go of it" || ok "$sh: dropped it once no compiler holds it"
  # The same store named in the process list with a // is still that store.
  d_two="$(store "$co" 63 900 $(( 48 * 3600 )) 0)"
  FAKE_BLOOD_SLEEP=60 "$co/cache/cli-anything-blood/toolchain/0.0.24/blood" --db "$db//63" build >/dev/null 2>&1 &
  busy=$!; kids+=("$busy")
  sleep 0.4
  load "$co" "$sh" BLOOD_DB_TTL_H=1 BLOOD_DB_MAX_GB=1 >/dev/null
  exists "$d_two" && ok "$sh: a store named with // in the process list is still in use" || bad "$sh: a store named with // in the process list was removed"
  kill "$busy" 2>/dev/null || true; wait "$busy" 2>/dev/null || true
  # And named through a link.
  d_ln="$(store "$co" 64 900 $(( 48 * 3600 )) 0)"
  if ln -s "$db" "$box/db-link-$sh" 2>/dev/null; then
    FAKE_BLOOD_SLEEP=60 "$co/cache/cli-anything-blood/toolchain/0.0.24/blood" --db "$box/db-link-$sh/64" build >/dev/null 2>&1 &
    busy=$!; kids+=("$busy")
    sleep 0.4
    load "$co" "$sh" BLOOD_DB_TTL_H=1 BLOOD_DB_MAX_GB=1 >/dev/null
    exists "$d_ln" && ok "$sh: a store named through a link in the process list is still in use" || bad "$sh: a store named through a link in the process list was removed"
    kill "$busy" 2>/dev/null || true; wait "$busy" 2>/dev/null || true
  fi
done

# --- 4. Several shells loading at once: all succeed, keep their own store, and leave no temp file.
for sh in "${shells[@]}"; do
  co="$(mk_co "four-$sh")"; mkdir -p "$(dbdir "$co")"
  pids=(); i=0
  while [ $i -lt 6 ]; do
    ( load "$co" "$sh" BLOOD_DB_TTL_H=0 BLOOD_DB_MAX_GB=0 > "$box/par.$i" 2>&1 ) &
    pids+=($!); i=$(( i + 1 ))
  done
  worst=0; for p in "${pids[@]}"; do wait "$p" || worst=1; done
  [ "$worst" = 0 ] && ok "$sh: six loads at once all succeed" || bad "$sh: a load failed with six at once"
  n=0; for f in "$box"/par.*; do [ -s "$f" ] && n=$(( n + 1 )); done
  [ "$n" = 6 ] && ok "$sh: all six loads got a store" || bad "$sh: only $n of 6 loads got a store"
  rm -f "$box"/par.*
  own="$(load "$co" "$sh")"
  exists "$own" && ok "$sh: the store survived the concurrent loads" || bad "$sh: the store did not survive concurrent loads"
  consts "$own" && ok "$sh: concurrent loads left no temp file" || bad "$sh: concurrent loads left a temp file"
done

# --- 5. Only direct folders of db/ with a numeric name are candidates; odd limits, a path with spaces, a link and a
# cache reached in a funny way leave everything else alone.
for sh in "${shells[@]}"; do
  co="$(mk_co "five-$sh")"; db="$(dbdir "$co")"; mkdir -p "$db"
  own="$(load "$co" "$sh")"
  mkdir -p "$db/not-a-number" "$db/12a" "$db/-1" "$box/target"
  printf 'x' > "$db/12345"; printf 'keep\n' > "$db/not-a-number/inside"; printf 'keep\n' > "$box/target/precious"
  ln -s "$box/target" "$db/99"
  age "$db/not-a-number" $(( 48 * 3600 )); age "$db/12a" $(( 48 * 3600 )); age "$db/-1" $(( 48 * 3600 ))
  touch -t "$(ago $(( 48 * 3600 )))" "$db/12345"
  d_old="$(store "$co" 70 8 $(( 48 * 3600 )) 0)"
  for limit in "" "abc" "0" "-1" "1.5" " 4 " "1e9" "99999999999999999999"; do
    load "$co" "$sh" BLOOD_DB_TTL_H="$limit" BLOOD_DB_MAX_GB="$limit" >/dev/null || bad "$sh: a load failed with limit '$limit'"
  done
  # A cache reached with a trailing slash, or through a link, is the same cache and still trims.
  co1="$(mk_co "five-slash-$sh")"; d_slash="$(store "$co1" 71 8 $(( 48 * 3600 )) 0)"
  rm -f "$co1/cache/cli-anything-blood/.db_gc.stamp"
  own1="$( ( cd "$co1" && env XDG_CACHE_HOME="$co1/cache/" PATH="$co1/bin:$PATH" BLOOD_CC=true "$sh" -c '. ./blood/env.sh && printf "%s" "$BLOOD_DB_DIR"' ) )"
  case "$own1" in *"//"*) bad "$sh: XDG_CACHE_HOME with a trailing slash left a // in the store path: $own1" ;; *) ok "$sh: a trailing slash in XDG_CACHE_HOME gives a clean store path" ;; esac
  exists "$d_slash" && bad "$sh: a trailing slash kept an old store" || ok "$sh: a trailing slash still trims"
  co3="$(mk_co "five-link-$sh")"; d_l="$(store "$co3" 72 8 $(( 48 * 3600 )) 0)"
  ln -s "$co3/cache" "$box/cache-link-$sh"
  rm -f "$co3/cache/cli-anything-blood/.db_gc.stamp"
  own3="$( ( cd "$co3" && env XDG_CACHE_HOME="$box/cache-link-$sh" PATH="$co3/bin:$PATH" BLOOD_CC=true "$sh" -c '. ./blood/env.sh && printf "%s" "$BLOOD_DB_DIR"' ) )"
  case "$own3" in *"cache-link"*) bad "$sh: a cache reached through a link left the link in the store path: $own3" ;; *) ok "$sh: a cache reached through a link gives a store under the real path" ;; esac
  exists "$d_l" && bad "$sh: a linked cache kept an old store" || ok "$sh: a linked cache still trims"
  # A checkout under a path with spaces: it loads, writes its own store and trims its own db.
  co2="$(mk_co "two words/co")"; db2="$(dbdir "$co2")"; mkdir -p "$db2/80" "$db2/81"
  printf '%s\n' "$co2/no-such" > "$db2/80/.checkout"; printf '%s\n' "$co2/no-such" > "$db2/81/.checkout"
  dd if=/dev/zero of="$db2/81/big.bin" bs=1024 count=64 2>/dev/null
  age "$db2/80" 60; age "$db2/81" 60
  rm -f "$co2/cache/cli-anything-blood/.db_gc.stamp"
  own2="$( ( cd "$co2" && env XDG_CACHE_HOME="$co2/cache" PATH="$co2/bin:$PATH" BLOOD_CC=true "$sh" -c '. ./blood/env.sh && printf "%s" "$BLOOD_DB_DIR"' ) )"
  case "$own2" in *"two words"*) ok "$sh: a checkout under a path with spaces loads and writes its store" ;; *) bad "$sh: a path with spaces gave '$own2'" ;; esac
  if exists "$db2/80" || exists "$db2/81"; then bad "$sh: kept an old store of a checkout with spaces in its path"; else ok "$sh: dropped old stores of a checkout with spaces in its path"; fi
  exists "$box/target/precious" && [ -L "$db/99" ] && ok "$sh: a link in db/ is not followed and its target stays" || bad "$sh: a link in db/ took its target or went itself"
  exists "$db/12345" && exists "$db/not-a-number/inside" && [ -d "$db/12a" ] && [ -d "$db/-1" ] \
    && ok "$sh: a file and non-numeric names in db/ stay" || bad "$sh: removed something that is not a numeric folder"
  exists "$own" && exists "$db/not-a-number" && [ -d "$db/-1" ] && ok "$sh: its own store and odd-named folders survived the odd limits" || bad "$sh: the odd limits took its own store or an odd-named folder"
  exists "$d_old" && bad "$sh: a 48-hour-old store stayed under the odd limits" || ok "$sh: the 48-hour-old store went; only the odd ones stayed"
  [ -d "$db" ] && ok "$sh: db/ itself stays" || bad "$sh: db/ went away"
done

# --- 6. Stores from before this change (no .checkout, no .used) are judged by the newest date inside their folder.
for sh in "${shells[@]}"; do
  co="$(mk_co "six-$sh")"; db="$(dbdir "$co")"; mkdir -p "$db"
  own="$(load "$co" "$sh")"
  d_old="$(store "$co" 90 8 0 0)"; rm -f "$d_old/.used" "$d_old/.checkout"; age "$d_old" $(( 48 * 3600 ))
  d_new="$(store "$co" 91 8 0 0)"; rm -f "$d_new/.used" "$d_new/.checkout"; age "$d_new" 60
  printf '%s\n' "$(cd "$co/blood" && pwd -P)" > "$own/.checkout"; printf '%s\n' "$(date +%s)" > "$own/.used"
  load "$co" "$sh" BLOOD_DB_TTL_H=24 >/dev/null
  exists "$d_old" && bad "$sh: kept an old store with no metadata" || ok "$sh: dropped an old store with no metadata by the newest date inside it"
  exists "$d_new" && ok "$sh: kept a recent store with no metadata" || bad "$sh: dropped a recent store with no metadata"
done

# --- 7. The shell is left as it was found: the user's functions and variables live, and nothing of ours stays.
cat > "$box/userfn.sh" <<'EOF'
_mtime() { echo mine; }
_digits() { echo mine too; }
todo="buy milk"; state=s; total=1; remaining=2; cands=c; n=3; sizes=4; line=l; name=nm; kb=5; used=u; age=6; gone=7
p=pp; d=dd; ttl=8; maxkb=9; now=10; sortd=so; recs=r; sorted=st; tf=tfff; pf=pfff; own=oo; ownname=on; db=dbx
here=h; cache=ca; tool=to; host=ho; sum=su; uvhost=uv; uvsum=us; c=co; m=mm; ok=o; t=t2
. "$1" >/dev/null 2>&1
echo "$(_mtime) $(_digits)"
echo "$todo|$state|$total|$remaining|$cands|$n|$sizes|$line|$name|$kb|$used|$age|$gone|$p|$d|$ttl|$maxkb|$now|$sortd|$recs|$sorted|$tf|$pf|$own|$ownname|$db|$here|$cache|$tool|$host|$sum|$uvhost|$uvsum|$c|$m|$ok|$t"
EOF
want="buy milk|s|1|2|c|3|4|l|nm|5|u|6|7|pp|dd|8|9|10|so|r|st|tfff|pfff|oo|on|dbx|h|ca|to|ho|su|uv|us|co|mm|o|t2"
cat > "$box/leftover.sh" <<'EOF'
. "$1" >/dev/null 2>&1
if [ -n "$ZSH_VERSION" ]; then print -l ${(k)functions}; else declare -F | sed 's/^declare -f //; s/^ *//'; fi | grep "_blood_env" | grep -v '^_blood_env_gc$' | grep -v '^_blood_env_drop$' | grep -v '^_blood_env_in_use$'
EOF
cat > "$box/newvars.sh" <<'EOF'
set > "$2"
. "$1" >/dev/null 2>&1
set > "$3"
EOF
for sh in "${shells[@]}"; do
  co="$(mk_co "seven-$sh")"
  got="$( cd "$co" && env XDG_CACHE_HOME="$co/cache" PATH="$co/bin:$PATH" BLOOD_CC=true "$sh" "$box/userfn.sh" "$co/blood/env.sh" 2>/dev/null || true )"
  f1="$(printf '%s\n' "$got" | sed -n 1p)"; vars="$(printf '%s\n' "$got" | sed -n 2p)"
  case "$f1" in "mine mine too") ok "$sh: a user function called _mtime or _digits survives loading env.sh" ;; *) bad "$sh: env.sh removed or broke a user function ('$f1')" ;; esac
  [ "$vars" = "$want" ] && ok "$sh: env.sh does not change the user's variables (todo, state, ...)" || bad "$sh: env.sh changed a user variable: $vars"
  left="$( cd "$co" && env XDG_CACHE_HOME="$co/cache" PATH="$co/bin:$PATH" BLOOD_CC=true "$sh" "$box/leftover.sh" "$co/blood/env.sh" 2>/dev/null || true )"
  [ -z "$left" ] && ok "$sh: no _blood_env function is left behind" || bad "$sh: left behind: $left"
  # Whatever name env.sh adds to the shell has to be one of its own.
  ( cd "$co" && env XDG_CACHE_HOME="$co/cache" PATH="$co/bin:$PATH" BLOOD_CC=true "$sh" "$box/newvars.sh" "$co/blood/env.sh" "$box/set.before.$sh" "$box/set.after.$sh" ) >/dev/null 2>&1 || true
  added="$(comm -13 <(sed 's/=.*//' "$box/set.before.$sh" | sort -u) <(sed 's/=.*//' "$box/set.after.$sh" | sort -u) 2>/dev/null | grep -vE '^(BLOOD|BLOOD_TOOLCHAIN|BLOOD_PKG_CACHE|BLOOD_DB_DIR|PATH|PWD|OLDPWD|_|SHLVL|LINES|COLUMNS|RANDOM|SECONDS|LINENO|EPOCHSECONDS|EPOCHREALTIME|PIPESTATUS|status|pipestatus)$' || true)"
  [ -z "$added" ] && ok "$sh: loading env.sh adds no stray variable to the shell" || bad "$sh: env.sh left variables behind: $(printf '%s' "$added" | tr '\n' ' ')"
done

# --- 10. db/ reached through a link is not ours to clean: nothing in its target goes, not even a .trash leftover.
for sh in "${shells[@]}"; do
  co="$(mk_co "ten-$sh")"; db="$(dbdir "$co")"; target="$box/target-db-$sh"
  rm -rf "$db"; mkdir -p "$target/222" "$target/.trash.999999.1700000000/in"
  printf 'x' > "$target/.trash.999999.1700000000/in/f"; printf 'keep\n' > "$target/222/x"
  touch -t "$(ago $(( 48 * 3600 )))" "$target/222" "$target/222"/* "$target/.trash.999999.1700000000" 2>/dev/null || true
  ln -s "$target" "$db"
  out="$(load "$co" "$sh" 2>/dev/null || true)"
  case "$out" in */db/[0-9]*) [ -d "$out" ] && ok "$sh: a linked db/ still gives a store path" || bad "$sh: a linked db/ gave a path that is not there: $out" ;; *) bad "$sh: a linked db/ gave '$out'" ;; esac
  [ -d "$target/.trash.999999.1700000000" ] && ok "$sh: a linked db/ leaves the .trash of its target alone" || bad "$sh: a linked db/ removed a .trash from its target"
  exists "$target/222" && ok "$sh: a linked db/ leaves the stores of its target alone" || bad "$sh: a linked db/ removed a store from its target"
  rm -f "$db"
done

# --- 11. A date that cannot be read or is not believable: the store stays. When in doubt, keep.
for sh in "${shells[@]}"; do
  co="$(mk_co "eleven-$sh")"
  load "$co" "$sh" >/dev/null
  # A store with no .used and a folder dated 1970.
  d_1970="$(store "$co" 301 8 0 0)"; rm -f "$d_1970/.used" "$d_1970/.checkout"
  touch -t 197001020000 "$d_1970" "$d_1970"/* "$d_1970"/.[!.]* 2>/dev/null || true
  # A store whose .used is 0 and whose folder is also old (1970).
  d_zero="$(store "$co" 302 8 0 0)"; printf '0\n' > "$d_zero/.used"
  touch -t 197001020000 "$d_zero" "$d_zero"/* "$d_zero"/.[!.]* 2>/dev/null || true
  # A store whose .used is garbage and whose folder is old.
  d_junk="$(store "$co" 303 8 0 0)"; printf 'yesterday\n' > "$d_junk/.used"
  touch -t 197001020000 "$d_junk" "$d_junk"/* "$d_junk"/.[!.]* 2>/dev/null || true
  load "$co" "$sh" BLOOD_DB_TTL_H=1 BLOOD_DB_MAX_GB=1 >/dev/null
  exists "$d_1970" && ok "$sh: a store dated 1970 is kept" || bad "$sh: removed a store whose folder says 1970"
  exists "$d_zero" && ok "$sh: a store whose .used is 0 is kept" || bad "$sh: removed a store with .used 0"
  exists "$d_junk" && ok "$sh: a store whose .used is garbage is kept" || bad "$sh: removed a store whose .used is garbage"
done

# --- 8. Cost: under 0.2 s when there is nothing to remove, in both shells.
now_ms() { date +%s%N 2>/dev/null || python3 -c 'import time; print(int(time.time()*1000*1000))' ; }
for sh in "${shells[@]}"; do
  co="$(mk_co "nine-$sh")"; own="$(load "$co" "$sh")"
  printf '%s\n' "$(cd "$co/blood" && pwd -P)" > "$own/.checkout"; printf '%s\n' "$(date +%s)" > "$own/.used"
  worst=0
  for i in 1 2 3 4 5; do
    t0="$(now_ms)"; ( cd "$co" && env XDG_CACHE_HOME="$co/cache" PATH="$co/bin:$PATH" BLOOD_CC=true "$sh" -c '. ./blood/env.sh' ); t1="$(now_ms)"
    ms=$(( (t1 - t0) / 1000000 )); [ "$ms" -gt "$worst" ] && worst=$ms
  done
  [ "$worst" -lt 200 ] && ok "$sh: nothing to remove took ${worst} ms at worst (under 200)" || bad "$sh: a load took ${worst} ms with nothing to remove"
  d_drop="$(store "$co" 92 8 $(( 48 * 3600 )) 0)"
  t0="$(now_ms)"; load "$co" "$sh" BLOOD_DB_TTL_H=24 >/dev/null; t1="$(now_ms)"; ms=$(( (t1 - t0) / 1000000 ))
  exists "$d_drop" && bad "$sh: kept a store it should drop" || ok "$sh: one store to drop took ${ms} ms"
  [ -z "$(ls -A "$(dbdir "$co")" | grep -E '^\.trash\.' || true)" ] && ok "$sh: leaves no .trash behind" || bad "$sh: left a .trash folder behind"
  consts "$own" && ok "$sh: leaves no temp file in its own store" || bad "$sh: left a temp file in its own store"
done

# --- 9. A trim cut short leaves a .trash folder; the next load removes it once the shell that made it is gone.
co="$(mk_co "ten")"; db="$(dbdir "$co")"; load "$co" bash >/dev/null
mkdir -p "$db/.trash.999999.1700000000/inside"; printf 'x' > "$db/.trash.999999.1700000000/inside/f"
load "$co" bash BLOOD_DB_TTL_H=24 >/dev/null
exists "$db/.trash.999999.1700000000" && bad "kept a leftover .trash of a shell that is gone" || ok "removed a leftover .trash of a shell that is gone"
mkdir -p "$db/.trash.$$.1700000000"
load "$co" bash BLOOD_DB_TTL_H=24 >/dev/null
exists "$db/.trash.$$.1700000000" && ok "kept a .trash whose shell is still alive" || bad "removed a .trash whose shell is still alive"
rm -rf "$db/.trash.$$.1700000000"
# Something in db/ that is not a store but looks like a .trash of nothing is left alone.
mkdir -p "$db/.trash.notpid.123"
load "$co" bash BLOOD_DB_TTL_H=24 >/dev/null
exists "$db/.trash.notpid.123" && ok "a .trash with a non-numeric owner stays" || bad "removed a .trash whose owner name is not a number"

if [ ${#shells[@]} -eq 2 ]; then with="bash and zsh"; else with="${shells[*]} only"; fi
[ $fail = 0 ] && echo "✔ the cache trim keeps the space bounded, never cuts a build and works in $with" || exit 1
