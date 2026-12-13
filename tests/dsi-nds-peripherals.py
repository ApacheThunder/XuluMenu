#!/usr/bin/env python3
"""Verify the ARM7 DS sound and touch setup over a mocked DSi SPI bus."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP

VRAM, STOP = 0x06020000, 0x0603F000
SPI, SPI_DATA, SOUND, SOUND_EXT = 0x040001C0, 0x040001C2, 0x04000500, 0x04004700
SCFG_EXT, GPIO = 0x04004008, 0x04004C00


def exercise(code, entry, stalled=False, power=0x0e, scfg=0x93fffb06):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(VRAM, 0x20000)
    cpu.mem_map(0x04000000, 0x5000)
    cpu.mem_write(VRAM, code)
    cpu.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    clock, spi_bytes, config = [], [], []
    cpu.mem_write(GPIO, b"\x20\x01")
    cpu.mem_write(SCFG_EXT, struct.pack("<I", scfg))
    if stalled:
        cpu.mem_write(SPI, b"\x80\0")

    def write(e, _, address, size, value, context):
        if address == SOUND_EXT:
            clock.append(value)
        elif address == SCFG_EXT:
            config.append(value)
        else:
            control, = struct.unpack("<H", e.mem_read(SPI, 2))
            spi_bytes.append((control, value))

    def read(e, _, address, size, value, context):
        if spi_bytes[-2:] == [(0x8a00, 5), (0x8200, 0)]:
            reply = 0x18
        else:
            assert spi_bytes[-2:] == [(0x8802, 0x80), (0x8002, 0)], spi_bytes[-2:]
            reply = power
        e.mem_write(address, bytes([reply, 0]))

    for address in (SPI_DATA, SOUND_EXT, SCFG_EXT):
        cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=address, end=address)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=SPI_DATA, end=SPI_DATA)
    cpu.emu_start(entry | 1, STOP, count=100_000)
    assert cpu.reg_read(UC_ARM_REG_PC) == STOP
    assert clock == [0, 0x8008]
    assert config == ([scfg & ~6] if scfg & 0x80000000 and scfg & 6 else [])
    assert cpu.mem_read(GPIO, 2) == b"\xa0\x81"
    assert cpu.mem_read(SPI, 2) == b"\0\0"
    assert cpu.mem_read(SOUND, 2) == b"\x7f\x80"
    if stalled:
        assert not spi_bytes
        return
    assert spi_bytes[:6] == [(0x8a00, 0), (0x8200, 0), (0x8a00, 0x7e),
                            (0x8200, 0xd4), (0x8a00, 0x80), (0x8200, 0)]
    assert [(0x8a00, 0x40), (0x8200, 0xd4)] == spi_bytes[14:16]
    assert [(kind, value) for kind, value in spi_bytes if kind & 0x200][-8:] == [
        (0x8a00, 5), (0x8200, 0), (0x8a00, 4), (0x8200, 0x98),
        (0x8a00, 0), (0x8200, 0xff), (0x8a00, 10), (0x8200, 0)]
    expected_power = [(0x8802, 0x80), (0x8002, 0)]
    if power != 0xff:
        expected_power += [(0x8802, 0), (0x8002, 0x0d)]
    assert [(kind, value) for kind, value in spi_bytes if not kind & 0x200] == expected_power


if __name__ == "__main__":
    elf, binary = sys.argv[1:3]
    rows = subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
    entry = next(int(row.split()[0], 16) for row in rows
                 if row.endswith(" T prepare_dsi_nds_peripherals"))
    code = Path(binary).read_bytes()
    exercise(code, entry)
    exercise(code, entry, stalled=True)
    exercise(code, entry, power=0xff)
    exercise(code, entry, scfg=0x13fffb06)
    exercise(code, entry, scfg=0x93fffb00)
    print("DS sound routing, touch mode, amplifier setup and bounded SPI cleanup passed.")
