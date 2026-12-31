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

build "$test/retail-map-storage.c" -o "$tmp/retail-map-storage"
"$tmp/retail-map-storage"
build "$test/legacy-fat.c" "$src/launch-check.c" -o "$tmp/legacy-fat"
"$tmp/legacy-fat"
sh tests/driver-ecc.sh
sh tests/save-interruption.sh
python3 tests/save-integrity.py
build "$test/native-retail-slot.c" "$src/retail-slot.c" -o "$tmp/retail-slot"
build "$test/native-rom-map.c" "$src/rom-map.c" "$src/launch-check.c" -o "$tmp/rom-map"
build -DXULU_MENU "$test/format-rom-map.c" "$src/rom-map.c" "$src/launch-check.c" "$root/arm9/source/format/runtime.c" -o "$tmp/format-map"
"$tmp/format-map"
build "$test/native-save-session.c" "$src/save-session.c" -o "$tmp/save-session"
build "$test/native-save-transport.c" "$src/save-transport.c" "$src/save-record.c" \
    "$src/save-files.c" "$src/save-session.c" "$src/banked.c" "$src/bank-patch.c" "$test/no-bank-device.c" -o "$tmp/save-transport"

build "$test/native-save-type.c" "$src/save-type.c" -o "$tmp/save-type"

build -I"$test/header-mocks" "$test/retail-header.c" "$root/arm9/source/retail-header.c" -o "$tmp/retail-header"
build "$test/homebrew-layout.c" -o "$tmp/homebrew-layout"
build "$test/startup-review.c" -o "$tmp/startup-review"
build "$test/sdk5-startup.c" -o "$tmp/sdk5-startup"
build "$test/fat-mirror.c" -o "$tmp/fat-mirror"

build "$test/b7-auto.c" "$src/rom-map.c" "$src/launch-check.c" \
    "$src/save-transport.c" "$src/save-record.c" "$src/save-files.c" "$src/save-session.c" \
    "$src/banked.c" "$src/bank-patch.c" "$test/no-bank-device.c" -o "$tmp/b7-auto"
build "$root/tools/sdk5-audit.c" -o "$tmp/sdk5-audit"
cd "$tmp"
if ./sdk5-audit missing.nds /dev/null >invalid.csv 2>/dev/null; then exit 1; fi
test "$(grep -c 'input-error' invalid.csv)" = 2
./b7-auto
./retail-slot
./rom-map
./save-session
mkdir "$tmp/save-files"
./save-transport "$tmp/save-files"
./save-type
./retail-header "$@"
./homebrew-layout
./startup-review
./sdk5-startup
./fat-mirror

for mode in ds dsi; do
    mkdir "$tmp/$mode"
    cd "$tmp/$mode"
    flags=""
    if [ "$mode" = dsi ]; then flags=-DXULU_STANDALONE_TWL; fi
    build $flags "$test/b7-cache.c" -o cache-test
    ./cache-test > result.txt
    grep -q "B7 manual 4352/4392" result.txt
    grep -q "B7 check 4352/4392" result.txt
    grep -o "PASS .*" result.txt
done
