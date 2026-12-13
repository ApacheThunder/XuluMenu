#!/usr/bin/env python3
"""Replay the compiled N-Card TWL staging loader with a local ROM fixture."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

VRAM, STAGE, DATA, STOP = 0x06020000, 0x02600000, 0x02602000, 0x0603e000
IO, CTRL, FIFO = 0x04000000, 0x040001a4, 0x04100010


def checksum(data):
    h = 2166136261
    for b in data:
        h = ((h ^ b) * 16777619) & 0xffffffff
    return h


def replay(loader, sym, rom, bad_sample=False, damaged_stage=False, bad_layout=False, enhanced=True):
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for addr, length in ((VRAM, 0x20000), (0x02000000, 0x1000000),
                         (0x037f8000, 0x18000), (IO, 0x2000), (0x04100000, 0x1000)):
        u.mem_map(addr, length)
    u.mem_write(VRAM, loader)
    header = bytearray(rom[:0x1000])
    if bad_layout:
        struct.pack_into("<I", header, 0x1c8 if enhanced else 0x28, DATA if enhanced else 0x02400000)
    fields = (0x20, 0x30, 0x1c0, 0x1d0) if enhanced else (0x20, 0x30)
    segments = [struct.unpack_from("<4I", header, at) for at in fields]
    late = segments[2][0] & ~511 if enhanced else 0x8000
    raw_sample = rom[late:late + 512]
    images = [rom[at:at + size] for at, _, _, size in segments]
    hashes = [checksum(data) for data in images] + [0] * (4 - len(images))
    u.mem_write(STAGE, bytes(header) + raw_sample +
                struct.pack("<7I", len(rom), late, *hashes, 0x5854574c))
    cursor = DATA
    for i, data in enumerate(images):
        if i == len(images) - 1 and damaged_stage:
            data = bytes([data[0] ^ 1]) + data[1:]
        u.mem_write(cursor, data)
        cursor = (cursor + len(data) + 3) & ~3
    for name, value in (("retailSlot", 0x300000), ("retailSize", len(rom)),
                        ("retailHeaderHash", checksum(header[:0x160])),
                        ("dsiMode", 1 if enhanced else 2)):
        u.mem_write(sym[name], struct.pack("<I", value))

    commands = []
    fifo = b""
    count = 0

    def send(e, _, address, size, value, data):
        nonlocal fifo, count
        frame = bytes(e.mem_read(CTRL + 4, 8))
        assert count == len(fifo)
        commands.append((frame, value))
        count = 0
        if frame[0] == 0xc1:
            assert frame == bytes.fromhex("c10fb40000000000") and value == 0xaf000000
            fifo = bytes(4)
        else:
            assert frame[0] == 0xb7 and int.from_bytes(frame[1:5], "big") == late
            assert value == 0xb11802fe
            fifo = bytes([raw_sample[0] ^ 1]) + raw_sample[1:] if bad_sample else raw_sample

    def receive(e, _, address, size, value, data):
        nonlocal count
        if address == CTRL:
            e.mem_write(CTRL, struct.pack("<I", 0x80800000 if count < len(fifo) else 0))
        else:
            assert count + 4 <= len(fifo)
            e.mem_write(FIFO, fifo[count:count + 4])
            count += 4

    u.hook_add(UC_HOOK_MEM_WRITE, send, begin=CTRL, end=CTRL + 3)
    u.hook_add(UC_HOOK_MEM_READ, receive, begin=CTRL, end=CTRL + 3)
    u.hook_add(UC_HOOK_MEM_READ, receive, begin=FIFO, end=FIFO + 3)
    u.reg_write(UC_ARM_REG_SP, 0x06037700)
    u.reg_write(UC_ARM_REG_LR, STOP | 1)
    u.emu_start(sym["load_native_twl"] | 1, STOP, count=40_000_000)
    assert u.reg_read(UC_ARM_REG_PC) == STOP
    result = 0x12 if bad_layout else 0x11 if bad_sample else 0x13 if damaged_stage else 0
    assert u.reg_read(UC_ARM_REG_R0) == result
    assert len(commands) == (0 if bad_layout else 2)
    if result:
        assert u.mem_read(segments[0][2], 64) == bytes(64), "Must fail before copying"
    else:
        for (_, _, target, size), data in zip(segments, images):
            assert u.mem_read(target, size) == data
        assert u.mem_read(0x02fffff4, 4) == struct.pack("<I", segments[0][1])
        assert u.mem_read(0x02fffe34, 4) == struct.pack("<I", segments[1][1])
        assert u.mem_read(0x02fffe60, 4) == struct.pack("<I", 0xb11802fe)
        if enhanced:
            assert u.mem_read(0x02ffe060, 4) == struct.pack("<I", 0xb11802fe)
        else:
            assert u.mem_read(0x027ffe24, 4) == struct.pack("<I", segments[0][1])
            assert u.mem_read(0x027ffe34, 4) == struct.pack("<I", segments[1][1])
        assert u.mem_read(STAGE, 4) == bytes(4)


def replay_entries(loader, sym, rom):
    arm9_entry = struct.unpack_from("<I", rom, 0x24)[0]
    arm7_entry = struct.unpack_from("<I", rom, 0x34)[0]
    flag = 0x02fffdfb
    header_arm9 = 0x02fffe24

    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size in ((VRAM, 0x20000), (0x02ffd000, 0x3000),
                       (0x02000000, 0x400000), (IO, 0x2000)):
        u.mem_map(base, size)
    u.mem_write(VRAM, loader)
    u.mem_write(0x02fffff4, struct.pack("<I", arm9_entry))
    u.mem_write(0x02fffe34, struct.pack("<I", arm7_entry))
    u.reg_write(UC_ARM_REG_SP, 0x06037700)
    vcount_reads = 0

    def vcount(e, access, address, size, value, data):
        nonlocal vcount_reads
        e.mem_write(address, struct.pack("<H", 191 if vcount_reads == 0 else 0))
        vcount_reads += 1

    u.hook_add(UC_HOOK_MEM_READ, vcount, begin=IO + 6, end=IO + 7)
    u.emu_start(sym["startBinary_ARM7"] | 1, arm7_entry, count=10000)
    assert u.reg_read(UC_ARM_REG_PC) == arm7_entry
    assert u.mem_read(flag, 1) == b"\x01"
    assert u.mem_read(header_arm9, 4) == struct.pack("<I", arm9_entry)

    # Exercise the ARM9 stub independently with ARM7's ready signal.
    u.mem_write(flag, b"\xff")

    def signal(e, access, address, size, value, data):
        assert e.mem_read(flag, 1) == b"\x00"
        e.mem_write(flag, b"\x01")

    u.hook_add(UC_HOOK_MEM_READ, signal, begin=flag, end=flag)
    u.emu_start(sym["startTwl_ARM9"], arm9_entry, count=10000)
    assert u.reg_read(UC_ARM_REG_PC) == arm9_entry


def replay_ds_mirror(loader, sym, scfg):
    """ARM9 switches only the RAM limit and resumes from low boot RAM."""
    stub = 0x023fd000
    entry = 0x02010000
    old_flag, ds_flag, scfg_ext = 0x02fffdfb, 0x023ffdfb, 0x04004008
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size in ((0x02000000, 0x400000), (0x02fff000, 0x1000), (IO, 0x5000)):
        u.mem_map(base, size)

    offset = sym["startDsFromTwl_ARM9"] - VRAM
    end = sym["startTwl_ARM9_end"] - VRAM
    u.mem_write(stub, loader[offset:end])
    u.mem_write(scfg_ext, struct.pack("<I", scfg))
    u.mem_write(0x023ffe24, struct.pack("<I", entry))
    signals = []

    def signal(e, _, address, size, value, data):
        assert e.mem_read(address, 1) == b"\x00"
        signals.append(address)
        e.mem_write(address, b"\x25" if address == old_flag else b"\x01")

    for flag in (old_flag, ds_flag):
        u.hook_add(UC_HOOK_MEM_READ, signal, begin=flag, end=flag)
    u.emu_start(stub, entry, count=10000)
    assert u.reg_read(UC_ARM_REG_PC) == entry
    assert signals == [old_flag, ds_flag]
    assert u.mem_read(0x04000247, 1) == b"\x03"
    assert u.mem_read(0x04000180, 2) == b"\0\0"
    assert u.mem_read(0x04000184, 2) == b"\0\0"
    expected = scfg & ~0xc000 if scfg & 0x80000000 else scfg
    assert u.mem_read(scfg_ext, 4) == struct.pack("<I", expected)


if __name__ == "__main__":
    elf, binfile, game = map(Path, sys.argv[1:4])
    sym = {parts[2]: int(parts[0], 16)
           for line in subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
           if len(parts := line.split()) == 3}
    loader = binfile.read_bytes()
    rom = game.read_bytes()
    replay(loader, sym, rom)
    replay(loader, sym, rom, bad_sample=True)
    replay(loader, sym, rom, damaged_stage=True)
    replay(loader, sym, rom, bad_layout=True)
    replay_entries(loader, sym, rom)
    if len(sys.argv) > 4:
        ds_rom = Path(sys.argv[4]).read_bytes()
        replay(loader, sym, ds_rom, enhanced=False)
        replay(loader, sym, ds_rom, bad_sample=True, enhanced=False)
        replay(loader, sym, ds_rom, damaged_stage=True, enhanced=False)
        replay(loader, sym, ds_rom, bad_layout=True, enhanced=False)
        replay_entries(loader, sym, ds_rom)
        print("The DS staging path verified B7, copied both executables, and published both boot headers.")
    replay_ds_mirror(loader, sym, 0x8307f100)
    replay_ds_mirror(loader, sym, 0x0307f100)
    print("DS RAM remap updates only the RAM limit and acknowledges from mirrored boot RAM.")
    print("TWL loader verified B7, copied all four binaries, and reached both CPU entries.")
    print("Mismatches in B7 data, staged bytes, or memory bounds stopped the handoff.")
