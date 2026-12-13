#!/usr/bin/env python3
"""Replay the compiled ARM7 physical NAND loader without requiring a cartridge."""
import ctypes
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_SP

BASE = 0x06020000
IO = 0x04000000
CTRL = IO + 0x1A4
FIFO = 0x04100010
SLOT = 0x300000
TIMING = 0xB11802FE


def run(code, addresses, rom, ecc, wrong_header=False, stock=None, from_dsi=False):
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for start, length in ((BASE, 0x20000), (0x02000000, 0x400000),
                          (0x027FF000, 0x1000), (0x02FF0000, 0x10000),
                          (0x037F8000, 0x18000), (IO, 0x1000), (0x04100000, 0x1000)):
        u.mem_map(start, length)
    u.mem_write(BASE, code)
    if from_dsi:
        u.mem_write(addresses["dsiMode"], struct.pack("<I", 2))
        u.mem_write(0x02fffc80, b"TWL settings")
    h = 2166136261
    for b in rom[:0x160]:
        h = (h ^ b) * 16777619 & 0xffffffff
    for name, value in (("retailSlot", SLOT), ("retailSize", len(rom)),
                        ("retailHeaderHash", h ^ int(wrong_header))):
        u.mem_write(addresses[name], struct.pack("<I", value))
    # Reverse the allocation order to exercise a fragmented cartridge file.
    chunks = (len(rom) + 0x3fff) // 0x4000
    table = [0x1000000 + (chunks - 1 - i) * 0x4000 for i in range(chunks)]
    map_data = struct.pack("<%dI" % chunks, *table).ljust(0x10000, b"\xff")
    commands, reply = [], b""
    cursor = page = column = spare_word = 0
    reading_game = False
    arm9_source = struct.unpack_from("<I", rom, 0x20)[0]
    spare_cache = {}

    def logical_offset(physical):
        if not reading_game:
            return physical - SLOT
        i = chunks - 1 - (physical - 0x1000000) // 0x4000
        assert 0 <= i < chunks
        return i * 0x4000 + physical % 0x4000

    def spare_data(physical):
        if physical not in spare_cache:
            data = bytearray(b"\xff" * 64)
            if reading_game:
                at = logical_offset(physical)
                for sector in range(4):
                    start = at + sector * 512
                    raw = rom[start:start + 512].ljust(512, b"\0")
                    e = (ctypes.c_uint8 * 3)()
                    ecc((ctypes.c_uint32 * 128).from_buffer_copy(raw), e)
                    data[sector * 16 + 8:sector * 16 + 11] = bytes(e)
            spare_cache[physical] = data
        return spare_cache[physical]

    def send(e, _, addr, size, value, __):
        nonlocal reply, cursor, page, column, spare_word, reading_game
        assert addr == CTRL and size == 4 and cursor == len(reply)
        frame = bytes(e.mem_read(IO + 0x1A8, 8))
        op, sub, code = frame[:3]
        commands.append((frame, value))
        cursor = 0
        reply = bytes(4)
        if op == 0xc1:
            assert value == 0xaf000000 and frame == bytes.fromhex("c10fb40000000000")
            assert not reading_game
            assert len(commands) == 32 * 36 + 1, len(commands)
            reading_game = True
        elif op == 0xd1 and sub == 0x55:
            assert value == 0xb7000001
            row = int.from_bytes(frame[2:6], "little")
            assert row & 0xfff == 0x800
            page = (row >> 5 & ~0x7ff) | (frame[6] << 27)
            column = spare_word = 0
            assert (page >= 0x1000000) == reading_game
        elif op == 0xd1 and sub == 0x52:
            assert value == 0xb7000001
            column = int.from_bytes(frame[2:6], "little")
            assert column in (0, 512, 1024, 1536)
        elif op == 0xd1 and sub == 0x61:
            assert value == 0xa7000000 and code in (0, 0x30, 5, 0xe0)
        elif op == 0xc2:
            assert value == 0xa7000000 and frame == bytes.fromhex("c261300000000000")
            reply = b"\x80" * 4
        elif op == 0xd0 and value == 0xa7000000:
            assert frame == bytes.fromhex("d000300000000000") and spare_word < 16
            reply = bytes(spare_data(page)[spare_word * 4:spare_word * 4 + 4])
            spare_word += 1
        else:
            assert op == 0xd0 and value == 0xa1000000 and spare_word == 16
            logical = logical_offset(page + column)
            if reading_game:
                reply = rom[logical:logical + 512].ljust(512, b"\0")
                if logical == (arm9_source & ~511):
                    i = arm9_source & 511
                    reply = reply[:i] + bytes([reply[i] ^ 8]) + reply[i + 1:]
            else:
                reply = map_data[logical:logical + 512]
            assert len(reply) == 512

    def receive(e, _, addr, size, __, ___):
        nonlocal cursor
        if addr == CTRL:
            e.mem_write(CTRL, struct.pack("<I", 0x80800000 if cursor < len(reply) else 0))
        else:
            assert addr == FIFO and size == 4 and cursor + 4 <= len(reply)
            e.mem_write(FIFO, reply[cursor:cursor + 4])
            cursor += 4

    u.hook_add(UC_HOOK_MEM_WRITE, send, begin=CTRL, end=CTRL + 3)
    u.hook_add(UC_HOOK_MEM_READ, receive, begin=CTRL, end=CTRL + 3)
    u.hook_add(UC_HOOK_MEM_READ, receive, begin=FIFO, end=FIFO + 3)
    if stock is not None:
        # Run the actual stock ARM7 map load on the same bus. Compare every
        # frame and timing value with the compiled loader's first operation.
        off, _, address, size = struct.unpack_from("<4I", stock, 0x30)
        assert address == 0x037f8000
        u.mem_map(0x02780000, 0x10000)
        u.mem_write(address, stock[off:off + size])
        u.reg_write(UC_ARM_REG_R0, SLOT)
        u.reg_write(UC_ARM_REG_SP, 0x03807000)
        u.reg_write(UC_ARM_REG_LR, 0x03806000)
        u.emu_start(0x037fae44, 0x03806000, count=1000000)
        assert bytes(u.mem_read(0x02780000, 0x10000)) == map_data
        reference = commands[:]
        commands.clear()
        assert len(reference) == 32 * 36
    else:
        reference = None

    stop = BASE + 0x1fc00
    u.reg_write(UC_ARM_REG_SP, BASE + 0x1f800)
    u.reg_write(UC_ARM_REG_LR, stop)
    u.emu_start(addresses["load_native_retail"] | 1, stop, count=120000000)
    assert reading_game
    if reference is not None:
        for i, (current, original) in enumerate(zip(commands, reference)):
            assert current == original, (i, current[0].hex(), original[0].hex())
        print(f"Matched all {len(reference)} stock ARM7 table-read frames and timings.")
    if wrong_header:
        assert u.reg_read(UC_ARM_REG_R0) == 0x12
        return
    assert u.reg_read(UC_ARM_REG_R0) == 0, (len(commands), hex(u.reg_read(UC_ARM_REG_R0)))
    for offset in (0x20, 0x30):
        source, entry, destination, size = struct.unpack_from("<4I", rom, offset)
        assert u.mem_read(destination, size) == rom[source:source + size], (hex(source), hex(destination))
    assert struct.unpack("<I", u.mem_read(0x02fffff4, 4))[0] == struct.unpack_from("<I", rom, 0x24)[0]
    expected = bytearray(rom[:0x170])
    struct.pack_into("<I", expected, 0x24, 0)
    struct.pack_into("<I", expected, 0x60, TIMING)
    assert u.mem_read(0x02fffe00, len(expected)) == expected
    assert u.mem_read(0x02fffc40, 2) == b"\x01\x00"
    if from_dsi:
        struct.pack_into("<I", expected, 0x24, struct.unpack_from("<I", rom, 0x24)[0])
        assert u.mem_read(0x027ffe00, len(expected)) == expected
        assert u.mem_read(0x027ffc40, 2) == b"\x01\x00"
        assert u.mem_read(0x027ffc80, 12) == b"TWL settings"
        assert u.mem_read(0x027ff800, 0x54) == u.mem_read(0x02fff800, 0x54)
    mode = "DSi-hosted DS" if from_dsi else "DS"
    print(f"{mode} ARM7 loaded both binaries and set up the boot header ({len(commands)} bus commands).")


if __name__ == "__main__":
    elf, binary, rom_path = sys.argv[1:4]
    stock = Path(sys.argv[4]).read_bytes() if len(sys.argv) > 4 else None
    if stock is not None:
        assert hashlib.sha256(stock).hexdigest() == (
            "e6570e7fe26bebb924993853980c5061cdab4b6cc9eb66027324631e53c270a1")
    symbols = {}
    for line in subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            symbols[fields[2]] = int(fields[0], 16)
    assert (symbols["retailSlot"], symbols["retailSize"], symbols["retailHeaderHash"]) == (
        BASE + 36, BASE + 40, BASE + 44)
    code, rom = Path(binary).read_bytes(), Path(rom_path).read_bytes()
    with TemporaryDirectory() as tmp:
        lib = Path(tmp) / "ecc.so"
        source = Path(__file__).with_name("native-retail-ecc-fixture.c")
        subprocess.run(["cc", "-std=c11", "-shared", "-fPIC", "-O2", str(source), "-o", str(lib)],
                       check=True)
        ecc = ctypes.CDLL(str(lib)).fixture_sector_ecc
        run(code, symbols, rom, ecc, stock=stock)
        run(code, symbols, rom, ecc, wrong_header=True)
        run(code, symbols, rom, ecc, from_dsi=True)
        run(code, symbols, rom, ecc, wrong_header=True, from_dsi=True)
    print("A mismatched physical header stopped before either executable was loaded.")
