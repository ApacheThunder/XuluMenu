#!/bin/bash
# Two boots on a copy of a warm disposable IREO journal. No physical device.
set -euo pipefail
if [[ $# != 5 ]]; then
    echo "usage: $0 EMULATOR_SOURCE SYNTHETIC_CART SYSTEM_FILES MENU_DSI NEW_OUTPUT" >&2
    exit 2
fi
here=$(dirname "$(realpath "$0")")
m=$(realpath "$1")
cart=$(realpath "$2")
sys=$(realpath "$3")
menu=$(realpath "$4")
mkdir -m 700 -- "$5"
out=$(realpath "$5")
[[ $(cat "$cart/id.txt") == 0x2514d3ec ]]
export MELONDS_NCARD_TRACE=1 MELONDS_NCARD_DUAL_TRACE=1
export SDL_AUDIODRIVER=dummy QT_QPA_PLATFORM=xcb LIBGL_ALWAYS_SOFTWARE=1
unset MELONDS_NCARD_FORK VOLATILE
prev="$cart"
for phase in 0 1; do
    d="$out/boot-$phase"
    mkdir -p "$d/profile-dsi/melonDS"
    ln -s "$cart/nand.bin" "$d/nand.bin"
    cp "$cart/id.txt" "$prev/changes.ncs" "$d/"
    for name in biosnds7 biosnds9 dsfirmware biosdsi7 biosdsi9 dsifirmware dsinand; do
        cp --reflink=auto "$sys/$name.bin" "$d/"
    done
    python3 - "$m/tools/ncard/controls.toml" "$d" <<'PY'
from pathlib import Path
import json,sys
config=Path(sys.argv[1]).read_text()
folder=Path(sys.argv[2])
def path(name):
    return json.dumps(str(folder/name))
config=config.replace("ConsoleType = 0","ConsoleType = 1").replace("LimitFPS = true","LimitFPS = false")
config=config.replace("ExternalBIOSEnable = false","ExternalBIOSEnable = true")
config=config.replace('NANDPath = ""','NANDPath = '+path("dsinand.bin"))
config=config.replace("[DSi]","[DSi]\nExternalBIOSEnable = true")
for platform,prefix,firmware in [('DSi','biosdsi','dsifirmware'),('DS','biosnds','dsfirmware')]:
    tag='['+platform+']'
    if tag not in config: config+='\n'+tag+'\n'
    for key,name in [('BIOS7',prefix+'7'),('BIOS9',prefix+'9'),('Firmware',firmware)]:
        config=config.replace(tag,tag+'\n'+key+'Path = '+path(name+'.bin'))
config+='\n[DSi.SD]\nEnable = true\nImageSize = 1\nReadOnly = false\nFolderSync = false\nImagePath = '+path('dsi-lab.img')+'\n'
(folder/'profile-dsi/melonDS/melonDS.toml').write_text(config)
PY
    RELOAD=$phase source "$here/replay.sh"
    frames="5400 12000 15180 15600 16200 18000"
    if (( phase )); then frames="1080 3300 4140 4800"; fi
    xvfb-run -a bash -eu -c '
        "$1/tools/ncard/dsi.sh" "$2" "$3" >"$2/log" 2>&1 &
        child=$!
        trap "kill -TERM $child 2>/dev/null || true; wait $child || true" EXIT
        for frame in $4; do
            deadline=$((SECONDS+900))
            until grep -aq "NCard: frame $frame " "$2/log"; do
                kill -0 "$child"
                if (( SECONDS >= deadline )); then exit 1; fi
                sleep .2
            done
            import -window "$(xdotool search --onlyvisible --name melonDS | head -1)" "$2/$frame.png"
        done
    ' _ "$m" "$d" "$menu" "$frames"
    prev=$d
done
g++ -O2 "$m/tools/ncard/export.cpp" "$m/src/NCard.cpp" -o "$out/export"
cp "$prev/changes.ncs" "$out/check.ncs"
"$out/export" "$cart/nand.bin" 0x2514d3ec "$out/check.ncs" "$out/export.fat"
python3 "$here/verify-save.py" "$out/export.fat"
echo "Review boot-1/3300.png and boot-1/4800.png. The output contains private system copies."
