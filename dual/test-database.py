"""Build one private, disposable IREO test selection for the emulator.

Use only in an isolated synthetic cart. The marker occupies a retired startup
word in the verified test build. Never install this database on a real cart.
"""
from pathlib import Path
import struct
import sys
import zlib


def words(*values):
    return struct.pack('<' + 'I' * len(values), *values)


def generate(rom, out):
    with rom.open('rb') as f:
        header = f.read(512)
    if header[12:16] != b'IREO' or zlib.crc32(header) != 0x71b3e329:
        raise ValueError("Expected the English Black 2 test fixture")
    crc = zlib.crc32(header) ^ 0xffffffff
    record = b'Test'.ljust(8, b'\0') + words(1) + bytes(32)
    code = words(0x02004960, 0x513ba11e)
    record += words(4) + b'V\0\0\0' + words(2) + code
    game = header[12:16] + words(crc)
    index = game + words(288, 0) + bytes(16)
    database = b'R4 CheatCode'.ljust(256,b'\0') + index + record
    digest = zlib.crc32(b'V'.ljust(192,b'\0') + struct.pack('<HHH',0,1,0),
                        zlib.crc32(code))
    cfg = words(0x31524158) + game + words(digest,1) + bytes(124)
    out.mkdir()
    (out / 'usercheat.dat').write_bytes(database)
    (out / f'AR{crc:08X}.CFG').write_bytes(cfg + words(zlib.crc32(cfg)))


if __name__ == '__main__':
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
