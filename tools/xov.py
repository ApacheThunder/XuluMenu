#!/usr/bin/env python3
"""Build or verify a XuluMenu data overlay from two same-size local images."""
import argparse
import os
from pathlib import Path
import struct
import tempfile
from zlib import crc32

CHUNK = 16384
LIMIT = 640


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def allowed(h, index, length):
    if not 2 <= index < min(length // CHUNK, 32765):
        return False
    start = index * CHUNK
    for field in (0x20, 0x30, 0x1c0, 0x1d0):
        if field >= 0x1c0 and not h[18] & 3:
            break
        pos, size = struct.unpack_from('<I8xI', h, field)
        if size and pos < start + CHUNK and pos + size > start:
            return False
    worker = struct.unpack_from('<I', h, 0x30)[0] // CHUNK
    return not worker or not worker <= index < worker + 15


def identity(rom):
    length = os.fstat(rom.fileno()).st_size
    require(512 <= length <= 512*1024*1024, 'Invalid image size')
    rom.seek(0)
    header = rom.read(512)
    require(len(header) == 512, 'Short header')
    return length, header


def verify(original, cache):
    with original.open('rb') as rom, cache.open('rb') as data:
        size, header = identity(rom)
        meta = data.read(CHUNK)
        require(len(meta) == CHUNK and crc32(meta[:-4]) == int.from_bytes(meta[-4:], 'little'),
                'Incomplete or damaged index')
        magic, length, count, checksum = struct.unpack_from('<4sIII', meta)
        require(magic == b'XOV1' and length == size and crc32(header) == checksum,
                'Different header or size')
        require(1 <= count <= LIMIT and os.fstat(data.fileno()).st_size == (count+1)*CHUNK,
                'Invalid overlay length')
        previous = 0
        for i in range(count):
            index, before, after = struct.unpack_from('<III', meta, 16+12*i)
            require(index > previous and allowed(header, index, size), 'Invalid chunk index')
            rom.seek(index*CHUNK)
            for stream, want, label in ((rom, before, 'source'), (data, after, 'replacement')):
                block = stream.read(CHUNK)
                require(len(block) == CHUNK and crc32(block) == want, f'Bad {label} chunk {index}')
            previous = index
        return count


def build(original, edited, output):
    require(output.suffix.upper() == '.XOV', 'Choose an .XOV output')
    require(not os.path.lexists(output), 'Output already exists')
    with original.open('rb') as rom, edited.open('rb') as mod:
        size, header = identity(rom)
        require(identity(mod) == (size, header), 'Header or size changed')
        rom.seek(0)
        mod.seek(0)
        meta = bytearray(CHUNK)
        count = 0
        tmp = tempfile.NamedTemporaryFile(dir=output.parent, suffix='.part', delete=False)
        name = Path(tmp.name)
        try:
            with tmp:
                tmp.seek(CHUNK)
                for index in range((size+CHUNK-1)//CHUNK):
                    a, b = rom.read(CHUNK), mod.read(CHUNK)
                    require(len(a) == len(b) == min(CHUNK, size-index*CHUNK), 'Source changed')
                    if a == b:
                        continue
                    require(allowed(header,index,size), f'Reserved or partial chunk at {index*CHUNK:#x}')
                    require(count < LIMIT, 'Over 10 MiB of changed chunks')
                    struct.pack_into('<III', meta, 16+12*count, index, crc32(a), crc32(b))
                    tmp.write(b)
                    count += 1
                require(count, 'No changed data')
                struct.pack_into('<4sIII', meta, 0, b'XOV1', size, count, crc32(header))
                struct.pack_into('<I', meta, CHUNK-4, crc32(meta[:-4]))
                tmp.seek(0)
                tmp.write(meta)
                tmp.flush()
                os.fsync(tmp.fileno())
            verify(original, name)
            # Publish only a complete file. Refuse concurrent overwrites.
            if os.name == 'nt':
                os.rename(name, output)
            else:
                os.link(name, output)
            return count
        finally:
            name.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for action in ('build', 'verify'):
        cmd = sub.add_parser(action)
        cmd.add_argument('original', type=Path)
        if action == 'build':
            cmd.add_argument('edited', type=Path)
        cmd.add_argument('cache', type=Path)
    args = parser.parse_args()
    try:
        chunks = (build(args.original, args.edited, args.cache) if args.command == 'build'
                  else verify(args.original, args.cache))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f'Verified {chunks} replacement chunks ({chunks*16} KiB)')
