#!/bin/bash
set -euo pipefail
# Usage: tests/cold-menu.sh EMULATOR_CHECKOUT XuluDisk.nds NEW_OUTPUT
# Requires an existing lab build, Xvfb, xdotool, ImageMagick and mtools.
m=$(realpath "${1:?emulator checkout}")
tools=$m/tools/ncard
export NRIO_XULUDISK_FILE=$(realpath "${2:?XuluDisk.nds}")
mkdir -- "${3:?new output directory}"
out=$(realpath "$3")
cd "$(dirname "$0")/.."
export SDL_AUDIODRIVER=dummy QT_QPA_PLATFORM=xcb LIBGL_ALWAYS_SOFTWARE=1
g++ -std=c++17 -O2 "$tools/export.cpp" "$m/src/NCard.cpp" -o "$out/export"
export MELONDS_NCARD_TRACE=1 NC_MENU=$PWD/xmenu.dat CLUSTER=32 PREPARE_ONLY=1
export MELONDS_BIN="${MELONDS_BIN:-$m/build/melonDS}"
for p in 128 64;do
 d="$out/cold-$p"
 export PAGES=$p MIB=$((p*2)) NC_REMAP=$((p==128))
 bash "$tools/power.sh" "$d" "$NC_MENU" "$NRIO_XULUDISK_FILE" "$NRIO_XULUDISK_FILE"
 sha256sum "$d/nand.bin" >"$d/base"
 for round in a b; do
    if [[ $round == a ]]; then export MELONDS_NCARD_KEYS='480:080,570:001,660:080,750:800';else unset MELONDS_NCARD_KEYS;fi
    xvfb-run -a bash -eu -c '
    "$1/run.sh" "$2" @power >"$2/$3.log" 2>&1 & pid=$!
    trap "kill -TERM $pid 2>/dev/null || true; wait $pid || true" EXIT
    for i in {1..800};do grep -aq "frame 1080 " "$2/$3.log" && break;kill -0 "$pid";sleep .2;done
    grep -aq "frame 1080 " "$2/$3.log"
    import -window "$(xdotool search --onlyvisible --name melonDS|head -1)" "$2/$3.png"
    ' _ "$tools" "$d" "$round"
    grep -aq 'active map 00008000' "$d/$round.log"
    "$out/export" "$d/nand.bin" "$(cat "$d/id.txt")" "$d/changes.ncs" "$d/$round.fat"
    mtype -i "$d/$round.fat" ::DSYSTEM/XULU.LST >"$d/$round.lst"
    grep -iFx 'Favorite=fat:/Games/XuluDisk.nds' "$d/$round.lst"
    fsck.fat -n "$d/$round.fat"
 done
 cmp "$d/a.lst" "$d/b.lst"
 sha256sum -c "$d/base"
 echo "PASS $p-page cold boot, favorites and mirrored FAT"
done
