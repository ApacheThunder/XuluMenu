#!/usr/bin/env python3
"""Compare the native journal encoder to the reference XMenu file-write path."""
from ctypes import CDLL, c_bool, c_char_p, c_size_t, create_string_buffer
import hashlib
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR)


def replay(rom, path):
    base = 0x02000000
    start, _, address, size = struct.unpack_from("<4I", rom, 0x20)
    assert address == base
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x400000)
    cpu.mem_write(base, rom[start:start + size])
    stack, source, stop = 0x02300000, 0x02301000, 0x02302000
    cpu.mem_write(source, path + b"\0")
    cpu.reg_write(UC_ARM_REG_SP, stack)
    cpu.reg_write(UC_ARM_REG_R0, source)
    cpu.reg_write(UC_ARM_REG_LR, stop)
    result = None

    def intercept(e, address, _, ctx):
        nonlocal result
        r0, r1, r2 = (e.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if address == 0x02034BA4:
            assert r0 == 0xffff
            crc = r0
            for byte in e.mem_read(r1, r2):
                crc ^= byte
                for _ in range(8):
                    crc = crc >> 1 ^ (0xa001 if crc & 1 else 0)
            e.reg_write(UC_ARM_REG_R0, crc)
        elif address == 0x0202BBA8:
            e.reg_write(UC_ARM_REG_R0, 1)
        elif address == 0x0202BC08:
            assert r0 == 1
            result = bytes(e.mem_read(r1, r2))
            e.emu_stop()
            return
        else:
            return
        e.reg_write(UC_ARM_REG_PC, e.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, intercept)
    cpu.emu_start(0x0200AFFC, stop, count=300000)
    assert result
    return result


rom = Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(rom).hexdigest() == "e6570e7fe26bebb924993853980c5061cdab4b6cc9eb66027324631e53c270a1"
lib = CDLL(sys.argv[2])
lib.xulu_stock_save_path.restype = c_bool
lib.xulu_stock_save_record.restype = c_size_t
lib.xulu_stock_save_parse.argtypes = [c_char_p, c_size_t, c_char_p]
lib.xulu_stock_save_parse.restype = c_bool
for rom_path in (b"fat:/Tetris DS.nds", b"/Games/SM64 DS.v1.NDS"):
    path = create_string_buffer(256)
    out = create_string_buffer(780)
    recovered = create_string_buffer(256)
    assert lib.xulu_stock_save_path(rom_path, path)
    expected = replay(rom, path.value)
    n = lib.xulu_stock_save_record(path.value, out)
    assert expected == out.raw[:n]
    expected = bytearray(expected)
    expected[12] ^= 1
    assert lib.xulu_stock_save_parse(bytes(expected), len(expected), recovered)
    assert recovered.value == path.value
    assert not lib.xulu_stock_save_parse(bytes(expected[:-1]), len(expected) - 1, recovered)
print("Tetris and SM64 journal records match the stock encoder byte for byte.")
