# source blood/env.sh  — the pinned Blood compiler, downloaded and checked once per machine, and its caches.
# Works in bash and zsh, on macOS arm64 and Linux x86-64/arm64. Brings uv too when it's missing. What it can't bring, Clang 16+
# and ffmpeg (only for openscreen, wavetone, quietshrink and the like), it asks for: see .rstack/machine-setup.sh.
_ver=0.0.24; _uv=0.12.1
# One compiler store per checkout, in ~/.cache/cli-anything-blood/db/<number>. Each store remembers the checkout it
# belongs to (.checkout) and when it was last used (.used, seconds since the epoch). Sourcing this file trims them:
# see _blood_gc. BLOOD_DB_TTL_H (hours, default 24) and BLOOD_DB_MAX_GB (gigabytes, default 4; decimals allowed) set
# the two limits.
_mtime() { stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null || echo 0; }
_digits() { # STRING DIGITS: a whole number of at most DIGITS digits, or failure when STRING is not one
  local v; v="$(printf '%s' "$1" | sed 's/^0*//')"
  case "$v" in '') echo 0; return 0 ;; *[!0-9]*) return 1 ;; esac
  [ "${#v}" -le "$2" ] || v="$3"
  printf '%s' "$v"
}
_gb_kb() { # GIGABYTES -> whole kilobytes; fails unless it is a plain non-negative number with decimals
  case "$1" in ''|*[!0-9.]*|*.*.*|.*|*.) return 1 ;; esac
  case "$1" in *[0-9]*) ;; *) return 1 ;; esac
  case "${1%%.*}" in *[0-9]*) [ "${#1}" -le 12 ] || return 1 ;; *) [ "${#1}" -le 12 ] || return 1 ;; esac
  awk -v g="$1" 'BEGIN { printf "%.0f", g * 1048576 }' 2>/dev/null
}
_blood_gc() { # DBROOT OWN: removes the stores we can spare and nothing else. Quiet, and it never fails.
  local db="$1" own="$2" ownname="${2##*/}" ttl maxkb sortd recs sorted tf pf now d name kb used age gone p
  local state total remaining todo cands n sizes
  ttl="$(_digits "${BLOOD_DB_TTL_H:-24}" 6 999999)" || ttl=24
  maxkb="$(_gb_kb "${BLOOD_DB_MAX_GB:-4}")" || maxkb=$(( 4 * 1048576 ))
  case "$maxkb" in ''|*[!0-9]*) maxkb=$(( 4 * 1048576 )) ;; esac
  case "$maxkb" in ''|*[!0-9]*) return 0 ;; esac
  now="$(date +%s 2>/dev/null)"; case "$now" in ''|*[!0-9]*) return 0 ;; esac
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
    cands="$cands$db/${d##*/}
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
  while IFS=$'\t' read -r kb d; do
    name="${d##*/}"
    case "$name" in ''|*[!0-9]*) continue ;; esac
    kb="${kb%%[!0-9]*}"; [ -n "$kb" ] || kb=0
    total=$(( total + kb ))
    used=""
    if [ -f "$db/$name/.used" ]; then IFS= read -r used < "$db/$name/.used" 2>/dev/null || used=""; fi
    case "$used" in ''|*[!0-9]*) used="$(_mtime "$db/$name")" ;; esac
    case "$used" in ''|*[!0-9]*) used=0 ;; esac
    age=$(( now - used )); [ "$age" -lt 0 ] && age=0
    gone=0
    if [ -f "$db/$name/.checkout" ]; then
      p=""; IFS= read -r p < "$db/$name/.checkout" 2>/dev/null || p=""
      [ -n "$p" ] && [ ! -e "$p" ] && gone=1
    fi
    # A store with no .used (one from before this change) is judged by the date of its folder, which is what
    # _mtime gave us. A store with no .checkout is kept unless it is old.
    state=keep
    [ "$name" = "$ownname" ] && state=own
    [ "$state" = keep ] && { [ "$gone" = 1 ] || [ "$age" -gt $(( ttl * 3600 )) ]; } && state=drop
    recs="$recs$age $kb $state $db/$name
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
  # Is a store in use? A running compiler names its store in its arguments (--db DIR). Without a process list we
  # cannot tell, so then we remove nothing. The scan costs tens of milliseconds and only happens when there is
  # something to remove.
  pf="$(mktemp "$own/.ps.XXXXXX" 2>/dev/null)" || { rm -f "$tf" 2>/dev/null; return 0; }
  ps -A -ww -o args= > "$pf" 2>/dev/null
  if [ ! -s "$pf" ]; then rm -f "$tf" "$pf" 2>/dev/null; return 0; fi
  _in_use() { grep -qF -- "$1" "$pf"; }
  _drop() { # PATH KB: checks the name and the place once more, removes the store and counts what it freed
    local n="${1##*/}" par="${1%/*}"
    case "$n" in ''|*[!0-9]*) return 0 ;; esac
    [ "$par" = "$db" ] && [ -d "$1" ] && [ ! -L "$1" ] && [ "$n" != "$ownname" ] || return 0
    _in_use "$1" && return 0
    rm -rf "$1" 2>/dev/null
    [ -e "$1" ] || remaining=$(( remaining - $2 ))
  }
  # Oldest first: stores of checkouts that are gone and ones nobody used for longer than allowed.
  while read -r age kb state p; do
    [ "$state" = drop ] || continue
    _drop "$p" "$kb"
  done < "$tf"
  # Still over the size limit: the oldest remaining ones go, one at a time, until the total fits.
  if [ "$remaining" -gt "$maxkb" ]; then
    while read -r age kb state p; do
      [ "$remaining" -gt "$maxkb" ] || break
      [ "$state" = keep ] || continue
      _drop "$p" "$kb"
    done < "$tf"
  fi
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
  _get() { # url sum folder: unpacks a checked archive there, whole or not at all
    local tmp; mkdir -p "$cache/toolchain" && tmp="$(mktemp -d "$cache/toolchain/new.XXXXXX")" || return 1
    echo "downloading $1" >&2
    curl -fsSL --retry 3 "$1" -o "$tmp/a.tar.gz" || { rm -rf "$tmp"; return 1; }
    if command -v sha256sum >/dev/null; then echo "$2  $tmp/a.tar.gz" | sha256sum -c - >/dev/null; else echo "$2  $tmp/a.tar.gz" | shasum -a 256 -c - >/dev/null; fi \
      || { echo "checksum mismatch: $1" >&2; rm -rf "$tmp"; return 1; }
    mkdir "$tmp/t" && tar xzf "$tmp/a.tar.gz" -C "$tmp/t" && { [ -d "$3" ] || mv "$tmp/t" "$3" 2>/dev/null || [ -d "$3" ]; } || return 1
    chmod -R u+w "$tmp" 2>/dev/null; rm -rf "$tmp"
  }
  [ -x "$tool/blood" ] || _get "https://github.com/anomalyco/blood/releases/download/v$_ver/blood-$_ver-$host.tar.gz" "$sum" "$tool" || return 1
  if ! command -v uv >/dev/null; then
    [ -d "$cache/toolchain/uv-$_uv" ] || _get "https://github.com/astral-sh/uv/releases/download/$_uv/uv-$uvhost.tar.gz" "$uvsum" "$cache/toolchain/uv-$_uv" || return 1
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
  # One compiler store per checkout: worktrees don't share a lock.
  export BLOOD_DB_DIR="$cache/db/$(printf %s "$here" | cksum | cut -d' ' -f1)"
  # Blood refuses caches others can write to, which is what `mkdir` makes under a umask of 0002.
  mkdir -p "$BLOOD_PKG_CACHE" "$cache/db" "$BLOOD_DB_DIR" && chmod go-w "$cache" "$cache/db" "$BLOOD_PKG_CACHE" || return 1
  # Which checkout this store is, and when it was last used. Each file is written whole and moved into place, so a
  # reader never sees half of it and two shells writing at once still leave one whole value.
  { printf '%s\n' "$here" > "$BLOOD_DB_DIR/.checkout.$$" && mv -f "$BLOOD_DB_DIR/.checkout.$$" "$BLOOD_DB_DIR/.checkout"; } 2>/dev/null || rm -f "$BLOOD_DB_DIR/.checkout.$$" 2>/dev/null
  { date +%s > "$BLOOD_DB_DIR/.used.$$" && mv -f "$BLOOD_DB_DIR/.used.$$" "$BLOOD_DB_DIR/.used"; } 2>/dev/null || rm -f "$BLOOD_DB_DIR/.used.$$" 2>/dev/null
  _blood_gc "$cache/db" "$BLOOD_DB_DIR" || :
}
_blood_env; _r=$?; unset -f _blood_env _get _blood_gc _mtime _digits _gb_kb; unset _ver _uv; return $_r 2>/dev/null || exit $_r
