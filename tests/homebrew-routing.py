#!/usr/bin/env python3
"""Replay the compiled browser homebrew dispatcher without doing NAND writes."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
)

BASE, STOP, DATA = 0x02000000, 0x023f0000, 0x023e0000


def replay(image, sym, expected, *, path="fat:/tool.nds", dsi=False,
           size=0x18800, save_ok=True, slot=0x300000, response=0,
           marker=None, save_size=262144, transfer_ok=True):
    offset, _, dest, count = struct.unpack_from("<4I", image, 0x20)
    assert dest == BASE
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(BASE, 0x400000)
    u.mem_map(0x04000000, 0x1000)
    u.mem_write(BASE, image[offset:offset + count])
    u.mem_write(sym["__dsimode"], bytes([dsi]))
    u.mem_write(DATA, path.encode() + b"\0")
    u.mem_write(DATA + 0x100, struct.pack("<3I", DATA, DATA + 0x200, 0))
    u.mem_write(DATA + 0x200, b"argument\0")
    u.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    u.reg_write(UC_ARM_REG_LR, STOP | 1)
    u.reg_write(UC_ARM_REG_R0, DATA)
    u.reg_write(UC_ARM_REG_R1, 2)
    u.reg_write(UC_ARM_REG_R2, DATA + 0x100)
    events = []
    hooks = {sym[s]: s for s in ("stat", "__errno", "fopen", "fread", "fclose", "xulu_spinner_step",
        "xulu_prepare_retail_save", "retail_transfer", "xulu_stage_native_save", "prepare_b7_map",
        "runNdsFileB7", "runNdsFile", "swiWaitForVBlank", "scanKeys", "keysHeld",
        "keysDown", "puts", "launch_prompt")}

    def step(e, pc, _, __):
        name = hooks.get(pc)
        if not name:
            return
        r0, r1, r2, r3 = (e.reg_read(r) for r in
                           (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        result = 0
        if name == "__errno":
            result = DATA + 0x400
            e.mem_write(result, struct.pack("<I", 2))
        elif name == "stat" and r0 != DATA:
            name_bytes = bytes(e.mem_read(r0,len(path)+9)).split(b'\0')[0]
            if name_bytes == path.encode()+b".savtype":
                length = None if marker is None else len(marker)
            else:
                assert name_bytes == b"/tool.SAV"
                length = save_size
            if length is None:
                result = 0xffffffff
            else:
                e.mem_write(r1+8, struct.pack("<I", 0x8000))
                e.mem_write(r1+24, struct.pack("<Q", length))
        elif name == "fopen":
            assert bytes(e.mem_read(r0,len(path)+9)) == path.encode()+b".savtype\0"
            result = DATA + 0x500
        elif name == "fread":
            assert r1 == 1 and r2 >= len(marker)
            e.mem_write(r0,marker)
            result = len(marker)
        elif name == "xulu_prepare_retail_save":
            assert (r0,r1,r2) == (DATA,3,0)
            events.append("managed")
            result = 1
        elif name == "retail_transfer":
            assert r0 == 0xc1 and r2 == 0xaf000000
            events.append(r1)
            result = transfer_ok
        elif name == "stat":
            assert r0 == DATA
            e.mem_write(r1, bytes(96))
            # devkitARM's newlib layout for stat: ino +4, mode +8, size +24.
            e.mem_write(r1 + 4, struct.pack("<II", 0xfd, 0x8000))
            e.mem_write(r1 + 24, struct.pack("<Q", size))
        elif name == "xulu_stage_native_save":
            assert r0 == 0 and r1 and r2 == 0, "must only finish the last retail save"
            events.append("writeback")
            result = save_ok
        elif name == "prepare_b7_map":
            assert r0 == DATA and r2 == 0
            events.append("map")
            result = slot
        elif name in ("runNdsFileB7", "runNdsFile"):
            assert (r0, r1, r2) == (DATA, 2, DATA + 0x100)
            if name == "runNdsFileB7":
                assert r3 == slot and r3
                events.append("B7")
            else:
                events.append("standard")
        elif name == "keysDown":
            result = response
        elif name == "launch_prompt":
            events.append("back")
        e.reg_write(UC_ARM_REG_R0, int(result))
        e.reg_write(UC_ARM_REG_PC, e.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, step)
    u.emu_start(sym["xulu_launch_homebrew"] | 1, STOP, count=10000)
    assert u.reg_read(UC_ARM_REG_PC) == STOP
    assert events == expected, events


if __name__ == "__main__":
    elf, nds = sys.argv[1:3]
    sym = {parts[2]: int(parts[0], 16)
           for line in subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
           if len(parts := line.split()) == 3}
    image = Path(nds).read_bytes()
    replay(image, sym, ["writeback", "map", "B7"])
    # Small programs still finish the last retail save and can use
    # managed saves, but cannot issue the B7 transfer at offset 0x8000.
    replay(image, sym, ["writeback", "standard"], size=0x81ff)
    replay(image, sym, ["writeback", "back"], size=0x81ff, save_ok=False)
    replay(image, sym, ["standard"], dsi=True)
    replay(image, sym, ["standard"], path="sd:/tool.nds")
    replay(image, sym, ["writeback", "back"], save_ok=False)
    replay(image, sym, ["writeback", "map", "standard"], slot=0, response=1)
    replay(image, sym, ["writeback", "map"], slot=0, response=2)
    start = ["writeback", "map"]
    flash = [0x0b740000, 0x0c330000]
    replay(image, sym, start+["writeback"]+flash+["B7"], marker=b"raw3", response=1)
    for size in (None, 262144):
        replay(image, sym, start+["managed"]+flash+["B7"], marker=b"3\r\n",
               response=1, save_size=size)
    replay(image,sym,["writeback","managed"]+flash+["standard"],size=0x81ff,marker=b"3",response=1)
    for value,answer in ((b"3",2),(b"raw3",3)):
        replay(image,sym,start,marker=value,response=answer)
    for value,answer in ((b"4",1), (b"3\0",1)):
        replay(image, sym, start+["back"], marker=value, response=answer)
    replay(image, sym, start+["back"], marker=b"3", response=1, save_size=512)
    replay(image, sym, start+["writeback", flash[0], "back"], marker=b"raw3",
           response=1, transfer_ok=False)
    print("Opt-in managed, raw, cancel, bad sidecar, size and transfer guards passed.")
    print("Automatic homebrew B7, writeback-only, and standard fallback routes passed.")
