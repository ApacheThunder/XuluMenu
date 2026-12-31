#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
src=arm9/source/native
"${CC:-cc}" -std=c11 -DXULU_TEST_UNPUBLISHED -D_POSIX_C_SOURCE=200809L -O2 -Wall -Wextra -Werror -Iarm9/source \
    tests/save-interruption.c "$src/save-files.c" "$src/save-transport.c" "$src/save-session.c" \
    "$src/save-record.c" "$src/bank-patch.c" -Wl,--wrap=bank_verify_worker,--wrap=fsync,--wrap=unlink,--wrap=rename,--wrap=fwrite,--wrap=fread \
    -o "$tmp/test"
(cd "$tmp"; ./test)
