#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
t=$(mktemp -d)
cleanup() {
    cd /
    if mountpoint -q "$t/fat:"; then umount "$t/fat:" || return 1; fi
    rm -rf -- "$t"
}
trap cleanup EXIT
cc -std=c11 -c arm9/source/native/save-record.c -o "$t/record.o"
g++ -std=c++17 -Iarm9/source -Wall -Wextra -Werror -fsanitize=address,undefined -no-pie \
    tests/save-library.cpp "$t/record.o" -Wl,--wrap=rename,--wrap=fsync -o "$t/test"
if [[ ${1:-} != --fat ]]; then (cd "$t" && ./test "$@"); exit; fi
shift
[[ $(readlink /proc/self/ns/mnt) != "$(readlink /proc/1/ns/mnt)" ]]
mkdir "$t/fat:"
for bits in 16 32; do
    truncate -s 128M "$t/$bits.img"
    mkfs.fat -F "$bits" "$t/$bits.img"
    mount -t vfat -o loop,nodev,nosuid,noexec "$t/$bits.img" "$t/fat:"
    (cd "$t" && ./test "$@")
    umount "$t/fat:"
    fsck.fat -n "$t/$bits.img"
    mount -t vfat -o loop,nodev,nosuid,noexec,ro "$t/$bits.img" "$t/fat:"
    if [[ $# -eq 2 ]]; then cmp "$2" "$t/fat:/Bank.SAV"; fi
    umount "$t/fat:"
done
