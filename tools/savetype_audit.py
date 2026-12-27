"""Compare a copied N-Card database with melonDS ROMList.cpp, entirely offline."""
import argparse
import csv
import hashlib
import re
import struct
from collections import Counter
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[1] / 'arm9/source/native'
# melonDS CartRetail.cpp indexes capacities, not N-Card commands.
# 128 KiB EEPROM, large flash and NAND need independent support.
SELECTORS = {1: 1, 2: 2, 3: 2, 5: 3, 6: 4}
BANKS = {0xfeefab01, 0xfeefab02}
ROW = struct.Struct('<4sI')


def parse_db(data):
    if not data or len(data) % ROW.size:
        raise ValueError('Expected complete 8-byte SAVETYPE.SDB records')
    games, banks = {}, {}
    for key, value in ROW.iter_unpack(data):
        tag = int.from_bytes(key, 'little')
        if tag in BANKS:
            if tag in banks or not value or value in banks.values():
                raise ValueError('Duplicate or empty bank registration')
            banks[tag] = value
        elif re.fullmatch(rb'[A-Z0-9]{4}', key) and value <= 4:
            games.setdefault(key.decode(), []).append(value)
        else:
            raise ValueError(f'Unknown database record {key!r} {value}')
    if banks and banks.keys() != BANKS:
        raise ValueError('Incomplete bank registration')
    return games


def parse_list(text):
    seen = {}
    body = text.split('ROMList[] =', 1)
    if len(body) != 2 or '};' not in body[1]:
        raise ValueError('Missing ROMList array')
    for line in body[1].split('};', 1)[0].splitlines():
        line = line.split('//')[0].strip()
        if not line or line == '{':
            continue
        row = re.fullmatch(r'\{(0x[0-9a-fA-F]{8}),\s*0x[0-9a-fA-F]{8},\s*(0x[0-9a-fA-F]{8})\},?', line)
        if not row:
            raise ValueError(f'Unexpected ROMList entry {line}')
        key = int(row[1], 16).to_bytes(4, 'little')
        if not re.fullmatch(rb'[A-Z0-9]{4}', key) or key.decode() in seen:
            raise ValueError(f'Invalid or repeated ROMList code {key!r}')
        seen[key.decode()] = int(row[2], 16)
    if not seen:
        raise ValueError('Empty ROMList')
    return seen


def defaults():
    table = (NATIVE / 'save-types.inc').read_text()
    stock = {bytes.fromhex(k).decode(): int(v) for k, v in
             re.findall(r'\{0x([0-9A-Fa-f]{8})u,\s*([0-4])\}', table)}
    if not stock or len(stock) != table.count('{'):
        raise ValueError('Check save-types.inc format')
    profiles = re.findall(r'\{"([A-Z0-9]{4})", 0x', (NATIVE / 'bw-profile.h').read_text())
    dual = (NATIVE.parents[2] / 'dual/profiles.h').read_text()
    ids = re.findall(r'\{0x([0-9a-fA-F]{8}),', dual)
    if not ids:
        raise ValueError('Check dual/profiles.h format')
    profiles.extend(bytes.fromhex(key)[::-1].decode('ascii') for key in ids)
    stock.update(dict.fromkeys(profiles + ['AZEJ', 'AZEK'], 4))
    return stock


def audit(games, source):
    stock = defaults()
    for code in sorted(games.keys() | source.keys() | stock.keys()):
        values = games.get(code, [])
        current = values[0] if values else stock.get(code, 2)
        if current == 0 and code in ('AZEJ', 'AZEK'):
            current = 4
        kind = source.get(code)
        proposed = SELECTORS.get(kind)
        if len(set(values)) > 1:
            action = 'conflicting duplicates'
        elif kind is None:
            action = 'local only'
        elif proposed is None:
            action = 'unmapped'
        elif values or code in stock:
            action = 'match' if proposed == current else 'conflict'
        elif proposed == 4:
            action = 'requires bank and patch review'
        elif proposed == current:
            action = 'default matches'
        else:
            action = 'candidate'
        yield (code, kind, proposed, current, ' '.join(map(str, values)),
               'cart' if values else 'built-in' if code in stock else 'default', action)


def preview(data, rows, approved):
    choices = {row[0]: row[2] for row in rows if row[-1] == 'candidate'}
    if not approved or approved - choices.keys():
        raise ValueError('Approval list must contain only candidate game codes')
    result = data + b''.join(ROW.pack(code.encode(), choices[code]) for code in sorted(approved))
    if len(result) > 262144 - 16:
        raise ValueError('Exceeds nrioTool bank setup limit')
    parse_db(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('romlist', type=Path)
    parser.add_argument('output', type=Path, help='new report directory')
    parser.add_argument('--approve', type=Path, help='reviewed game codes, one per line')
    args = parser.parse_args()
    data = args.database.read_bytes()
    reference = args.romlist.read_bytes()
    games = parse_db(data)
    source = parse_list(reference.decode())
    rows = list(audit(games, source))
    result = None
    if args.approve:
        result = preview(data, rows, set(args.approve.read_text().split()))
    args.output.mkdir()
    with (args.output / 'review.csv').open('x', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['game_code', 'melonDS_type', 'mapped_selector', 'current_selector',
                         'cart_rows_in_order', 'current_source', 'decision'])
        writer.writerows(rows)
    if result:
        (args.output / 'SAVETYPE.preview').write_bytes(result)
    counts = Counter(row[-1] for row in rows)
    summary = [f'Input database SHA256  {hashlib.sha256(data).hexdigest()}',
               f'ROMList.cpp SHA256  {hashlib.sha256(reference).hexdigest()}',
               f'{len(source)} melonDS entries, {len(games)} distinct cart IDs',
               f'{sum(len(v)>1 for v in games.values())} repeated cart IDs']
    summary.extend(f'{k}  {v}' for k, v in sorted(counts.items()))
    summary.append(f'{(len(result)-len(data))//8 if result else 0} preview additions')
    (args.output / 'summary.txt').write_text('\n'.join(summary)+'\n')
    print(*summary, sep='\n')


if __name__ == '__main__':
    main()
