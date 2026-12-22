"""Read-only replay of extracted stock DSGBAFLS FAT16 images with the menu's C code."""
import ctypes as ct
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile


def check(lib, path):
    with path.open('rb') as image:
        def read(lba, size):
            image.seek(lba * 512)
            data = image.read(size)
            if len(data) != size:
                raise ValueError(f"Short read at sector {lba}")
            return data

        @ct.CFUNCTYPE(ct.c_bool, ct.c_void_p, ct.c_uint32, ct.c_void_p)
        def sector(ctx, lba, target):
            try:
                ct.memmove(target, read(lba, 512), 512)
                return True
            except (ValueError, OSError):
                return False

        def entries(data):
            for pos in range(0, len(data), 32):
                entry = data[pos:pos+32]
                if not entry[0]:
                    break
                if entry[0] in (0xe5, 46) or entry[11] & 8:
                    continue
                yield entry[:11].upper(), *struct.unpack_from('<HI', entry, 26)

        b = read(0, 512)
        size, spc, reserved, fats, count = struct.unpack_from('<HBHBH', b, 11)
        if (b[3:11] != b'DSGBAFLS' or b[54:62] != b'FAT16   ' or
                (size, spc, fats, count) != (512, 128, 2, 2048)):
            raise ValueError('Expected a stock FAT16 capture with 64 KiB clusters')
        length = struct.unpack_from('<H', b, 22)[0]
        root = reserved + fats * length
        base = root + count // 16
        files = list(entries(read(root, count * 32)))
        for name, first, _ in files.copy():
            if name == b'DSYSTEM    ':
                if not 2 <= first < length * 256:
                    raise ValueError('DSYSTEM outside the FAT')
                files.extend(entries(read(base + (first-2)*spc, spc*512)))
        database = Path('fat:/dsystem/savetype.sdb')
        if database.exists():
            database.unlink()
        chains = 0
        for name, first, size in files:
            if not size or name[8:] not in (b'NDS', b'DAT', b'SDB', b'SAV'):
                continue
            out = ct.create_string_buffer(128)
            rc = lib.nrio_check_launch_chain(sector, None, None, first, size, out)
            if rc:
                raise ValueError(f'Chain rejected for {name!r}, status {rc}')
            chains += 1
            if name == b'SAVETYPESDB':
                if size > spc*512 or size % 8:
                    raise ValueError('Expected single-cluster database')
                database.write_bytes(read(base + (first-2)*spc, size))
        selectors = {}
        if database.exists():
            for code, value in struct.iter_unpack('<4sI', database.read_bytes()):
                if value <= 4 and code.isalnum():
                    selectors.setdefault(code, value)
            for code, value in selectors.items():
                if not value and code in (b'AZEJ', b'AZEK'):
                    value = 4
                if lib.xulu_save_type(code) != value:
                    raise ValueError(f'Selector mismatch for {code!r}')
        print(path.parent.name, chains, 'file chains,', len(selectors), 'first-match selectors')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('Supply extracted FAT image paths')
    paths = [Path(arg).resolve() for arg in sys.argv[1:]]
    src = Path(__file__).resolve().parents[1] / 'arm9/source/native'
    with tempfile.TemporaryDirectory() as directory:
        here = Path.cwd()
        try:
            os.chdir(directory)
            Path('fat:/dsystem').mkdir(parents=True)
            subprocess.run(['cc', '-Wall', '-Werror', '-O2', '-shared', '-fPIC',
                            src/'launch-check.c', src/'save-type.c', '-o', 'archive.so'], check=True)
            for path in paths:
                check(ct.CDLL('./archive.so'), path)
        finally:
            os.chdir(here)
