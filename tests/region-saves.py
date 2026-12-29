"""Replay local generation-five sequel images using a linked library matrix."""
import argparse
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODES = {'IRDO', 'IREO', 'IRDF', 'IREF', 'IRDI', 'IREI'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    parser.add_argument('library', type=Path)
    parser.add_argument('matrix', type=Path)
    args = parser.parse_args()
    paths = sorted(p for p in args.library.rglob('*') if p.suffix.lower() == '.nds' and p.is_file())
    with args.matrix.open(newline='', encoding='utf-8') as src:
        rows = list(csv.DictReader(src))
    if len(rows) != len(paths):
        parser.error('Library changed. Regenerate the matrix.')
    covered = set()
    rejected = 0
    for index, (file, row) in enumerate(zip(paths, rows), 1):
        if row['route'] != 'large map review' or row['code'] not in CODES:
            continue
        with file.open('rb') as src:
            h = src.read(512)
        if (len(h) != 512 or h[12:16] != row['code'].encode() or
                str(index) != row['input'] or h[30] != 0 or row['revision'] != '0' or
                f'{int.from_bytes(h[350:352], "little"):04X}' != row['header_crc'] or
                row['linked'] != 'pass'):
            parser.error(f'Regenerate the linked matrix and review input {index}')
        reject = 'invalid ARM7i records' in row['review']
        print('Input', index, row['code'], row['header_crc'], flush=True)
        for name in ('sdk5-save-io', 'dual-save-switch', 'twl-banked'):
            cmd = [sys.executable, str(ROOT/'tests'/(name+'.py'))]
            if name == 'twl-banked' and reject:
                cmd.append('--reject-records')
            if name != 'sdk5-save-io':
                cmd.append(str(args.stock.resolve()))
            subprocess.run([*cmd, str(file.resolve())], cwd=ROOT, check=True)
            print('PASS', index, name, flush=True)
        if reject:
            rejected += 1
        else:
            covered.add(row['code'])
    print('Native fixtures passed:', sorted(covered), 'Expected rejections:', rejected)
    if CODES - covered:
        print('Untested:', sorted(CODES - covered))
    if not covered:
        parser.error('No supported complete inputs tested')


if __name__ == '__main__':
    main()
