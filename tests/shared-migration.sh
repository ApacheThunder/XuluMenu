#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
cc -std=c11 -c arm9/source/native/save-record.c -o "$t/record.o"
g++ -std=c++17 -Iarm9/source -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie \
 tests/shared-migration.cpp "$t/record.o" -Wl,--wrap=rename,--wrap=fsync -o "$t/test"
(cd "$t" && ./test)
