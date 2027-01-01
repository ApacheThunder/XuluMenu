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


def exercise(code, entry, stalled=False, power=0x0e, scfg=0x93fffb06,
             mode=0x83, fault=None):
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

    # Emulate BPTWL separately from the existing DS sound/power SPI.
    data, control = 0x04004500, 0x04004501
    transactions, bus, writes = [], [], []
    state = mode
    status = 0x80 if fault=='busy' else 0

    def pm_write(e, _, address, size, command, context):
        nonlocal status, state
        assert size==1 and not status & 0x80
        value=e.mem_read(data,1)[0]
        if command==0xc5:
            transactions.append(tuple(bus))
            bus.clear()
            status=0
            return
        if fault=='timeout':
            status=0x80
            return
        if fault=='nack':
            status=0
            return
        status=0x10
        if command==0xe0:
            assert bus==[0x4a,0x12,0x4b]
            e.mem_write(data,bytes([state]))
            status=0
            return
        assert command==(0xc2 if not bus or value==0x4b else 0xc0)
        bus.append(value)
        if len(bus)==3 and command==0xc0:
            assert bus[:2]==[0x4a,0x12] and value==mode & ~1
            writes.append(value)
            if fault!='ignore' or len(writes)>1: state=value

    def pm_read(e, *_):
        e.mem_write(control,bytes([status]))

    cpu.hook_add(UC_HOOK_MEM_WRITE,pm_write,begin=control,end=control)
    cpu.hook_add(UC_HOOK_MEM_READ,pm_read,begin=control,end=control)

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
    cpu.emu_start(entry | 1, STOP, count=200_000)
    assert cpu.reg_read(UC_ARM_REG_PC) == STOP
    assert not bus
    if fault in ('busy','timeout','nack'):
        assert not writes and state==mode
    elif mode==0xff or not mode&1:
        assert not writes and state==mode and len(transactions)==1
    else:
        assert writes==[mode & ~1]*(2 if fault=='ignore' else 1)
        assert state==mode & ~1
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
    for mode in (0,1,2,3,0x80,0x81,0x83,0xff):
        exercise(code,entry,mode=mode)
    for fault in ('busy','timeout','nack','ignore'):
        exercise(code,entry,fault=fault)
    print("PASS hardware power mode, untouched volume bits, bounded retry and bus faults")
    print("DS sound routing, touch mode, amplifier setup and bounded SPI cleanup passed.")
