#!/bin/sh
# Host-only checks. No devkitARM, Nintendo binaries, or device required.
set -eu
cd "$(dirname "$0")/.."
root=$(pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
src="$root/arm9/source/native"
test="$root/tests"
compiler=${CC:-cc}

build() {
    "$compiler" -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror \
        -I"$root/arm9/source" "$@"
}

build "$test/native-retail-slot.c" "$src/retail-slot.c" -o "$tmp/retail-slot"
build "$test/native-rom-map.c" "$src/rom-map.c" "$src/launch-check.c" -o "$tmp/rom-map"
build "$test/native-save-session.c" "$src/save-session.c" -o "$tmp/save-session"
build "$test/native-save-transport.c" "$src/save-transport.c" "$src/save-record.c" \
    "$src/save-files.c" "$src/save-session.c" -o "$tmp/save-transport"

build "$test/native-save-type.c" "$src/save-type.c" -o "$tmp/save-type"

build -I"$test/header-mocks" "$test/retail-header.c" "$root/arm9/source/retail-header.c" -o "$tmp/retail-header"

cd "$tmp"
./retail-slot
./rom-map
./save-session
mkdir "$tmp/save-files"
./save-transport "$tmp/save-files"
./save-type
./retail-header "$@"
