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


def window(h, index, length):
    if allowed(h, index, length):
        return 0, CHUNK
    require(2 <= index < min(length//CHUNK, 32765), 'Reserved or partial chunk')
    start = index*CHUNK
    arm9, size, arm7 = struct.unpack_from('<I8xII', h, 0x20)
    require(512 <= arm9 < arm9+size < arm7 <= length, 'Invalid shared chunk layout')
    if h[18] & 3:
        for field in (0x1c0, 0x1d0):
            pos, n = struct.unpack_from('<I8xI', h, field)
            require(not n or pos >= start+CHUNK or pos+n <= start, 'DSi program chunk')
    lo, hi = max(0,arm9+size-start), min(CHUNK,arm7-start)
    require(lo < hi and (lo or hi < CHUNK), 'Reserved program or worker chunk')
    return lo, hi


def check_change(h, index, size, before, after):
    lo, hi = window(h,index,size)
    require(before[:lo] == after[:lo] and before[hi:] == after[hi:],
            'Overlay changes program bytes in a shared chunk')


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
            require(index > previous and index < size//CHUNK, 'Invalid chunk index')
            rom.seek(index*CHUNK)
            for stream, want, label in ((rom, before, 'source'), (data, after, 'replacement')):
                block = stream.read(CHUNK)
                require(len(block) == CHUNK and crc32(block) == want, f'Bad {label} chunk {index}')
                if stream is rom:
                    source = block
            check_change(header,index,size,source,block)
            previous = index
        return count


def publish(original, output, size, header, changes):
    require(output.suffix.upper() == '.XOV', 'Choose an .XOV output')
    require(not os.path.lexists(output), 'Output already exists')
    meta = bytearray(CHUNK)
    count = 0
    tmp = tempfile.NamedTemporaryFile(dir=output.parent, suffix='.part', delete=False)
    name = Path(tmp.name)
    try:
        with tmp:
            tmp.seek(CHUNK)
            for index, a, b in changes:
                if a == b:
                    continue
                check_change(header,index,size,a,b)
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


def differences(rom, mod, size):
    rom.seek(0)
    mod.seek(0)
    for index in range((size+CHUNK-1)//CHUNK):
        a, b = rom.read(CHUNK), mod.read(CHUNK)
        require(len(a) == len(b) == min(CHUNK, size-index*CHUNK), 'Source changed')
        yield index, a, b


def build(original, edited, output):
    with original.open('rb') as rom, edited.open('rb') as mod:
        size, header = identity(rom)
        require(identity(mod) == (size, header), 'Header or size changed')
        return publish(original, output, size, header, differences(rom, mod, size))


def pck_entry(pack, header):
    """Read only the matching payload from an nds-bootstrap retail/apfix archive."""
    code = header[12:16]
    crc = int.from_bytes(header[0x15e:0x160], 'little')
    label = f'{code.decode("ascii", "replace")}-{crc:04X}'
    with pack.open('rb') as f:
        total = os.fstat(f.fileno()).st_size
        head = f.read(16)
        require(len(head) == 16 and head[:4] == b'.PCK' and not any(head[8:]), 'Invalid PCK header')
        count = int.from_bytes(head[4:8], 'little')
        end = 16+count*16
        require(0 < count <= 65536 and end <= total, 'Invalid PCK index size')
        match = None
        for _ in range(count):
            row = f.read(16)
            require(len(row) == 16, 'Short PCK index')
            tid, checksum, pos, length, flags, reserved = struct.unpack('<4sHIIBB', row)
            require(pos == end and length and pos+length <= total and not reserved, 'Invalid PCK range')
            end = pos+length
            if (tid,checksum) == (code,crc):
                require(match is None, f'Ambiguous PCK match for {label}')
                match = pos,length,flags
        require(end == total, 'Unexpected PCK trailing data')
        require(match is not None, f'No PCK entry for {label}')
        pos,length,flags = match
        require(flags != 1, f'{label} is a runtime cheat entry, unsupported by XOV')
        require(flags == 0 and length <= 2*LIMIT*CHUNK, 'Unsupported PCK flags or payload size')
        f.seek(pos)
        data = f.read(length)
        require(len(data) == length, 'Short PCK payload')
        return data


def ips_records(data):
    require(data.startswith(b'PATCH'), 'Expected IPS payload')
    cursor = 5
    budget = LIMIT*CHUNK
    while True:
        require(cursor+3 <= len(data), 'Missing IPS terminator')
        address = data[cursor:cursor+3]
        cursor += 3
        if address == b'EOF':
            require(data[cursor:] != b'\xa9', 'ARM9-only entry requires runtime support')
            require(cursor == len(data), 'IPS resizing or extended trailer unsupported')
            return
        require(cursor+2 <= len(data), 'Short IPS record')
        length = int.from_bytes(data[cursor:cursor+2], 'big')
        cursor += 2
        if length:
            require(cursor+length <= len(data), 'Short IPS data')
            payload = data[cursor:cursor+length]
            cursor += length
        else:
            require(cursor+3 <= len(data), 'Short IPS run')
            length = int.from_bytes(data[cursor:cursor+2], 'big')
            require(length, 'Empty IPS run')
            payload = data[cursor+2:cursor+3]*length
            cursor += 3
        budget -= length
        require(budget >= 0, 'IPS data exceeds overlay budget')
        yield int.from_bytes(address, 'big'), payload


def from_pck(original, pack, output=None, *, native=False):
    with original.open('rb') as rom:
        size, h = identity(rom)
        data = pck_entry(pack, h)
        arm9, length, arm7 = struct.unpack_from('<I8xII', h, 0x20)
        require(arm9 >= 512 and length and arm9+length <= arm7 <= size, 'Invalid program layout')
        chunks = {}
        for at, payload in ips_records(data):
            require(arm9+length <= at and at+len(payload) <= arm7,
                    f'Entry extends outside the ROM overlay region at {at:#x}')
            while payload:
                index, col = divmod(at, CHUNK)
                if native:
                    require(allowed(h,index,size), 'Shared program chunk requires DS mode')
                lo, hi = window(h,index,size)
                require(lo <= col and col+min(CHUNK-col,len(payload)) <= hi, 'Shared program region')
                if index not in chunks:
                    require(len(chunks) < LIMIT, 'Over 10 MiB of changed chunks')
                    rom.seek(index*CHUNK)
                    before = rom.read(CHUNK)
                    require(len(before) == CHUNK, 'Short ROM chunk')
                    chunks[index] = before, bytearray(before)
                n = min(CHUNK-col, len(payload))
                chunks[index][1][col:col+n] = payload[:n]
                at += n
                payload = payload[n:]
        changes = [(i,a,b) for i,(a,b) in sorted(chunks.items()) if a != b]
        require(changes, 'No changed data')
        if output is None:
            return len(changes)
        return publish(original, output, size, h, changes)


def winter_repair(original, donor, output):
    """Use one data sector from a second local revision-zero White 2 dump."""
    index, col = divmod(0x0d95cc00, CHUNK)
    with original.open('rb') as rom, donor.open('rb') as src:
        size, h = identity(rom)
        _, other = identity(src)
        require(h[12:16] == b'IRDO' and h[30] == 0 and crc32(h) == 0xfed50896,
                'Expected the English White 2 revision-zero layout')
        require(h == other, 'Different donor header')
        require(allowed(h, index, size), 'Not an eligible game data chunk')
        rom.seek(index*CHUNK)
        before = rom.read(CHUNK)
        require(len(before) == CHUNK and crc32(before) == 0x365c6704,
                'No matching winter data fault in original')
        src.seek(index*CHUNK + col)
        sector = src.read(1024)
        after = before[:col] + sector + before[col+1024:]
        require(len(sector) == 1024 and crc32(after) == 0xddfb89fc,
                'Donor does not restore the tested winter data')
        return publish(original, output, size, h, [(index, before, after)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for action in ('build', 'verify', 'pck', 'check-pck', 'repair-white2'):
        cmd = sub.add_parser(action)
        cmd.add_argument('original', type=Path)
        if action == 'repair-white2':
            cmd.add_argument('donor', type=Path)
        if action == 'build':
            cmd.add_argument('edited', type=Path)
        if action in ('pck', 'check-pck'):
            cmd.add_argument('pack', type=Path)
            cmd.add_argument('--native', action='store_true', help='Check native DSi eligibility')
        if action != 'check-pck':
            cmd.add_argument('cache', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'build':
            chunks = build(args.original, args.edited, args.cache)
        elif args.command == 'repair-white2':
            chunks = winter_repair(args.original, args.donor, args.cache)
        elif args.command == 'verify':
            chunks = verify(args.original, args.cache)
        else:
            chunks = from_pck(args.original, args.pack, getattr(args, 'cache', None), native=args.native)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    verb = 'Eligible' if args.command == 'check-pck' else 'Verified'
    print(f'{verb} {chunks} replacement chunks ({chunks*16} KiB)')
