"""Match verified nrioTool LIBnnn.CSV reports to XuluMenu DS-mode defaults offline."""
import argparse
import csv
import re
import sys
from pathlib import Path

from savetype_audit import NATIVE, defaults

FIELDS = ['code', 'revision', 'unit', 'header_crc', 'cart_first', 'marker_4mb']
LABELS = ['none', '4 Kbit EEPROM', 'standard EEPROM', '2 Mbit Flash', '4 Mbit banked']


def review(stream):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError('Expected a verified LIBnnn.CSV export')
    builtins = defaults()
    added = set(re.findall(r'/\* (....) cross-check \*/', (NATIVE/'save-types.inc').read_text()))
    with (NATIVE.parents[2]/'docs/compatibility.csv').open(encoding='utf-8', newline='') as f:
        previous = {(r['code'], r['revision']) for r in csv.DictReader(f)
                    if r['mode'] == 'DS' and r['persistence'] == 'pass'}
    rows = []
    for number, row in enumerate(reader, 2):
        if len(row) != len(FIELDS) or number > 513:
            raise ValueError(f'Invalid library record at line {number}')
        code, rev, unit, crc, cart, marker = row
        if not (re.fullmatch('[A-Z0-9]{4}', code) and re.fullmatch('[0-9]{1,3}', rev)
                and int(rev) <= 255 and unit in ('0', '2') and re.fullmatch('[0-9A-F]{4}', crc)
                and re.fullmatch('[-0-4]', cart) and marker in ('0','1')):
            raise ValueError(f'Invalid library fields at line {number}')
        if marker == '1':
            value, source = 4, '.4MB'
        elif cart != '-':
            value, source = int(cart), 'cart'
            if not value and code in ('AZEJ','AZEK'):
                value, source = 4, 'title rule'
        elif code in added:
            value, source = builtins[code], 'DB+288'
        else:
            value, source = builtins.get(code, 2), 'built-in' if code in builtins else 'default'
        rows.append((code, rev, crc, value, LABELS[value], source,
                     'yes' if (code, rev) in previous else 'no'))
    return sorted(rows)


def compare(row, melon, wood, ace):
    from savetype_crosscheck import SELECTOR
    code = row[0]
    sizes = (melon.get(code, set()), wood.get(code, set()), ace.get(code, set()))
    present = [values for values in sizes if values]
    distinct = set().union(*present)
    if not present:
        status = 'unlisted'
    elif len(distinct) != 1:
        status = 'references differ'
    elif next(iter(distinct)) not in SELECTOR:
        status = 'unmapped'
    elif len(present) < 2:
        status = 'single source'
    elif SELECTOR[next(iter(distinct))] != row[3]:
        status = 'review selector'
    else:
        status = 'consistent'
    def show(values):
        return ' '.join(sorted('unknown' if n is None else str(n) for n in values))
    return (*row, *(show(v) for v in sizes), status)


def crosscheck(rows, folder):
    from savetype_crosscheck import FILES, MELON, parse_list, read_reference, sizes
    rom, wood, ace = (read_reference(folder, name) for name in FILES)
    melon = {code: {MELON.get(kind)} for code,kind in parse_list(rom.decode()).items()}
    tables = melon, sizes(wood, True), sizes(ace, False)
    return [compare(row, *tables) for row in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--references', type=Path, help='directory with the three pinned save lists')
    args = parser.parse_args()
    try:
        with args.report.open(encoding='ascii', newline='') as f:
            rows = review(f)
        if args.references:
            rows = crosscheck(rows, args.references)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    writer = csv.writer(sys.stdout)
    header = ['code','revision','header_crc','ds_selector','save_type','source',
              'prior_ds_persistence_pass_any_build']
    if args.references:
        header.extend(['melonDS_bytes','wood_bytes','acekard_bytes','capacity_check'])
    writer.writerow(header)
    writer.writerows(rows)


if __name__ == '__main__':
    main()
