#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
src=arm9/source/native
files=(tests/rolltest/main.c "$src"/{save-transport,save-record,save-session}.c)
flags=(-std=gnu11 -Os -Wall -Wextra -Werror -DXULU_BRIDGE -Iarm9/source -ffunction-sections -fdata-sections -Wl,--gc-sections)
cc "${flags[@]}" "${files[@]}" -o "$t/replay"
mkdir "$t/sd:" "$t/sd:/ROLL000"
echo preserve >"$t/sd:/ROLL000/test.SAV"
(cd "$t"; ./replay; test -f sd:/ROLL001/REPORT.TXT;test ! -e fat:; grep -qx preserve sd:/ROLL000/test.SAV; grep -q "Result 6/6" sd:/ROLL001/REPORT.TXT)
if [[ ${1:-} == --host ]]; then exit;fi
export PATH=$DEVKITARM/bin:$PATH
lib=${LIBNDS:-$DEVKITPRO/libnds}
flags+=(-I"$lib/include" -L"$lib/lib" -mthumb -mthumb-interwork)
arm-none-eabi-gcc "${flags[@]}" -DARM7 -mcpu=arm7tdmi -specs=ds_arm7.specs tests/rolltest/arm7.c -lnds7 -o "$t/arm7.elf"
arm-none-eabi-gcc "${flags[@]}" -DARM9 -mcpu=arm946e-s -specs=ds_arm9.specs "${files[@]}" -lfat -lnds9 -o "$t/arm9.elf"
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
b[0x240:]=("RollTrace - SD only".encode('utf-16le').ljust(256,b'\0'))*6
crc=65535
for v in b[0x20:]:
    crc ^= v
    for _ in range(8): crc=(crc>>1)^(0xa001 if crc&1 else 0)
pack_into('<H',b,2,crc)
p.write_bytes(b)
PY
ndstool -c "$t/RollTest.nds" -7 "$t/arm7.elf" -9 "$t/arm9.elf" -t "$t/banner.bin" -g '####' 01 ROLLTRACE -u 00030004 -z 80040000 -a 00000138 -p 0001
cp "$t/RollTest.nds" "${1:-RollTest.nds}"
