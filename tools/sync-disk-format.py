"""Sync the RAM-resident formatter from a local nrioTool source tree."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('nrio', type=Path)
parser.add_argument('--check', action='store_true')
args = parser.parse_args()
src = args.nrio / 'arm9/source'
dst = Path(__file__).resolve().parents[1] / 'arm9/source/format'
for name in ('udisk/menu/format-check.h', 'udisk/runtime.h', 'udisk/runtime.c', 'udisk/format-native.c',
             'udisk/format-native.h', 'udisk/updater.h', 'udisk/payload.c',
             'card/nand_ecc.h', 'recovery_nand/nand.c', 'recovery_nand/geometry.h', 'recovery_nand/raw_nand.h'):
    data = (src / name).read_text()
    out = dst / Path(name).name
    if name == 'udisk/menu/format-check.h':
        data = data.replace('udisk/runtime.h', 'runtime.h')
    if name == 'udisk/runtime.c':
        data = '#include "runtime.h"\n\n' + data[data.index('static void write_le'):data.index('static bool write_metadata_range')]
    if name == 'udisk/payload.c':
        data = data[:data.index('/* ARM9 0x0200362C')].replace('../card/nand_ecc.h', 'nand_ecc.h')
    if name == 'recovery_nand/nand.c':
        data = data.replace('../cart/slot1-watch.h', 'disk-slot.h')
    if name == 'udisk/format-native.c':
        out = dst / 'format-native.inc'
    data = '/* From nrioTool arm9/source/' + name + ' via tools/sync-disk-format.py */\n' + data.rstrip() + '\n'
    if args.check:
        if data != out.read_text():
            raise SystemExit(f'Out of sync: {out}')
    else:
        out.write_text(data)
