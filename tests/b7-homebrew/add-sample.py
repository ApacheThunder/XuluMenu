"""Append the test data at a known ROM offset, outside both executable images."""
from pathlib import Path
import struct
import sys

path = Path(sys.argv[1])
image = bytearray(path.read_bytes())
offset = 0x40000
assert len(image) <= offset, "probe grew past its sample offset"
image.extend(bytes(offset - len(image)))
image.extend(struct.pack("<128I", *(0x58374C55 ^ (i * 0x1020305) for i in range(128))))
struct.pack_into("<I", image, 0x80, len(image))
image[0x14] = 2  # smallest header capacity covering the sample
crc = 0xFFFF
for b in image[:0x15e]:
    crc ^= b
    for _ in range(8):
        crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
struct.pack_into("<H", image, 0x15e, crc)
path.write_bytes(image)
