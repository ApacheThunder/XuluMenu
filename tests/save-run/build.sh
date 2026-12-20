#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
flags=(-Os -Wall -Wextra -Werror -Iarm9/source -ffunction-sections -fdata-sections -Wl,--gc-sections)
cc -std=c11 -c arm9/source/native/save-record.c -o "$t/record.o"
g++ -std=gnu++17 "${flags[@]}" -fsanitize=address,undefined -no-pie tests/save-run/main.cpp "$t/record.o" -o "$t/test"
mkdir -p "$t/sd:/SAVE000"
echo preserve > "$t/sd:/SAVE000/Trial.SAV"
(cd "$t"; ./test; test ! -e fat:; grep -qx preserve sd:/SAVE000/Trial.SAV; test "$(grep -c '^PASS' sd:/SAVE001/REPORT.TXT)" = 7)
if [[ ${1:-} == --host ]]; then exit;fi
export PATH=$DEVKITARM/bin:$PATH
lib=${LIBNDS:-$DEVKITPRO/libnds}
flags+=(-isystem "$lib/include" -L"$lib/lib" -mthumb -mthumb-interwork)
arm-none-eabi-gcc "${flags[@]}" -DARM7 -mcpu=arm7tdmi -specs=ds_arm7.specs tests/rolltest/arm7.c -lnds7 -o "$t/arm7.elf"
arm-none-eabi-gcc -Os -DARM9 -mcpu=arm946e-s -mthumb -c arm9/source/native/save-record.c -o "$t/record9.o"
arm-none-eabi-g++ -std=gnu++17 -fno-rtti -fno-exceptions "${flags[@]}" -DARM9 -mcpu=arm946e-s -specs=ds_arm9.specs tests/save-run/main.cpp "$t/record9.o" -lfat -lnds9 -o "$t/arm9.elf"
arm-none-eabi-nm "$t/arm9.elf" > "$t/symbols"
if grep -Eq ' (DLDI_Startup|DLDI_WriteSectors|nrio_erase_nand_block|nrio_write_nand_sector_raw|fatInitDefault|xulu_mount_twl_cart)$' "$t/symbols";then
    echo "Unexpected cart backend" >&2; exit 1
fi
python3 tools/build-banner.py XuluMenu arm9/source/xulumenu-icon.inc "$t/banner.bin"
python3 - "$t/banner.bin" <<'PY'
from pathlib import Path
from struct import pack_into
import sys
p=Path(sys.argv[1]); b=bytearray(p.read_bytes())
b[0x240:]=("SaveRun - SD only".encode('utf-16le').ljust(256,b'\0'))*6
crc=65535
for v in b[0x20:]:
    crc ^= v
    for _ in range(8): crc=(crc>>1)^(0xa001 if crc&1 else 0)
pack_into('<H',b,2,crc)
p.write_bytes(b)
PY
ndstool -c "$t/SaveRun.nds" -7 "$t/arm7.elf" -9 "$t/arm9.elf" -t "$t/banner.bin" -g '####' 01 SAVERUN -u 00030004 -z 80040000 -a 00000138 -p 0001
cp "$t/SaveRun.nds" "${1:-SaveRun.nds}"
