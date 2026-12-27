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


def replay(image, sym, rom, save_ok, enhanced=False, file_bytes=None, native=False, selector=2, verbose=False):
    offset, _, base, size = struct.unpack_from("<4I", image, 0x20)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(base, 0x1000000)
    cpu.mem_map(0x4000000,0x1000)
    cpu.mem_write(base, image[offset:offset + size])
    # Direct entry skips crt0. The ITCM load image initially overlaps .bss.
    start = sym["__bss_start__"]
    cpu.mem_write(start, bytes(sym["__bss_end__"] - start))
    cpu.mem_write(sym["__dsimode"],bytes([not native]))
    cpu.mem_write(sym["_ZN7browser13verboseLaunchE"],bytes([verbose]))
    cpu.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    cpu.reg_write(UC_ARM_REG_R0, STOP + 0x100)
    cpu.reg_write(UC_ARM_REG_R1, int(enhanced))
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
            cursor = (file_bytes or len(rom)) if r2 == 2 else r1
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
        elif address == sym["map_file_stat"]:
            assert native
            events.append("map stat")
            result = 1
        elif address == sym["launch_prompt"]:
            events.append("prompt")
        elif address == sym["xulu_prepare_retail_save"]:
            assert native and r1 == selector and r2 == 0
            events.append("save")
            result = 2  # simulate user cancellation before mapping
        elif address == sym["xulu_launch_selector"]:
            assert bytes(emu.mem_read(r1, 4)) == rom[12:16]
            result = selector
        elif address == sym["prepare_twl_save"]:
            assert r1 == selector
            assert r2 == 0, "DS save destination required"
            events.append("save")
            result = save_ok
        elif address == sym["xulu_select_twl_rom_map"]:
            assert r2 == selector and r3 == 0, "DS map must preserve selector"
            events.append("map")
            # The mapper prints the actionable failure before returning.
            messages.append(b"Game file changed or missing.")
            result = False
        elif address == sym["puts"]:
            messages.append(bytes(emu.mem_read(r0, 48)).split(b"\0", 1)[0])
        elif address not in (sym["fclose"], sym["DC_FlushRange"], sym["DC_InvalidateRange"]):
            return
        emu.reg_write(UC_ARM_REG_R0, result)
        emu.reg_write(UC_ARM_REG_PC, emu.reg_read(UC_ARM_REG_LR))

    functions = ("map_file_stat", "swiWaitForVBlank", "fopen", "fseek", "ftell", "fread", "fclose", "puts",
                 "xulu_launch_selector", "prepare_twl_save", "xulu_select_twl_rom_map",
                 "DC_FlushRange", "DC_InvalidateRange")
    functions += ("launch_prompt","xulu_prepare_retail_save","xulu_spinner_step")
    for function in functions:
        address = sym[function]
        cpu.hook_add(UC_HOOK_CODE, hook, begin=address, end=address)
    cpu.emu_start(sym["xulu_launch_native_game" if native else "xulu_launch_twl"] | 1, STOP, count=25_000_000)
    assert cpu.reg_read(UC_ARM_REG_PC) == STOP
    if file_bytes and file_bytes>0x10000000:
        if rom[12:16] in (b"IREO",b"IRDO",b"IREF",b"IRDF",b"IREI",b"IRDI"):
            # Deliberately shorter than the declared extent. The common
            # validator rereads the header before opening the ROM sections.
            assert file_bytes < struct.unpack_from("<I",rom,128)[0]
            assert events == (["header"] if enhanced else ["header","header"]), events
            assert messages[-1] == (b"Large ROMs require DS mode." if enhanced else b"ROM trimmed into game data."), messages
        else:
            assert events==["header"], events
            assert messages[-1]==b"No dual map for this ROM.", messages
        return
    if native:
        assert events == ["header", "map stat", "save"], events
        return
    if save_ok == 2:
        assert cpu.reg_read(UC_ARM_REG_R0) == 1
        assert messages == [b"\x1b[2JReading game header..."] and events == ["header", "save"]
        print("PASS DSi cancel returned without map or error message")
        return
    expected = [b"\x1b[2JReading game header..."]
    if save_ok:
        expected.append(b"Game file changed or missing.")
        if verbose: expected.append(b"Could not prepare game map.")
    else:
        expected.append(b"Could not prepare game save.")
    assert messages == expected, messages
    assert events == (["header", "save", "map"] if save_ok else ["header", "save"])
    if not save_ok:
        assert cpu.mem_read(STAGING + 0x2000, 16) == bytes(16)


if __name__ == "__main__":
    elf, build, game = map(Path, sys.argv[1:4])
    rows = subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
    symbols = {fields[2]: int(fields[0], 16) for row in rows if len(fields := row.split()) == 3}
    image, rom = build.read_bytes(), game.read_bytes()
    for selector in (1, 2, 3, 4):
        replay(image, symbols, rom, save_ok=True, selector=selector)
    replay(image, symbols, rom, save_ok=True, verbose=True)
    print("PASS compact mapper errors, verbose context and DS selector propagation")
    for size in (0x0fffffff,0x10000000,0x10000001,0x20000000):
        replay(image,symbols,rom,True,file_bytes=size)
    print("PASS DS map limit and early stop before save preparation")
    replay(image, symbols, rom, save_ok=False)
    replay(image, symbols, rom, save_ok=2)
    print("DS browser restores the save and selects the map without bulk ROM reads.")
    for path in sys.argv[4:]:
        with Path(path).open("rb") as f:
            data=f.read(32768) if Path(path).stat().st_size>0x10000000 else f.read()
        assert data[18]==2
        for mode in (False,True):
            replay(image,symbols,data,True,enhanced=mode,file_bytes=0x10000001)
        print("PASS enhanced and forced DS reject oversize before save and bulk reads")
        if Path(path).stat().st_size>0x10000000:
            continue
        replay(image,symbols,data,False,native=True)
        for outcome in (0,1,2):
            replay(image,symbols,data,outcome,file_bytes=28114944 if data[12:16]==b"VCWE" and len(data)==32768 else None)
        print("PASS native and forced DS save routing without extra startup reads")
