# source blood/env.sh  — the pinned Blood compiler, downloaded and checked once per machine, and its caches.
# Works in bash and zsh, on macOS arm64 and Linux x86-64/arm64. Brings uv too when it's missing. What it can't bring, Clang 16+
# and ffmpeg (only for openscreen, wavetone, quietshrink and the like), it asks for: see .rstack/machine-setup.sh.
_ver=0.0.24; _uv=0.12.1
# One compiler store per checkout, in ~/.cache/cli-anything-blood/db/<number>. Each store remembers the checkout it
# belongs to (.checkout) and when it was last used (.used, seconds since the epoch). Sourcing this file records both
# for its own store and leaves the trimming of the others to tools/db_gc, a separate program run at most once an hour
# (BLOOD_DB_TTL_H, hours, default 24; BLOOD_DB_MAX_GB, gigabytes, default 4, decimals allowed): see tools/db_gc and
# README.md. The limits compare wall-clock times: a clock that jumps forward by more than the limit makes fresh stores
# look old, and one that jumps back keeps them; the next load with a right clock puts .used back in place.
_blood_env() {
  local here cache tool host sum uvhost uvsum c n st t
  here="$(cd "$(dirname "${BASH_SOURCE[0]:-${(%):-%x}}")" && pwd -P)" || return 1
  cache="${XDG_CACHE_HOME:-$HOME/.cache}/cli-anything-blood"
  # Resolve the cache to one absolute path with no dot segments or links before downloading anything into it, so
  # BLOOD_PKG_CACHE and the compiler get the path pkg fetch expects. If the folder can't be made, stop here.
  mkdir -p "$cache" 2>/dev/null || { echo "can't use $cache" >&2; return 1; }
  cache="$(cd -P "$cache" 2>/dev/null && pwd -P)" || { echo "can't use $cache" >&2; return 1; }
  tool="$cache/toolchain/$_ver"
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
  # The store is named by its real path: no `//` and no link, so a store path means one thing when we compare it
  # against the process list. The cache was resolved above, before any download.
  mkdir -p "$cache/db" "$cache/pkgs" 2>/dev/null || { echo "can't use $cache" >&2; return 1; }
  # One compiler store per checkout: worktrees don't share a lock.
  export BLOOD_DB_DIR="$cache/db/$(printf %s "$here" | cksum | cut -d' ' -f1)"
  # Blood refuses caches others can write to, which is what `mkdir` makes under a umask of 0002.
  mkdir -p "$BLOOD_PKG_CACHE" "$cache/db" "$BLOOD_DB_DIR" && chmod go-w "$cache" "$cache/db" "$BLOOD_PKG_CACHE" || return 1
  # Which checkout this store is, and when it was last used. Each file is written whole and moved into place, so a
  # reader never sees half of it and two shells writing at once still leave one whole value.
  { printf '%s\n' "$here" >| "$BLOOD_DB_DIR/.checkout.$$" && mv -f "$BLOOD_DB_DIR/.checkout.$$" "$BLOOD_DB_DIR/.checkout"; } 2>/dev/null || { rm -f "$BLOOD_DB_DIR/.checkout.$$" 2>/dev/null || :; }
  { date +%s >| "$BLOOD_DB_DIR/.used.$$" && mv -f "$BLOOD_DB_DIR/.used.$$" "$BLOOD_DB_DIR/.used"; } 2>/dev/null || { rm -f "$BLOOD_DB_DIR/.used.$$" 2>/dev/null || :; }
  # The other stores are trimmed by tools/db_gc in a process of its own, with an empty environment: no option,
  # variable or function of this shell reaches it, it sees no BASH_ENV or exported function, and nothing it does
  # can make this load fail. Only the two limits pass, and an empty string there means the default.
  # Inside the hour the stamp is enough: the program is not even started.
  st=""; t=""
  if [ -f "$cache/.db_gc.stamp" ]; then IFS= read -r st < "$cache/.db_gc.stamp" 2>/dev/null || st=""; fi
  case "$st" in ''|0*|*[!0-9]*) st="" ;; esac
  if [ -n "$st" ] && [ "${#st}" -le 12 ]; then
    t="${EPOCHSECONDS:-}"
    case "$t" in ''|*[!0-9]*) t="$(date +%s 2>/dev/null || :)";; esac
    case "$t" in ''|*[!0-9]*) t="" ;; esac
    if [ -n "$t" ] && [ "$st" -le "$t" ] && [ $(( t - st )) -lt 3600 ]; then return 0; fi
  fi
  c="$(command -v bash 2>/dev/null || :)"
  case "$c" in
    /*) if [ -f "$here/tools/db_gc" ]; then
      command env -i PATH="${PATH:-/usr/bin:/bin}" BLOOD_DB_TTL_H="${BLOOD_DB_TTL_H:-}" BLOOD_DB_MAX_GB="${BLOOD_DB_MAX_GB:-}" \
        "$c" "$here/tools/db_gc" "$cache/db" "$BLOOD_DB_DIR" >/dev/null || :
    fi ;;
  esac
}
if _blood_env; then _blood_env_ok=1; else _blood_env_ok=0; fi
unset -f _blood_env _blood_env_get 2>/dev/null || :
unset _ver _uv
if [ "${_blood_env_ok:-0}" = 1 ]; then unset _blood_env_ok; return 0 2>/dev/null || exit 0; fi
unset _blood_env_ok; return 1 2>/dev/null || exit 1
