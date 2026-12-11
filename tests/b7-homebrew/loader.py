#!/usr/bin/env python3
"""Exercise the compiled ARM7 B7 activation after a mocked FAT sample."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_PC

BASE, CTRL, FIFO = 0x06020000, 0x040001a4, 0x04100010
SLOT, STOP = 0x340000, BASE + 0x1a000
EXPECTED = [
    ("c107000000000000", 0xaf000000),
    ("c108340000000000", 0xaf000000),
    ("c109000000000000", 0xaf000000),
    ("c10fb40000000000", 0xaf000000),
    ("b700008000000000", 0xb11802fe),
]


def replay(code, syms, slot, wrong=False):
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(BASE, 0x20000)
    u.mem_map(0x04000000, 0x1000)
    u.mem_map(0x04100000, 0x1000)
    u.mem_write(BASE, code)
    sample = bytes((i * 3 + 7) % 256 for i in range(512))
    commands = []
    reply = b""
    cursor = 0
    sampled = False

    def fat(e, address, size, data):
        nonlocal sampled
        assert not sampled and not commands
        assert (e.reg_read(UC_ARM_REG_R1), e.reg_read(UC_ARM_REG_R2),
                e.reg_read(UC_ARM_REG_R3)) == (0xfd, 0x8000, 512)
        e.mem_write(e.reg_read(UC_ARM_REG_R0), sample)
        sampled = True
        e.reg_write(UC_ARM_REG_R0, len(sample))
        e.reg_write(UC_ARM_REG_PC, e.reg_read(UC_ARM_REG_LR))

    def send(e, access, address, size, value, data):
        nonlocal reply, cursor
        assert sampled and cursor == len(reply)
        frame = bytes(e.mem_read(CTRL + 4, 8))
        commands.append((frame.hex(), value))
        cursor = 0
        reply = bytes(4) if frame[0] != 0xb7 else (b"\x00" + sample[1:] if wrong else sample)

    def receive(e, access, address, size, value, data):
        nonlocal cursor
        if address == CTRL:
            e.mem_write(CTRL, struct.pack("<I", 0x80800000 if cursor < len(reply) else 0))
        else:
            assert cursor + 4 <= len(reply)
            e.mem_write(FIFO, reply[cursor:cursor + 4])
            cursor += 4

    u.hook_add(UC_HOOK_CODE, fat, begin=syms["fileRead"], end=syms["fileRead"])
    u.hook_add(UC_HOOK_MEM_WRITE, send, begin=CTRL, end=CTRL + 3)
    u.hook_add(UC_HOOK_MEM_READ, receive, begin=CTRL, end=CTRL + 3)
    u.hook_add(UC_HOOK_MEM_READ, receive, begin=FIFO, end=FIFO + 3)
    u.reg_write(UC_ARM_REG_R0, slot)
    u.reg_write(UC_ARM_REG_R1, 0xfd)
    u.reg_write(UC_ARM_REG_SP, BASE + 0x1f800)
    u.reg_write(UC_ARM_REG_LR, STOP | 1)
    u.emu_start(syms["activate_homebrew_b7"] | 1, STOP, count=50000)
    assert commands == (EXPECTED if slot == SLOT else []), commands
    assert u.reg_read(UC_ARM_REG_R0) == (slot == SLOT and not wrong)


if __name__ == "__main__":
    elf, binary = sys.argv[1:3]
    syms = {parts[2]: int(parts[0], 16)
            for line in subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
            if len(parts := line.split()) == 3}
    assert syms["homebrewB7Slot"] - syms["_start"] == 48
    code = Path(binary).read_bytes()
    replay(code, syms, SLOT)
    replay(code, syms, SLOT, wrong=True)
    replay(code, syms, SLOT + 512)
    print("Homebrew B7 commands matched stock timing, bad slots and mismatches rejected.")
