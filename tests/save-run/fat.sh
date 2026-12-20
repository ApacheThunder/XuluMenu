#!/bin/bash
# Disposable Linux FAT test in a private mount namespace.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $(readlink /proc/self/ns/mnt) != "$(readlink /proc/1/ns/mnt)" ]]
t=$(mktemp -d)
cleanup() {
    cd /
    if mountpoint -q "$t/sd:"; then umount "$t/sd:" || return 1; fi
    rm -rf -- "$t"
}
trap cleanup EXIT
cc -std=c11 -c arm9/source/native/save-record.c -o "$t/record.o"
g++ -std=gnu++17 -Iarm9/source -Wall -Wextra -Werror -Os tests/save-run/main.cpp "$t/record.o" -o "$t/test"
cd "$t"
mkdir sd:
truncate -s 128M sd.img
mkfs.fat -F 32 sd.img
mount -t vfat -o loop,nosuid,nodev,noexec sd.img sd:
./test
./test
umount sd:
fsck.fat -n sd.img
mount -t vfat -o loop,nosuid,nodev,noexec,ro sd.img sd:
python3 - <<'PY'
from pathlib import Path
for folder in ('sd:/SAVE000','sd:/SAVE001'):
    root=Path(folder)
    assert (root/'REPORT.TXT').read_text().count('PASS ')==7
    for leaf,seed in [('Trial.SAV',2),('Trial.dsi.SAV',3)]:
        expected=bytes((i*37+j*11+seed)%256 for i in range(64) for j in range(8192))
        assert (root/leaf).read_bytes()==expected
    assert not list(root.glob('*.xulu-*'))
    print('PASS',folder,'both save images verified after read-only remount')
PY
