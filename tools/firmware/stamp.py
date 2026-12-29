"""Identify compact XuluDisk builds after DLDI patching."""
import sys
import zlib
from pathlib import Path
from struct import pack, unpack_from

# Reserved NTR header bytes outside the logo and header CRC.
MAGIC = b"XULUDISK" + pack("<I", 1)
LIMIT = 6 * 0x20000


def stamp(image):
    if not 0x200 <= len(image) <= LIMIT or image[0x12] != 0 or \
            unpack_from("<II", image, 0x80) != (len(image), 0x200):
        raise ValueError("Expected a compact NTR image fitting six allocations")
    if any(image[0x170:0x180]):
        raise ValueError("XuluDisk marker area occupied")
    data = image[:0x170] + MAGIC + image[0x180:]
    crc = zlib.crc32(data.ljust(LIMIT - 4, b"\xff"))
    return data[:0x17c] + pack("<I", crc) + data[0x17c:]


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_bytes(stamp(path.read_bytes()))
