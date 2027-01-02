#!/usr/bin/env python3
"""Compare a linked library scan with the bundled runtime records, read only."""
import argparse
import csv
from pathlib import Path
import runpy
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
compiler = runpy.run_path(str(ROOT / 'tools/build-apfix.py'))


def audit(raw, library):
    by_title = {}
    for row in library:
        if row['linked'] == 'pass':
            by_title.setdefault(row['code'], set()).add(row['header_crc'].upper())
    layouts = dict(compiler['runtime_layouts'](raw))
    for index in range(compiler['validate'](raw)):
        code, key, offset, length, kind, _ = struct.unpack_from('<4sHIIBB', raw, 16+16*index)
        if kind != 1:
            continue
        code = code.decode('ascii')
        headers = by_title.get(code, set())
        expected = layouts.get(index, key)
        crc = '' if expected == 0xffff else f'{expected:04X}'
        if index in layouts:
            route = 'reviewed helper'
        elif key == 0xffff:
            route = 'unbound revision'
        elif (code, key) in {('YKWE',0x317d), ('YKWJ',0xf999), ('YKWK',0xe2e5), ('YKWP',0xad6b)}:
            route = 'conditional candidate'
        else:
            route = 'unsupported layout'
        if not headers:
            result = 'absent'
        elif not crc:
            result = 'review header'
        else:
            result = 'exact header' if crc in headers else 'other revision'
        yield (code, f'{key:04X}', length, route, crc, ' '.join(sorted(headers)), result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path, help='library.csv from the linked compatibility scan')
    args = parser.parse_args()
    raw = compiler['assemble'](ROOT/'third_party/nds-bootstrap')
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(('code','record_crc','bytes','route','required_crc','local_headers','match'))
    with args.library.open(newline='', encoding='utf-8-sig') as src:
        writer.writerows(audit(raw, csv.DictReader(src)))
