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
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_SP

BASE = 0x06020000
IO = 0x04000000
CTRL = IO + 0x1A4
FIFO = 0x04100010
SLOT = 0x300000
TIMING = 0xB11802FE


def replay_handoff(arm7, addresses, rom):
    """Run the DSi loader and its relocated ARM9 stub to both DS entry points."""
    arm9 = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, length in ((0x02000000, 0x1000000), (IO, 0x5000)):
        arm9.mem_map(base, length)
    arm9.mem_write(IO + 0x4008, struct.pack("<I", 0x8307f100))
    arm7.mem_write(IO + 0x4008, struct.pack("<I", 0x93fffb00))
    arm7.mem_write(IO + 0x4000, struct.pack("<H", 0x0501))
    entry9 = struct.unpack_from("<I", rom, 0x24)[0]
    entry7 = struct.unpack_from("<I", rom, 0x34)[0]
    old, ds = 0x02fffdfb, 0x023ffdfb
    signals = []

    def sync(cpu, _, address, size, value, data):
        if cpu.mem_read(address, 1) != b"\xff":
            return
        # Synchronize both boot blocks at each CPU rendezvous. Keep
        # processor-specific I/O registers in separate address spaces.
        for block in (0x023fd000, 0x02fff000):
            arm9.mem_write(block, bytes(cpu.mem_read(block, 0x1000)))
        arm9.mem_write(0x023ff000, bytes(cpu.mem_read(0x023ff000, 0x1000)))
        start = arm9.reg_read(UC_ARM_REG_PC) if signals else struct.unpack(
            "<I", cpu.mem_read(0x02fffe24, 4))[0]
        arm9.emu_start(start, entry9, count=200)
        assert arm9.mem_read(address, 1) == b"\0"
        cpu.mem_write(address, b"\0")
        signals.append(address)

    def vcount(cpu, _, address, size, value, data):
        line = 0 if cpu.mem_read(address, 2) == b"\xbf\0" else 191
        cpu.mem_write(address, struct.pack("<H", line))

    for flag in (old, ds):
        arm7.hook_add(UC_HOOK_MEM_READ, sync, begin=flag, end=flag)
    arm7.hook_add(UC_HOOK_MEM_READ, vcount, begin=IO + 6, end=IO + 7)
    arm7.reg_write(UC_ARM_REG_SP, addresses["__sp_usr"])
    arm7.emu_start(addresses["main"] | 1, entry7, count=180000000)
    assert signals == [old, ds], signals
    assert arm7.reg_read(UC_ARM_REG_PC) == entry7
    assert arm7.mem_read(ds, 1) == b"\1"
    arm9.mem_write(0x023ff000, bytes(arm7.mem_read(0x023ff000, 0x1000)))
    arm9.emu_start(arm9.reg_read(UC_ARM_REG_PC), entry9, count=200)
    assert arm9.reg_read(UC_ARM_REG_PC) == entry9
    assert arm9.mem_read(IO + 0x4008, 4) == struct.pack("<I", 0x83073100)
    assert arm7.mem_read(IO + 0x4000, 2) == struct.pack("<H", 0x0703)
    print("DS handoff reached both entries using the relocated ARM9 stub.")


def run(code, addresses, rom, ecc, wrong_header=False, stock=None, from_dsi=False, ar=None):
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for start, length in ((BASE, 0x20000), (0x02000000, 0x1000000),
                          (0x03fff000, 0x1000),
                          (0x037F8000, 0x18000), (IO, 0x5000), (0x04100000, 0x1000)):
        u.mem_map(start, length)
    u.mem_write(BASE, code)
    if ar:
        u.mem_write(0x06038000,ar)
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
        u.mem_write(address, stock[off:off + size])
        u.reg_write(UC_ARM_REG_R0, SLOT)
        u.reg_write(UC_ARM_REG_SP, 0x03807000)
        u.reg_write(UC_ARM_REG_LR, 0x03806000)
        u.emu_start(0x037fae44, 0x03806000, count=1000000)
        assert bytes(u.mem_read(0x02780000, 0x10000)) == map_data
        assert len(commands) == 32 * 36
        u.mem_write(0x0380301c, struct.pack("<I", 0x02780000))
        # Execute XMenu 2.56 up to boot record creation. It stages ARM7
        # at 0x022c0000 before relocating it to the game's destination.
        u.emu_start(0x037f8d18, 0x037f852c, count=120000000)
        assert u.reg_read(UC_ARM_REG_PC) == 0x037f852c
        for field in (0x20, 0x30):
            source, _, target, length = struct.unpack_from("<4I", rom, field)
            if field == 0x30:
                target = 0x022c0000
            assert u.mem_read(target, length) == rom[source:source + length]
            u.mem_write(target, bytes(length))
        u.mem_write(0x027ffe00, bytes(0x170))
        reading_game = False
        reference = commands[:]
        commands.clear()

    else:
        reference = None

    # In DS mode libnds input at 02fff00c aliases the SDK title cache at
    # 027ff00c. Seed the transfer region last, after any reference replay.
    stale=bytearray(b"\xa5"*0x160)
    struct.pack_into("<I",stale,12,0xffff)
    if not from_dsi:
        u.mem_write(0x02ffeffc,b"left"+bytes(stale)+b"next")
    stop = BASE + 0x1fc00
    u.reg_write(UC_ARM_REG_SP, BASE + 0x1f800)
    u.reg_write(UC_ARM_REG_LR, stop)
    handoff = from_dsi and not wrong_header
    if handoff:
        replay_handoff(u, addresses, rom)
    else:
        u.emu_start(addresses["load_native_retail"] | 1, stop, count=120000000)
    assert reading_game
    if not from_dsi:
        expected_cache=stale if wrong_header else bytes(len(stale))
        assert u.mem_read(0x02ffeffc,0x168)==b"left"+expected_cache+b"next", "stale DS header cache or adjacent writes"
    if reference is not None:
        assert len(commands) == len(reference), (len(commands), len(reference))
        for i, (current, original) in enumerate(zip(commands, reference)):
            assert current == original, (i, current[0].hex(), original[0].hex())
        print(f"Matched all {len(reference)} stock ARM7 map and executable read frames and timings.")
    if wrong_header:
        assert u.reg_read(UC_ARM_REG_R0) == 0x12
        return
    if not handoff:
        assert u.reg_read(UC_ARM_REG_R0) == 0, (len(commands), hex(u.reg_read(UC_ARM_REG_R0)))
    for offset in (0x20, 0x30):
        source, entry, destination, size = struct.unpack_from("<4I", rom, offset)
        expected_image=bytearray(rom[source:source+size])
        if ar and offset==0x30:
            original,site=struct.unpack_from("<II",ar,2048)
            assert struct.unpack_from("<I",expected_image,site)[0]==original
            struct.pack_into("<I",expected_image,site,0x023fb000)
            assert u.mem_read(0x023fb000,len(ar))==ar
        assert u.mem_read(destination, size) == expected_image, (hex(source), hex(destination))
    assert struct.unpack("<I", u.mem_read(0x02fffff4, 4))[0] == struct.unpack_from("<I", rom, 0x24)[0]
    expected = bytearray(rom[:0x170])
    if not handoff:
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
        run(code, symbols, rom, ecc, stock=stock, from_dsi=True)
        run(code, symbols, rom, ecc, wrong_header=True, from_dsi=True)
        if stock is None:
            for SLOT in (0x340000, 0x380000, 0x3c0000, 0x3e0000):
                run(code, symbols, rom, ecc, from_dsi=True)
            print("PASS secondary map locations through the final 128 KiB slot")
    print("A mismatched physical header stopped before either executable was loaded.")
