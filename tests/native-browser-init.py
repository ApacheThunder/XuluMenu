#!/usr/bin/env python3
"""Replay XuluMenu's optional native cold-browser prelude from the linked ROM."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

AUX, CONTROL, COMMAND, EXMEM = 0x040001a1, 0x040001a4, 0x040001a8, 0x04000204
FIFO, STOP = 0x04100010, 0x023ff000
STOCK = [bytes.fromhex(frame) for frame in
         ("8600000000000000", "c10fb40000000000", "c110cf0000000000")]


def replay(rom, entry, owner, stop_after):
    off, _, base, size = struct.unpack_from("<4I", rom, 0x20)
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, length in ((0x02000000, 0x400000), (0x02ff0000, 0x4000),
                            (0x04000000, 0x1000), (0x04100000, 0x1000)):
        u.mem_map(address, length)
    u.mem_write(base, rom[off:off + size])
    u.mem_write(EXMEM, struct.pack("<H", owner))
    u.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    u.reg_write(UC_ARM_REG_LR, STOP)
    ready = False
    events = []

    def write(e, _, addr, width, timing, _opaque):
        nonlocal ready
        assert addr == CONTROL and width == 4 and timing == 0xaf000000 and not ready
        assert not int.from_bytes(e.mem_read(EXMEM, 2), "little") & 0x800
        assert e.mem_read(AUX, 1) == b"\xc0"
        events.append(bytes(e.mem_read(COMMAND, 8)))
        ready = len(events) != stop_after

    def read(e, _, addr, width, _value, _ctx):
        nonlocal ready
        assert width == 4
        if addr == FIFO:
            assert ready
            ready = False
            value = 0xffffff00
        else:
            value = 0x80800000 if ready else 0
        e.mem_write(addr, struct.pack("<I", value))

    u.hook_add(UC_HOOK_MEM_WRITE, write, begin=CONTROL, end=CONTROL)
    u.hook_add(UC_HOOK_MEM_READ, read, begin=CONTROL, end=CONTROL)
    u.hook_add(UC_HOOK_MEM_READ, read, begin=FIFO, end=FIFO)
    u.emu_start(entry, STOP, count=10_000)
    assert u.reg_read(UC_ARM_REG_PC) == STOP
    assert u.reg_read(UC_ARM_REG_R0) == int(stop_after is None)
    assert events == STOCK[:stop_after]
    assert struct.unpack("<H", u.mem_read(EXMEM, 2))[0] == owner


if __name__ == "__main__":
    elf, nds = sys.argv[1:]
    rows = subprocess.check_output(["readelf", "-sW", elf], text=True).splitlines()
    entry = next(int(row.split()[1], 16) for row in rows if row.endswith(" xulu_stock_browser_init"))
    rom = Path(nds).read_bytes()
    for owner in (0xe080, 0xe880):
        for failure in (None, 1, 2, 3):
            replay(rom, entry, owner, failure)
    print("Linked XuluMenu matches the stock startup commands and restores Slot-1 ownership on success and failure.")
