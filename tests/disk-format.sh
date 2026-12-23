#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
printf '#include <stdint.h>\n#include <stdbool.h>\ntypedef uint32_t u32; typedef uint8_t u8;\n' >"$tmp/nds.h"
src=arm9/source/format
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$tmp" -I"$src" tests/disk-format.c \
    "$src"/disk-format.c "$src"/runtime.c "$src"/payload.c -o "$tmp/test"
"$tmp/test"
