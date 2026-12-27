#!/usr/bin/env bash
# Once per machine that works on the Blood ports. Installs Clang and ffmpeg with the system's package manager, so on Linux
# it needs an administrator. The compiler and uv come by themselves with `. blood/env.sh`, inside ~/.cache.
set -euo pipefail
clang_ok() { for c in clang clang-21 clang-20 clang-19 clang-18 clang-17 clang-16; do [ "$("$c" --version 2>/dev/null | sed -nE 's/.*clang version ([0-9]+).*/\1/p' | head -1 || true)" -ge 16 ] 2>/dev/null && return 0; done; return 1; }
need=(); clang_ok || need+=(clang); command -v ffmpeg >/dev/null || need+=(ffmpeg)
[ ${#need[@]} -gt 0 ] || { echo "nothing to install"; exit 0; }
case "$(uname -s)" in
  Darwin) echo "missing: ${need[*]}. Run: xcode-select --install; brew install ffmpeg"; exit 1 ;;
  Linux) command -v apt-get >/dev/null || { echo "install with your package manager: ${need[*]}"; exit 1; }
    sudo apt-get update -q && sudo apt-get install -qy --no-install-recommends "${need[@]}" ;;
esac
clang_ok || { echo "this system's clang is older than 16"; exit 1; }
echo ok
