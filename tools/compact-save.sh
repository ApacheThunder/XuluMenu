#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
arm-none-eabi-as tools/compact-save.s -o "$tmp/code.o"
arm-none-eabi-objcopy -O binary "$tmp/code.o" "$tmp/code"
python3 - "$tmp/code" <<'PY'
from pathlib import Path
from sys import argv
code=Path(argv[1]).read_bytes()
assert len(code)==0x28c
Path('arm9/source/native/compact-save.inc').write_text(''.join(
    '    '+','.join(f'0x{x:02x}' for x in code[i:i+8])+',\n' for i in range(0x1f4,len(code),8)))
PY
