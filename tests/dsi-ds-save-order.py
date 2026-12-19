#!/usr/bin/env python3
"""Verify save setup runs before bulk DS ROM reads in the DSi browser."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)

MAILBOX, STOP, STAGING = 0x023fc000, 0x023ff000, 0x02600000


def replay(image, sym, rom, save_ok):
    offset, _, base, size = struct.unpack_from("<4I", image, 0x20)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x1000000)
    cpu.mem_write(base, image[offset:offset + size])
    # Direct entry skips crt0. The ITCM load image initially overlaps .bss.
    start = sym["__bss_start__"]
    cpu.mem_write(start, bytes(sym["__bss_end__"] - start))
    cpu.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    cpu.reg_write(UC_ARM_REG_R0, STOP + 0x100)
    cpu.reg_write(UC_ARM_REG_R1, 0)
    cpu.mem_write(STOP + 0x100, b"Tetris DS.nds\0")
    messages = []
    events = []
    cursor = 0

    def hook(emu, address, _, __):
        nonlocal cursor
        r0 = emu.reg_read(UC_ARM_REG_R0)
        r1 = emu.reg_read(UC_ARM_REG_R1)
        r2 = emu.reg_read(UC_ARM_REG_R2)
        r3 = emu.reg_read(UC_ARM_REG_R3)
        result = 0
        if address == sym["swiWaitForVBlank"]:
            emu.mem_write(MAILBOX + 4, struct.pack("<7I", 0x4d4b4237, 0, 0, 0, 0x8000, 1, 0))
        elif address == sym["fopen"]:
            cursor = 0
            result = 1
        elif address == sym["fseek"]:
            cursor = len(rom) if r2 == 2 else r1
        elif address == sym["ftell"]:
            result = cursor
        elif address == sym["fread"]:
            assert r3 == 1
            data = rom[cursor:cursor + r1 * r2]
            assert len(data) == r1 * r2
            emu.mem_write(r0, data)
            events.append("header" if cursor == 0 else "bulk")
            cursor += len(data)
            result = r2
        elif address == sym["xulu_launch_selector"]:
            result = 2
        elif address == sym["prepare_twl_save"]:
            events.append("save")
            result = save_ok
        elif address == sym["xulu_select_twl_rom_map"]:
            events.append("map")
            result = False
        elif address == sym["puts"]:
            messages.append(bytes(emu.mem_read(r0, 48)).split(b"\0", 1)[0])
        elif address not in (sym["fclose"], sym["DC_FlushRange"], sym["DC_InvalidateRange"]):
            return
        emu.reg_write(UC_ARM_REG_R0, result)
        emu.reg_write(UC_ARM_REG_PC, emu.reg_read(UC_ARM_REG_LR))

    functions = ("swiWaitForVBlank", "fopen", "fseek", "ftell", "fread", "fclose", "puts",
                 "xulu_launch_selector", "prepare_twl_save", "xulu_select_twl_rom_map",
                 "DC_FlushRange", "DC_InvalidateRange")
    for function in functions:
        address = sym[function]
        cpu.hook_add(UC_HOOK_CODE, hook, begin=address, end=address)
    cpu.emu_start(sym["xulu_launch_twl"] | 1, STOP, count=25_000_000)
    assert cpu.reg_read(UC_ARM_REG_PC) == STOP
    if save_ok == 2:
        assert cpu.reg_read(UC_ARM_REG_R0) == 1
        assert messages == [b"\x1b[2JReading game header..."] and events == ["header", "save"]
        print("PASS DSi cancel returned without map or error message")
        return
    failure = b"Could not prepare game map." if save_ok else b"Could not prepare game save."
    assert messages == [b"\x1b[2JReading game header...", failure], messages
    assert events == (["header", "save", "map"] if save_ok else ["header", "save"])
    if not save_ok:
        assert cpu.mem_read(STAGING + 0x2000, 16) == bytes(16)


if __name__ == "__main__":
    elf, build, game = map(Path, sys.argv[1:4])
    rows = subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
    symbols = {fields[2]: int(fields[0], 16) for row in rows if len(fields := row.split()) == 3}
    image, rom = build.read_bytes(), game.read_bytes()
    replay(image, symbols, rom, save_ok=True)
    replay(image, symbols, rom, save_ok=False)
    replay(image, symbols, rom, save_ok=2)
    print("DS browser restores the save and selects the map without bulk ROM reads.")
