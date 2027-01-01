#!/bin/sh
# Invoke after the normal menu build so the generated asset headers exist.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
build() {
    "${CXX:-g++}" -std=c++17 -Itests/browser-host -Iarm9/source -Iarm9/build-menu \
        -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie "$@"
}
build tests/browser-state.cpp arm9/source/browser-state.cpp -o "$tmp/state"
cc -std=c11 -c arm9/source/native/save-record.c -o "$tmp/record.o"
build tests/browser-host.cpp arm9/source/browser-state.cpp "$tmp/record.o" -lz -o "$tmp/host"
build tests/ui-font.cpp -o "$tmp/ui"
build tests/browser-art.cpp -o "$tmp/art"
build tests/browser-frame.cpp -o "$tmp/frame"
mkdir "$tmp/data" "$tmp/mock" "$tmp/paths"
build -D__getline=getline tests/args-path.cpp arm9/source/args.cpp -o "$tmp/args"
(cd "$tmp/paths"; ../args)
(cd "$tmp/data"; ../state)
(cd "$tmp/mock"; ../host)
"$tmp/ui"
"$tmp/art" "$@"
"$tmp/frame" "$@"
