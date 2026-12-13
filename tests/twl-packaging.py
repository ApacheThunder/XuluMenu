#!/usr/bin/env python3
"""Check that the standalone DSi build carries both extended ELF segments."""
from pathlib import Path
from struct import unpack_from
import sys

rom = Path(sys.argv[1]).read_bytes()
assert rom[0x12] & 2, "Expected a TWL unit code"
assert unpack_from("<I", rom, 0x84)[0] >= 0x1000
offset, entry, load, size = unpack_from("<4I", rom, 0x20)
assert entry - load == 0x800 and size > 0x800, "Expected standard DSi ARM9 entry"
assert not any(rom[offset:offset + 0x800]), "Expected a quiet ARM9 prefix"
for name, path, field, load in (
    ("ARM9i", sys.argv[2], 0x1c0, 0x02400000),
    ("ARM7i", sys.argv[3], 0x1d0, 0x02e80000),
):
    elf = Path(path).read_bytes()
    assert elf[:6] == b"\x7fELF\x01\x01"
    ph = unpack_from("<I", elf, 28)[0]
    stride, count = unpack_from("<HH", elf, 42)
    segments = [unpack_from("<8I", elf, ph + i * stride) for i in range(count)]
    _, source, _, _, size, _, _, _ = next(s for s in segments if s[0] == 1 and s[3] == load and s[4])
    offset, _, target, packed_size = unpack_from("<4I", rom, field)
    assert (target, packed_size) == (load, size), name
    assert offset >= 0x1000 and offset + size <= len(rom), name
    assert rom[offset:offset + size] == elf[source:source + size], name
    print(f"{name}: verified {size} bytes")
