#!/usr/bin/env python3
"""Exercise the compiled ARM9 SRAM stripe writer against Slot-1 MMIO."""
import struct
import subprocess
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP,
                               UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)

ROMCTRL, COMMAND, FIFO = 0x040001a4, 0x040001a8, 0x04100010
WORK, STOP = 0x02380000, 0x023ff000
FIRST = bytes.fromhex("87 08 00 00 00 00 4d 00")
REST = bytes.fromhex("7e 00 4b 00 7e 00 44 00")
WORDS = [0x7e | ((i ^ 0x55) << 16) for i in range(125)] + [0] * 3


def exercise(base, image, entry, fail):
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(0x02000000, 0x400000)
    u.mem_map(0x04000000, 0x1000)
    u.mem_map(0x04100000, 0x1000)
    u.mem_write(base, image)
    u.mem_write(WORK, FIRST + REST + struct.pack("<128I", *WORDS))
    for r, v in ((UC_ARM_REG_R0, WORK), (UC_ARM_REG_R1, WORK + 8),
                 (UC_ARM_REG_R2, WORK + 16), (UC_ARM_REG_R3, WORK + 528),
                 (UC_ARM_REG_LR, STOP), (UC_ARM_REG_SP, STOP - 0x100)):
        u.reg_write(r, v)

    phase, remaining, drain = 0, 0, 0
    sent, events = [], []

    def on_write(e, _, addr, size, value, _context):
        nonlocal phase, remaining
        if addr == ROMCTRL:
            assert size == 4 and not remaining and not drain
            if phase == 0:
                assert value == 0xaf000000 and e.mem_read(COMMAND, 8) == FIRST
                phase, remaining = 1, int(fail != "reply")
            else:
                assert phase == 1 and value == 0xe9000000 and e.mem_read(COMMAND, 8) == REST
                phase, remaining = 2, 17 if fail == "short" else 128
            events.append(("start", phase))
        elif addr == COMMAND and phase == 1 and value == REST[0]:
            assert not remaining
            # Stock sets up the next command immediately after the
            # reply, before it would wait for the prior busy tail.
            assert drain > 0
            events.append(("prepared", phase))
        elif addr == FIFO:
            assert phase == 2 and remaining and size == 4
            sent.append(value)
            remaining -= 1

    def on_read(e, _, addr, _size, _value, _context):
        nonlocal remaining, drain
        if addr == ROMCTRL:
            status = 0x80800000 if remaining else 0x80000000 if drain else 0
            if drain and not remaining:
                drain -= 1
            e.mem_write(addr, struct.pack("<I", status))
        else:
            assert phase == 1 and remaining == 1
            remaining = 0
            drain = 3
            e.mem_write(addr, struct.pack("<I", 0xffffff00))
            events.append(("reply", phase))

    u.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=ROMCTRL, end=COMMAND + 7)
    u.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=FIFO, end=FIFO)
    u.hook_add(UC_HOOK_MEM_READ, on_read, begin=ROMCTRL, end=ROMCTRL)
    u.hook_add(UC_HOOK_MEM_READ, on_read, begin=FIFO, end=FIFO)
    u.emu_start(entry, STOP, count=100_000)
    assert u.reg_read(UC_ARM_REG_PC) == STOP
    assert u.reg_read(UC_ARM_REG_R0) == int(fail is None)
    if fail == "reply":
        assert events == [("start", 1)] and not sent
    else:
        assert events == [("start", 1), ("reply", 1), ("prepared", 1), ("start", 2)]
        assert sent == WORDS[:17 if fail else 128]
    assert struct.unpack("<I", u.mem_read(WORK + 528, 4))[0] == (0 if fail else 0xffffff00)


if __name__ == "__main__":
    elf, nds = sys.argv[1:]
    nm = subprocess.check_output(["arm-none-eabi-nm", elf], text=True)
    entry = next(int(line.split()[0], 16) for line in nm.splitlines()
                 if line.endswith(" T xulu_card_write_sram_stripe"))
    rom = Path(nds).read_bytes()
    offset, _, base, length = struct.unpack_from("<4I", rom, 0x20)
    for failure in (None, "reply", "short"):
        exercise(base, rom[offset:offset + length], entry, failure)
    print("ARM9 SRAM stripe: immediate 87/7E setup, busy drain, exact FIFO and short-transfer handling passed.")
