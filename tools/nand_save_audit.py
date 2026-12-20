"""Read-only storage estimates for DS cartridge NAND save regions."""
import argparse
from pathlib import Path
from struct import unpack_from

MIB = 1024 * 1024
END = 0x07A00000  # Pico Loader's end of the writable region
KNOWN = {b'UORE': 16, b'UORJ': 16, b'UORP': 16, b'UXBP': 8, b'AXBJ': 8, b'USKV': 64}


def inspect(header):
    """Return a reference estimate only for known title and header combinations."""
    if len(header) < 0x160:
        raise ValueError("short header")
    code = header[12:16]
    unit = header[0x12]
    block = unpack_from('<H', header, 0x96)[0]
    if code not in KNOWN:
        return None, 'unconfirmed NAND field' if block else 'no NAND indication'
    if unit not in (0, 2, 3) or not block:
        return None, 'check header'
    start = block * (0x20000 if unit == 0 else 0x80000)
    size = END - start
    if size != KNOWN[code] * MIB:
        return None, 'check region and revision'
    return size, 'outside XuluMenu save support'


def report(path):
    with path.open('rb') as stream:
        header = stream.read(0x160)
    size, status = inspect(header)
    code = header[12:16].decode('ascii', 'replace')
    estimate = f'{size // MIB} MiB' if size else 'unknown'
    return f'{code} rev {header[30]} | {estimate} | {status} | {path.name}'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', nargs='+', type=Path)
    failed = False
    for path in parser.parse_args().rom:
        try:
            print(report(path))
        except (OSError, ValueError) as error:
            print(f'{path.name} | {error}')
            failed = True
    raise SystemExit(int(failed))
