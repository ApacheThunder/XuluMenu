#!/bin/bash
# Run from a fixture directory with IREO.nds, IRDO.nds and lab/{IREO,IRDO}.
set -euo pipefail
x=$(cd "$(dirname "$0")/.." && pwd)
m=$(realpath "${1:?Pass the emulator source checkout}")
python3 "$x/dual/test-faults.py"
work=$(mktemp -d)
trap 'rm -f "$work"/{slots,window,bench.so}; rmdir "$work"' EXIT
cc -O2 -DXULU_MENU -Wall -Werror -I"$x/arm9/source" "$x/dual/slots.c" "$x/arm9/source/native/retail-slot.c" -o "$work/slots"
"$work/slots"
cc -std=c11 -O2 -Wall -Werror "$x/dual/test-window.c" -o "$work/window"
"$work/window"
g++ -O2 -shared -fPIC -I"$m/tools/ncard" "$x/dual/bench.cpp" "$m/src/NCard.cpp" -o "$work/bench.so"
BENCH_LIB="$work/bench.so" python3 "$x/dual/test.py" IREO IRDO
