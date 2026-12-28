# source blood/env.sh  — the pinned Blood compiler, downloaded and checked once per machine, and its caches.
# Works in bash and zsh, on macOS arm64 and Linux x86-64/arm64. Brings uv too when it's missing. What it can't bring, Clang 16+
# and ffmpeg (only for openscreen, wavetone, quietshrink and the like), it asks for: see .rstack/machine-setup.sh.
_ver=0.0.24; _uv=0.12.1
# One compiler store per checkout, in ~/.cache/cli-anything-blood/db/<number>. Each store remembers the checkout it
# belongs to (.checkout) and when it was last used (.used, seconds since the epoch), and how recently it was used is the
# newest of .used, the store folder and what is directly inside it (k2-cache, k2-objects and the like, which the
# compiler keeps writing while it works). Sourcing this file trims them: see _blood_env_gc. BLOOD_DB_TTL_H (hours,
# default 24) and BLOOD_DB_MAX_GB (gigabytes, default 4; decimals allowed) set the two limits. The limits compare
# wall-clock times: a clock that jumps forward by more than the limit makes fresh stores look old, and one that jumps
# back keeps them; the next load with a right clock puts .used back in place.
_blood_env_newest() { # NOW PATH...: the newest mtime among the paths that looks like a real date, or nothing when none does
  local now="$1" p out t m=""
  shift
  case "${ZSH_VERSION:-}" in ?*) setopt local_options null_glob ;; esac
  local -a ok; ok=()
  for p in "$@"; do
    # A wildcard that found nothing stays written as it is in bash; such a path is not there and is skipped here.
    [ -e "$p" ] || [ -L "$p" ] || continue
    ok+=("$p")
  done
  [ "${#ok[@]}" -gt 0 ] || return 0
  if [ "${_blood_env_stat:-c}" = c ]; then out="$(stat -c %Y "${ok[@]}" 2>/dev/null)"; else out="$(stat -f %m "${ok[@]}" 2>/dev/null)"; fi
  for t in $(printf '%s\n' "$out"); do
    case "$t" in ''|*[!0-9]*) continue ;; esac
    # Not a date we can trust: before 2001 (a zero, a 1970, the numbers of a disk) or ahead of the clock.
    [ "$t" -ge 1000000000 ] || continue
    [ "$t" -le $(( now + 3600 )) ] || continue
    if [ -z "$m" ] || [ "$t" -gt "$m" ]; then m="$t"; fi
  done
  printf '%s' "$m"
}
_blood_env_last_use() { # STORE NOW: the newest time of use in seconds that looks real, or nothing when none does
  local u="" t
  case "${ZSH_VERSION:-}" in ?*) setopt local_options null_glob ;; esac
  if [ -f "$1/.used" ]; then IFS= read -r u < "$1/.used" 2>/dev/null || u=""; fi
  case "$u" in ''|*[!0-9]*) u="" ;; esac
  # Before 2001 or more than an hour ahead of the clock: not a use we can trust.
  if [ -n "$u" ]; then { [ "$u" -ge 1000000000 ] && [ "$u" -le $(( $2 + 3600 )) ]; } || u=""; fi
  t="$(_blood_env_newest "$2" "$1" "$1"/* "$1"/.[!.]* "$1"/..?*)"
  if [ -n "$t" ] && { [ -z "$u" ] || [ "$t" -gt "$u" ]; }; then u="$t"; fi
  printf '%s' "$u"
}
_blood_env_digits() { # STRING DIGITS MAX: a whole number of at most DIGITS digits, clamped to MAX; fails when STRING is not one
  local v; v="$(printf '%s' "$1" | sed 's/^0*//')"
  case "$v" in '') echo 0; return 0 ;; *[!0-9]*) return 1 ;; esac
  [ "${#v}" -le "$2" ] || v="$3"
  printf '%s' "$v"
}
_blood_env_gb_kb() { # GIGABYTES: whole kilobytes; fails unless it is a plain number, decimals allowed
  case "$1" in ''|*[!0-9.]*|*.*.*|.*|*.) return 1 ;; esac
  case "$1" in *[0-9]*) ;; *) return 1 ;; esac
  [ "${#1}" -le 12 ] || return 1
  awk -v g="$1" 'BEGIN { printf "%.0f", g * 1048576 }' 2>/dev/null
}
_blood_env_gc() { # DB OWN: removes the stores we can spare and nothing else. Quiet, and it never fails.
  local db="$1" own="$2" ownname="${2##*/}" ttl maxkb now sortd recs sorted tf pf d name kb used age gone p
  local state total remaining todo cands n sizes line _blood_env_stat
  # A glob that matches nothing stays as-is instead of stopping the shell (zsh does that by default).
  case "${ZSH_VERSION:-}" in ?*) setopt local_options null_glob ;; esac
  # One probe for the whole load: GNU stat takes -c, BSD stat takes -f.
  if stat -c %Y . >/dev/null 2>&1; then _blood_env_stat=c; else _blood_env_stat=m; fi
  # db/ a link: the stores in its target are not ours to touch, and neither are their leftovers.
  [ -d "$db" ] && [ ! -L "$db" ] || return 0
  ttl="$(_blood_env_digits "${BLOOD_DB_TTL_H:-24}" 6 999999)" || ttl=24
  maxkb="$(_blood_env_gb_kb "${BLOOD_DB_MAX_GB:-4}")" || maxkb=$(( 4 * 1048576 ))
  case "$maxkb" in ''|*[!0-9]*) return 0 ;; esac
  now="$(date +%s 2>/dev/null)"; case "$now" in ''|*[!0-9]*) return 0 ;; esac
  # Leftovers of a trim that was cut short: a store renamed out of the way by a shell that is gone.
  for d in "$db"/.trash.*; do
    [ -d "$d" ] && [ ! -L "$d" ] || continue
    name="${d##*/}"; p="${name#.trash.}"; p="${p%%.*}"
    case "$p" in ''|*[!0-9]*) continue ;; esac
    kill -0 "$p" 2>/dev/null && continue
    rm -rf "$d" 2>/dev/null
  done
  sortd="$(find "$db" -mindepth 1 -maxdepth 1 -type d -print 2>/dev/null)"
  # Nothing but our own store: nothing to weigh or remove.
  case "$sortd" in ''|"$db/$ownname") return 0 ;; esac
  # Candidates: direct folders of db/ with a numeric name and not a link. find prints only real folders, and the
  # name is checked again here, so any other name, a link or anything outside db/ is left alone. The names that
  # pass are digits, so building the paths back from db/ is safe even when db/ has spaces.
  cands=""; n=0
  while IFS= read -r d; do
    case "${d##*/}" in ''|*[!0-9]*) continue ;; esac
    [ -L "$d" ] && continue
    cands="$cands$d
"
    n=$(( n + 1 ))
  done <<EOF
$sortd
EOF
  [ "$n" -gt 0 ] || return 0
  # Weigh them all with one du: it is the only slow part, and it prints "<KB><tab><path>". The positional
  # parameters of this function hold the list; db and own are already saved in local variables.
  set --
  while IFS= read -r d; do [ -n "$d" ] && set -- "$@" "$d"; done <<EOF
$cands
EOF
  sizes="$(du -sk "$@" 2>/dev/null)"
  recs=""; total=0
  while IFS= read -r line; do
    kb="${line%%	*}"; d="${line#*	}"
    name="${d##*/}"
    case "$name" in ''|*[!0-9]*) continue ;; esac
    kb="${kb%%[!0-9]*}"; [ -n "$kb" ] || kb=0
    total=$(( total + kb ))
    used="$(_blood_env_last_use "$d" "$now")"
    gone=0
    if [ -f "$d/.checkout" ]; then
      p=""; IFS= read -r p < "$d/.checkout" 2>/dev/null || p=""
      [ -n "$p" ] && [ ! -e "$p" ] && gone=1
    fi
    state=keep; age=0
    [ "$name" = "$ownname" ] && state=own
    if [ -z "$used" ]; then
      # No date we can believe: hold it. When in doubt, a store stays.
      [ "$state" = keep ] && state=hold
    else
      age=$(( now - used )); [ "$age" -lt 0 ] && age=0
      if [ "$state" = keep ]; then
        if [ "$gone" = 1 ] || [ "$age" -gt $(( ttl * 3600 )) ]; then state=drop; fi
      fi
    fi
    recs="$recs$age $kb $state $d
"
  done <<< "$sizes"
  [ -n "$recs" ] || return 0
  sorted="$(printf '%s' "$recs" | sort -rn -k1,1 2>/dev/null)" || sorted="$recs"
  tf="$(mktemp "$own/.gc.XXXXXX" 2>/dev/null)" || return 0
  printf '%s\n' "$sorted" > "$tf" 2>/dev/null || { rm -f "$tf" 2>/dev/null; return 0; }
  todo=0; remaining=$total
  while read -r age kb state p; do
    case "$state" in drop) todo=$(( todo + 1 )); remaining=$(( remaining - kb )) ;; esac
  done < "$tf"
  if [ "$todo" -eq 0 ] && [ "$remaining" -le "$maxkb" ]; then rm -f "$tf" 2>/dev/null; return 0; fi
  # Is a store in use? A running compiler names its store in its arguments (--db DIR), so we look at the process
  # list. Without one we cannot tell and remove nothing. The list is read again right before each store goes,
  # because a build may start in between.
  pf="$(mktemp "$own/.ps.XXXXXX" 2>/dev/null)" || { rm -f "$tf" 2>/dev/null; return 0; }
  ps -A -ww -o args= > "$pf" 2>/dev/null
  if [ ! -s "$pf" ]; then rm -f "$tf" "$pf" 2>/dev/null; return 0; fi
  _blood_env_in_use() { # STORE PF: 0 when a process names STORE as its --db, however the path is written
    local p="$1" f="$2" line a rest c d
    while IFS= read -r line; do
      case "$line" in *--db*) ;; *) continue ;; esac
      a="${line#*--db}"; a="${a#=}"; a="${a# }"; rest="$a"
      # The path may arrive as it was typed (with // or a link) and with more options after it, so try the whole
      # rest and every prefix that ends before a space.
      while :; do
        c="$rest"
        case "$c" in \"*\") c="${c#\"}"; c="${c%\"}";; esac
        [ "$c" = "$p" ] && return 0
        d="$(cd -P "$c" 2>/dev/null && pwd -P)" && [ "$d" = "$p" ] && return 0
        case "$rest" in *" "*) rest="${rest% *}" ;; *) break ;; esac
      done
    done < "$f"
    return 1
  }
  _blood_env_drop() { # PATH KB: checks the place and the processes once more, renames the store out of the way and removes it
    local p="$1" kb="$2" n="${1##*/}" par="${1%/*}" tn t
    case "$n" in ''|*[!0-9]*) return 0 ;; esac
    [ "$par" = "$db" ] && [ -d "$p" ] && [ ! -L "$p" ] && [ "$n" != "$ownname" ] || return 0
    ps -A -ww -o args= > "$pf" 2>/dev/null || return 0
    [ -s "$pf" ] || return 0
    _blood_env_in_use "$p" "$pf" && return 0
    # A name no compiler opens: one that starts after this line cannot write into what we are removing.
    t="$(date +%s 2>/dev/null)"; case "$t" in ''|*[!0-9]*) t=0 ;; esac
    tn="$db/.trash.$$.$t"
    mv "$p" "$tn" 2>/dev/null || return 0
    rm -rf "$tn" 2>/dev/null
    [ -e "$tn" ] || remaining=$(( remaining - kb ))
  }
  # Oldest first: stores of checkouts that are gone and ones nobody used for longer than allowed.
  while read -r age kb state p; do
    [ "$state" = drop ] || continue
    _blood_env_drop "$p" "$kb"
  done < "$tf"
  # Still over the size limit: the oldest remaining ones go, one at a time, until the total fits.
  if [ "$remaining" -gt "$maxkb" ]; then
    while read -r age kb state p; do
      [ "$remaining" -gt "$maxkb" ] || break
      [ "$state" = keep ] || continue
      _blood_env_drop "$p" "$kb"
    done < "$tf"
  fi
  unset -f _blood_env_in_use _blood_env_drop 2>/dev/null || :
  rm -f "$tf" "$pf" 2>/dev/null
  return 0
}
_blood_env() {
  local here cache tool host sum uvhost uvsum c n
  here="$(cd "$(dirname "${BASH_SOURCE[0]:-${(%):-%x}}")" && pwd -P)" || return 1
  cache="${XDG_CACHE_HOME:-$HOME/.cache}/cli-anything-blood"; tool="$cache/toolchain/$_ver"
  case "$(uname -sm)" in
    "Darwin arm64")  host=macos-arm64;  uvhost=aarch64-apple-darwin; uvsum=77d2906988e8074fd43f2f329ec452ebbf9b0c257ba1c66451c71de70a6baf42; sum=092cfc0b1a1b47b59e237d0ccf419a0c39ccc57e2f88b348fea947490574fac7 ;;
    "Linux x86_64")  host=linux-x86_64; uvhost=x86_64-unknown-linux-gnu; uvsum=90b2f223fb69d19db49e117da601f64978593417988530aa733d456141b4bcbb; sum=e17a873659d8efbc8b772a50fdfda5d4caa34918f03d69b7bbc519028aceda94 ;;
    "Linux aarch64") host=linux-arm64;  uvhost=aarch64-unknown-linux-gnu; uvsum=769d373e146692c639b5fbaae33b331c297a32e03d30448772051902df52bbf4; sum=668b100fa33ad18a6ecd06977bf758c0c24eccdcdf2ea8f813d37d83c7f483d9 ;;
    *) echo "no Blood build for $(uname -sm)" >&2; return 1 ;;
  esac
  _blood_env_get() { # url sum folder: unpacks a checked archive there, whole or not at all
    local tmp; mkdir -p "$cache/toolchain" && tmp="$(mktemp -d "$cache/toolchain/new.XXXXXX")" || return 1
    echo "downloading $1" >&2
    curl -fsSL --retry 3 "$1" -o "$tmp/a.tar.gz" || { rm -rf "$tmp"; return 1; }
    if command -v sha256sum >/dev/null; then echo "$2  $tmp/a.tar.gz" | sha256sum -c - >/dev/null; else echo "$2  $tmp/a.tar.gz" | shasum -a 256 -c - >/dev/null; fi \
      || { echo "checksum mismatch: $1" >&2; rm -rf "$tmp"; return 1; }
    mkdir "$tmp/t" && tar xzf "$tmp/a.tar.gz" -C "$tmp/t" && { [ -d "$3" ] || mv "$tmp/t" "$3" 2>/dev/null || [ -d "$3" ]; } || return 1
    chmod -R u+w "$tmp" 2>/dev/null; rm -rf "$tmp"
  }
  [ -x "$tool/blood" ] || _blood_env_get "https://github.com/anomalyco/blood/releases/download/v$_ver/blood-$_ver-$host.tar.gz" "$sum" "$tool" || return 1
  if ! command -v uv >/dev/null; then
    [ -d "$cache/toolchain/uv-$_uv" ] || _blood_env_get "https://github.com/astral-sh/uv/releases/download/$_uv/uv-$uvhost.tar.gz" "$uvsum" "$cache/toolchain/uv-$_uv" || return 1
    export PATH="$cache/toolchain/uv-$_uv/uv-$uvhost:$PATH"
  fi
  if [ -z "${BLOOD_CC:-}" ]; then
    n="$(clang --version 2>/dev/null | sed -nE 's/.*clang version ([0-9]+).*/\1/p' | head -1)"
    if [ "${n:-0}" -lt 16 ]; then
      for c in 21 20 19 18 17 16; do command -v "clang-$c" >/dev/null && { BLOOD_CC="$(command -v "clang-$c")"; export BLOOD_CC; break; }; done
      [ -n "${BLOOD_CC:-}" ] || { echo "Clang 16 or newer is missing. An administrator runs .rstack/machine-setup.sh once" >&2; return 1; }
    fi
  fi
  command -v ffmpeg >/dev/null || echo "note: ffmpeg is missing; the adapters that use it can't be verified here" >&2
  export BLOOD="$tool/blood" BLOOD_TOOLCHAIN=local BLOOD_PKG_CACHE="$cache/pkgs"
  # The cache and the store are named by their real paths: no `//` and no link, so a store path means one thing
  # when we compare it against the process list.
  mkdir -p "$cache/db" "$cache/pkgs" 2>/dev/null
  cache="$(cd -P "$cache" 2>/dev/null && pwd -P)" || { echo "can't use $cache" >&2; return 1; }
  # One compiler store per checkout: worktrees don't share a lock.
  export BLOOD_DB_DIR="$cache/db/$(printf %s "$here" | cksum | cut -d' ' -f1)"
  # Blood refuses caches others can write to, which is what `mkdir` makes under a umask of 0002.
  mkdir -p "$BLOOD_PKG_CACHE" "$cache/db" "$BLOOD_DB_DIR" && chmod go-w "$cache" "$cache/db" "$BLOOD_PKG_CACHE" || return 1
  # Which checkout this store is, and when it was last used. Each file is written whole and moved into place, so a
  # reader never sees half of it and two shells writing at once still leave one whole value.
  { printf '%s\n' "$here" > "$BLOOD_DB_DIR/.checkout.$$" && mv -f "$BLOOD_DB_DIR/.checkout.$$" "$BLOOD_DB_DIR/.checkout"; } 2>/dev/null || rm -f "$BLOOD_DB_DIR/.checkout.$$" 2>/dev/null
  { date +%s > "$BLOOD_DB_DIR/.used.$$" && mv -f "$BLOOD_DB_DIR/.used.$$" "$BLOOD_DB_DIR/.used"; } 2>/dev/null || rm -f "$BLOOD_DB_DIR/.used.$$" 2>/dev/null
  _blood_env_gc "$cache/db" "$BLOOD_DB_DIR" || :
}
if _blood_env; then _blood_env_ok=1; else _blood_env_ok=0; fi
unset -f _blood_env _blood_env_get _blood_env_gc _blood_env_newest _blood_env_last_use _blood_env_digits _blood_env_gb_kb _blood_env_in_use 2>/dev/null
unset _ver _uv
if [ "${_blood_env_ok:-0}" = 1 ]; then unset _blood_env_ok; return 0 2>/dev/null || exit 0; fi
unset _blood_env_ok; return 1 2>/dev/null || exit 1
