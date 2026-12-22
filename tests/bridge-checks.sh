#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
menu="$PWD/xmenu.dat"
stock=$(realpath "$1")
flags="-Iarm9/source -Wall -Wextra -Werror -fsanitize=address,undefined"
cc $flags -c arm9/source/native/save-record.c -o "$t/record.o"
c++ $flags -std=c++17 -no-pie tests/bridge-checks.cpp "$t/record.o" -lz -o "$t/check"
set --
if [ -n "${NRIO_ARCHIVE:-}" ]; then
    python3 tests/archive-menus.py "$NRIO_ARCHIVE" "$t/menus"
    set -- "$t"/menus/*.dat
fi
(cd "$t" && ./check "$menu" "$stock" "$@")
c++ $flags -std=c++17 -no-pie tests/bridge-files.cpp -lz -o "$t/files"
mkdir "$t/browser"
(cd "$t/browser" && ../files "$menu")
