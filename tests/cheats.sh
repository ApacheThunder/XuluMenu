#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT INT TERM
echo "int isDSiMode(void);" >"$t/nds.h"
cc -Wall -Wextra -Werror -DXULU_MENU -ffunction-sections -Wl,--gc-sections -I"$t" \
   -fsanitize=address,undefined -no-pie tests/cheats.c arm9/source/native/save-files.c -lz -o "$t/test"
(cd "$t" && ./test "$@")
