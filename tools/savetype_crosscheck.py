"""Compare the XuluMenu audit with pinned Wood R4 and Acekard releases offline."""
import argparse
import csv
import hashlib
import struct
from collections import Counter, defaultdict
from pathlib import Path

from savetype_audit import audit, parse_db, parse_list

# Layouts differ. Limit interpretation to the files checked during development.
FILES = {
    'ROMList.cpp': '181926d537700c58c899a0a931c478db012f31e111132138ce863a0ebdaa0f38',
    'savesize.bin': '75c686d304913c836c6352e89e428da0d09544f2c59d2e50528e156ca83ab9ce',
    'savelist.bin': '1045a2771b6d2740249868e9fc551e8e1ae6c949a5ef82b0d84fd53e766c4823',
}
# SAVE_TYPE values, converted to bytes. Compare exact capacities before
# collapsing the two ordinary EEPROM sizes into N-Card selector 2.
CAPACITY = {1: 0, 2: 512, 3: 8192, 4: 65536, 5: 262144, 6: 524288,
            7: 1048576, 10: 131072, 11: 2097152, 12: 4194304, 13: 8388608}
MELON = {1: 512, 2: 8192, 3: 65536, 4: 131072, 5: 262144, 6: 524288, 7: 1048576}
SELECTOR = {512: 1, 8192: 2, 65536: 2, 262144: 3, 524288: 4}


def read_reference(folder, name):
    data = (folder / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != FILES[name]:
        raise ValueError(f'Unexpected reference file {name}')
    return data


def sizes(data, wood):
    table = defaultdict(set)
    # Wood has a version byte after the code. Acekard prefixes each
    # record with a title and stores the header CRC after the code.
    for key, value in struct.iter_unpack('<4sxB2x' if wood else '<12x4s2xB', data):
        table[key.decode('ascii')].add(CAPACITY.get(value))
    return table


def classify(row, wood, ace):
    code, kind, proposed, current, _, _, decision = row
    expected = MELON.get(kind)
    sources = [table.get(code, set()) for table in (wood, ace)]
    found = [s for s in sources if s]
    if proposed is None or not found:
        result = 'insufficient data'
    elif any(len(s) > 1 for s in found):
        result = 'mixed records'
    elif any(None in s for s in found):
        result = 'unknown size'
    elif all(s == {expected} for s in found):
        result = 'both match' if len(found) == 2 else 'one matches, one missing'
    elif all(SELECTOR.get(next(iter(s))) == proposed for s in found):
        result = 'selector only'
    else:
        result = 'disagreement'
    if decision == 'candidate' and result == 'both match':
        recommendation = 'review for hardware'
    elif decision.startswith('conflict'):
        recommendation = 'keep cart and review'
    else:
        recommendation = 'hold'
    def show(values):
        return ' '.join(sorted('unknown' if v is None else str(v) for v in values))
    return (*row, expected, show(sources[0]), show(sources[1]), result, recommendation)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('references', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    data = args.database.read_bytes()
    romlist, wood, ace = (read_reference(args.references, name) for name in FILES)
    tables = sizes(wood, True), sizes(ace, False)
    rows = [classify(row, *tables) for row in audit(parse_db(data), parse_list(romlist.decode()))]
    conflicts = [row for row in rows if row[6].startswith('conflict')]
    candidates = [row for row in rows if row[6] == 'candidate']
    args.output.mkdir()
    summary = ['Input SHA256  ' + hashlib.sha256(data).hexdigest()]
    for name, subset in [('conflicts', conflicts), ('candidates', candidates)]:
        with (args.output / (name + '.csv')).open('x', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['code','melonDS_type','proposed','current','cart_rows','source',
                             'decision','melonDS_bytes','wood_bytes','acekard_bytes',
                             'capacity_comparison','recommendation'])
            writer.writerows(subset)
        summary.append(f'{len(subset)} {name}')
        summary.extend(f'  {k}  {v}' for k,v in sorted(Counter(r[-2] for r in subset).items()))
    summary.append('No database generated. Agreement does not verify hardware compatibility.')
    (args.output / 'summary.txt').write_text('\n'.join(summary)+'\n')
    print(*summary, sep='\n')


if __name__ == '__main__':
    main()
