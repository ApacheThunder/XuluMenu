"""Read SDK5 headers and optionally prepare a separate, append-only selector preview."""
import argparse
import csv
import hashlib
import io
from pathlib import Path
import sys

from savetype_audit import ROW, parse_db

MANIFEST = Path(__file__).with_name('sdk5-reviewed.csv')
DIGEST = '24ad2207d196be20fac3248b4608584981d35344bcf300f0071489a88d49e06e'
SELECTOR = {512: 1, 262144: 3, 524288: 4}


def profiles():
    raw = MANIFEST.read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError('Unexpected SDK5 capacity table')
    return {row['header_sha256']: row for row in csv.DictReader(io.StringIO(raw.decode('ascii')))}


def review(paths, database):
    games = parse_db(database) if database is not None else {}
    known = profiles()
    rows = []
    for index, path in enumerate(paths, 1):
        with path.open('rb') as f:
            header = f.read(512)
        row = known.get(hashlib.sha256(header).hexdigest())
        if not row:
            rows.append((index, '', '', '', '', 'unreviewed header'))
            continue
        code = row['code']
        capacity = int(row['reference_bytes'])
        selector = SELECTOR[capacity]
        current = games.get(code, [])
        if selector == 4:
            decision = 'separate 4 Mbit review'
        elif current:
            decision = 'already set' if set(current) == {selector} else 'preserve cart setting'
        elif database is None:
            decision = 'check cart database'
        else:
            decision = 'candidate'
        rows.append((index, code, row['revision'], capacity, selector, decision))
    return rows


def preview(database, rows, approved):
    existing = parse_db(database)
    choices = {r[1]: r[4] for r in rows if r[-1] == 'candidate' and r[4] in (1, 3)}
    if not approved or approved - choices.keys() or approved.intersection(existing):
        raise ValueError('Only candidate codes from this scan may be added')
    result = database + b''.join(ROW.pack(code.encode('ascii'), choices[code])
                                for code in sorted(approved))
    if len(result) > 262144 - 16:
        raise ValueError('Exceeds nrioTool bank setup limit')
    parse_db(result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('games', type=Path, nargs='+')
    p.add_argument('--database', type=Path, help='copied SAVETYPE.SDB from the intended cart')
    p.add_argument('--approve', action='append', default=[], metavar='ID',
                   help='ordinary save ID to add, repeat for each approved title')
    p.add_argument('--output', type=Path, help='new .preview file only')
    args = p.parse_args()
    if bool(args.approve) != bool(args.output) or (args.approve and not args.database):
        p.error('Creating a preview requires --approve, --database and --output together')
    if args.output and args.output.suffix.lower() != '.preview':
        p.error('Use a new .preview filename')
    try:
        database = args.database.read_bytes() if args.database else None
        rows = review(args.games, database)
        writer = csv.writer(sys.stdout, lineterminator='\n')
        writer.writerow(('input','code','revision','reference_bytes','selector','decision'))
        writer.writerows(rows)
        if args.output:
            data = preview(database, rows, set(args.approve))
            with args.output.open('xb') as f:
                f.write(data)
            if args.output.read_bytes() != data:
                raise ValueError('Preview readback mismatch')
    except (OSError, ValueError) as error:
        p.error(str(error))


if __name__ == '__main__':
    main()
