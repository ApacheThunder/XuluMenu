#!/usr/bin/env python3
"""Measure the B7 address-table requirement, without rewriting the input."""
import argparse
import hashlib
import os
from pathlib import Path
from struct import iter_unpack, unpack_from

CHUNK = 16384
LIMIT = 16384


def audit(path):
    size = path.stat().st_size
    with path.open("rb") as stream:
        header = stream.read(0x220)
    if len(header) != 0x220 or header[18] not in (0, 2, 3):
        raise ValueError("missing or unsupported header")
    exponent = header[0x14]
    if exponent > 15:
        raise ValueError("invalid device capacity")
    declared = (128 * 1024) << exponent
    used = unpack_from("<I", header, 0x80)[0]
    enhanced = unpack_from("<I", header, 0x210)[0] if header[18] else 0
    if not 0x200 <= used <= declared or (enhanced and not used <= enhanced <= declared):
        raise ValueError("inconsistent declared sizes")
    end = max(used, enhanced)
    count = lambda n: (n + CHUNK - 1) // CHUNK
    return dict(code=header[12:16].decode("ascii", "replace"),
                file_bytes=size, nominal_bytes=declared, used_bytes=end,
                file_entries=count(size), used_entries=count(end),
                missing_bytes=max(0, end-size), excess_entries=max(0,count(end)-LIMIT))


def allocation_usage(path):
    """Count distinct NitroFS file bytes without assuming all gaps are padding."""
    size = path.stat().st_size
    with path.open("rb") as stream:
        header = stream.read(0x220)
        if len(header) != 0x220:
            raise ValueError("short header")
        offset, length = unpack_from("<II", header, 0x48)
        if (offset < 0x200 or not length or length % 8 or length > 65536 * 8
                or offset + length > size):
            raise ValueError("invalid NitroFS table")
        stream.seek(offset)
        raw = stream.read(length)
    if len(raw) != length:
        raise ValueError("short NitroFS table")
    end = occupied = above = 0
    for first, last in sorted(iter_unpack("<II", raw)):
        if first > last or last > size:
            raise ValueError("invalid NitroFS file extent")
        if first == last:
            continue
        above += int(last > LIMIT * CHUNK)
        occupied += max(0, last - max(end, first))
        end = max(end, last)
    return occupied, above


def fit_copy(path, output):
    """Copy into a new file, removing only confirmed unused FF map chunks."""
    with path.open('rb') as source:
        initial = os.fstat(source.fileno())
        result = audit(path)
        if result['excess_entries']:
            raise ValueError(f"declared game data requires {result['excess_entries']} extra map entries")
        if result['missing_bytes'] or result['used_bytes'] < 0x4000:
            raise ValueError('missing data or invalid used size')
        if initial.st_size > result['nominal_bytes']:
            raise ValueError('file exceeds nominal capacity')
        source.seek(0)
        header = source.read(0x220)
        if header[0x96:0x98] != bytes(2):
            raise ValueError('NAND-save games require their own layout')
        if header[18] and not unpack_from('<I', header, 0x210)[0]:
            raise ValueError('missing DSi used size')
        minimum = result['used_entries'] * CHUNK
        end = initial.st_size
        while end > minimum:
            start = max(minimum, end - 1024 * 1024)
            source.seek(start)
            block = source.read(end-start)
            if len(block) != end-start:
                raise OSError('short read during padding check')
            data = block.rstrip(b'\xff')
            if data:
                end = min(initial.st_size, ((start+len(data)+CHUNK-1)//CHUNK)*CHUNK)
                break
            end = start
        if end > LIMIT * CHUNK:
            raise ValueError('non-padding data above map capacity')
        if end >= initial.st_size:
            raise ValueError('no removable whole FF chunks')
        source.seek(0)
        digest = hashlib.sha256()
        with output.open('xb+') as dest:
            try:
                remaining = end
                while remaining:
                    data = source.read(min(remaining, 1024*1024))
                    if not data:
                        raise OSError('short input')
                    dest.write(data)
                    digest.update(data)
                    remaining -= len(data)
                dest.flush()
                os.fsync(dest.fileno())
                dest.seek(0)
                actual = hashlib.sha256()
                for chunk in iter(lambda: dest.read(1024*1024), b''):
                    actual.update(chunk)
                current = os.fstat(source.fileno())
                if (initial.st_size != current.st_size or initial.st_mtime_ns != current.st_mtime_ns
                        or digest.digest() != actual.digest()):
                    raise OSError('input changed or readback failed')
            except BaseException:
                dest.close()
                output.unlink()
                raise
    return end


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, nargs="+")
    parser.add_argument('--fit-copy', type=Path, help='Write a new verified, chunk-aligned copy')
    parser.add_argument('--files', action='store_true',
                        help='Inspect the union of NitroFS file extents and the 256 MiB boundary')
    args = parser.parse_args()
    if args.fit_copy:
        if len(args.rom) != 1:
            parser.error('fit-copy requires exactly one source')
        try:
            print('Verified bytes', fit_copy(args.rom[0], args.fit_copy))
        except (ValueError, OSError) as error:
            parser.error(str(error))
        raise SystemExit(0)
    for path in args.rom:
        try:
            result = audit(path)
            if args.files:
                occupied, above = allocation_usage(path)
                print(result["code"], "distinct NitroFS bytes", occupied,
                      "files crossing or above 256 MiB", above)
                if occupied > LIMIT * CHUNK:
                    print("File data alone exceeds capacity by", occupied - LIMIT * CHUNK,
                          "bytes. Removing gaps cannot fit this image.")
        except (ValueError, OSError) as error:
            print(path.name, error)
            continue
        print(result["code"], "file entries", result["file_entries"],
              "declared data entries", result["used_entries"],
              "entries over limit", result["excess_entries"],
              "missing declared bytes", result["missing_bytes"])
