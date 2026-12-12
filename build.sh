#!/bin/sh
set -eu
cd "$(dirname "$0")"
cc=${CLEVER:-clever}
mkdir -p out
case "${1:-}" in
  '') src=src/main.clvr ;;
  --fast)
    temp=$(mktemp -d "${TMPDIR:-/tmp}/clevergrep.XXXXXXXX")
    trap 'rm -rf "$temp"' EXIT
    cp -R src clever.toml "$temp/"
    patch -s -d "$temp" -p0 < fast-io.patch
    src="$temp/src/main.clvr"
    ;;
  *) echo 'Usage: sh build.sh [--fast]' >&2; exit 2 ;;
esac
"$cc" c "$src" --require-noabort --exe -o "$PWD/out/clevergrep"
