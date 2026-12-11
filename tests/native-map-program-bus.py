#!/usr/bin/env python3
"""Compare original and compiled map programming on a mock Slot-1 bus."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1
from unicorn.arm_const import UC_ARM_REG_R2, UC_ARM_REG_SP

BASE, CTRL, CMD, FIFO = 0x02000000, 0x040001a4, 0x040001a8, 0x04100010
STOP, SCRATCH, SLOT = 0x023f0000, 0x022b0000, 0x300000
PAGE = bytes((i * 23 + i // 512) & 255 for i in range(2048))


def launch(image, symbols=None, stack_byte=0):
    offset, _, address, size = struct.unpack_from("<4I", image, 0x20)
    assert address == BASE
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for addr, length in ((BASE, 0x400000), (0x02ff0000, 0x4000),
                         (0x04000000, 0x1000), (0x04100000, 0x1000)):
        cpu.mem_map(addr, length)
    cpu.mem_write(BASE, image[offset:offset + size])
    cpu.mem_write(SCRATCH, PAGE + b"\0")
    cpu.mem_write(STOP - 0x300, bytes([stack_byte]) * 0x300)
    frames, spare, sectors = [], bytearray(), []
    remaining = 0
    writing = False

    def control(e, _, addr, size, value, __):
        nonlocal remaining, writing
        assert remaining == 0
        frame = bytes(e.mem_read(CMD, 8))
        writing = frame[0] == 0xd3
        remaining = 128 if writing else 1
        if writing:
            sectors.append(bytearray(frame[7:8]))
        if frame[:2] == b"\xd1\x44":
            spare.extend(frame[2:6])
            frame = frame[:2] + bytes(4) + frame[6:]
        if writing:
            # D3 only consumes byte 7 here. Other bytes are leftovers from
            # D155, which don't participate in the data payload.
            frame = frame[:2] + bytes(5) + frame[7:]
        frames.append((frame, value))

    def read(e, _, addr, size, value, __):
        nonlocal remaining
        if addr == CTRL:
            e.mem_write(addr, struct.pack("<I", 0x80800000 if remaining else 0))
        else:
            assert remaining and not writing
            remaining -= 1
            e.mem_write(addr, b"\x80" * 4)

    def write(e, _, addr, size, value, __):
        nonlocal remaining
        assert remaining and writing
        remaining -= 1
        sectors[-1].extend(struct.pack("<I", value))

    for flag, f, addr in ((UC_HOOK_MEM_WRITE, control, CTRL), (UC_HOOK_MEM_WRITE, write, FIFO),
                          (UC_HOOK_MEM_READ, read, CTRL), (UC_HOOK_MEM_READ, read, FIFO)):
        cpu.hook_add(flag, f, begin=addr, end=addr)

    def call(pc, r0, r1=0, r2=0):
        for reg, value in ((UC_ARM_REG_SP, STOP - 0x100), (UC_ARM_REG_LR, STOP),
                           (UC_ARM_REG_R0, r0), (UC_ARM_REG_R1, r1), (UC_ARM_REG_R2, r2)):
            cpu.reg_write(reg, value)
        cpu.emu_start(pc, STOP, count=1000000)
        assert cpu.reg_read(UC_ARM_REG_PC) == STOP and remaining == 0
        return cpu.reg_read(UC_ARM_REG_R0)

    if symbols is None:
        call(0x02005f1c, SLOT, SCRATCH, len(PAGE))
    else:
        call(symbols["nrio_use_stock_map_transfers"], 1)
        assert call(symbols["write_slot_page"], 0, SLOT, SCRATCH) == 1
    assert len(sectors) == 4 and all(len(s) == 513 for s in sectors)
    assert b"".join(s[:512] for s in sectors) == PAGE
    return frames, spare


if __name__ == "__main__":
    stock, elf, xulu = (Path(p) for p in sys.argv[1:4])
    stock = stock.read_bytes()
    assert hashlib.sha256(stock).hexdigest() == (
        "e6570e7fe26bebb924993853980c5061cdab4b6cc9eb66027324631e53c270a1")
    symbols = {}
    for line in subprocess.check_output(["readelf", "-sW", str(elf)], text=True).splitlines():
        fields = line.split()
        if len(fields) == 8 and fields[0][0].isdigit():
            symbols[fields[-1]] = int(fields[1], 16)
    expected, old_spare = launch(stock, stack_byte=0x11)
    assert old_spare == bytes([0x11]) * 64
    assert launch(stock, stack_byte=0x77)[1] == bytes([0x77]) * 64
    actual, new_spare = launch(xulu.read_bytes(), symbols)
    assert new_spare == b"\xff" * 64
    assert actual == expected, (actual, expected)
    print("Stock and XuluMenu map program frames, ROMCTRL, and all 2048 data bytes match.")
    print("Stock's spare depends on stack contents. XuluMenu explicitly leaves it erased.")
