"""Compare linked ARM9 patchers with stock overlay bytes. Stub files and allocation."""

import struct, subprocess, sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_PC,
    UC_ARM_REG_SP,
    UC_ARM_REG_LR,
)
from trace_banked import arm9, XMENU, BANKS, HALF, dispatch, thumb_fixture, fixture, overlay


def run(rom, elf, raw, image, pages, expected, diagnostic=False, fallback=False):
    if not diagnostic and expected is not None:
        from expected_worker import corrected
        expected=corrected(expected)
    syms = {
        t[2]: int(t[0], 16)
        for line in subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
        if len(t := line.split()) == 3
    }
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(0x02000000, 0x400000)
    off, _, base, n = struct.unpack_from("<4I", rom, 0x20)
    u.mem_write(base, rom[off : off + n])
    u.mem_write(0x02200000, image)
    u.mem_write(0x02250000, struct.pack("<3I", *BANKS, pages))
    u.reg_write(UC_ARM_REG_R0, 0x02200000)
    u.reg_write(UC_ARM_REG_R1, 0x02250000)
    u.reg_write(UC_ARM_REG_SP, 0x023F0000)
    stop = 0x023F4000
    u.reg_write(UC_ARM_REG_LR, stop | 1)
    cursor = 0
    opened = []

    def hook(cpu, addr, size, name):
        nonlocal cursor
        a, b, c = [cpu.reg_read(k) for k in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
        result = 0
        if name == "malloc":
            assert a < 0x1000
            result = 0x02251000
        elif name == "fopen":
            path = b"fat:/DSYSTEM/XMENU.BAK" if "xulu-menu" in elf and not opened else b"fat:/xmenu.dat"
            assert bytes(cpu.mem_read(a, len(path)+1)) == path + b"\0"
            opened.append(path)
            result = int(not fallback or len(opened)>1)
        elif name == "__errno":
            result = 0x02254000
            cpu.mem_write(result,struct.pack("<I",2))
        elif name == "fseek":
            assert c == 0
            cursor = b
        elif name == "fread":
            cpu.mem_write(a, raw[cursor : cursor + b * c])
            cursor += b * c
            result = c
        elif name == "puts":
            assert expected is None, bytes(cpu.mem_read(a, 40))
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    for key in ["__errno", "malloc", "fopen", "fseek", "fread", "fclose", "free", "puts"]:
        u.hook_add(UC_HOOK_CODE, hook, key, begin=syms[key], end=syms[key])
    u.emu_start(syms["bank_try_patch"] | 1, stop, count=8000000)
    assert u.reg_read(UC_ARM_REG_PC) == stop
    assert len(opened) == (2 if fallback else 1)
    if expected is None:
        assert u.reg_read(UC_ARM_REG_R0) == 0
        return
    assert u.reg_read(UC_ARM_REG_R0) == 2
    assert bytes(u.mem_read(0x02200000, HALF)) == expected


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    p = Path(sys.argv[1])
    arm = arm9(p, XMENU)
    for name, elf in [
        ("xulumenu.nds", "arm9/xulumenu.elf"),
        ("xulumenu.dsi", "arm9/xulumenu-twl.elf"),
        *([("xmenu.dat", "arm9/xulu-menu.elf")] if "--split" in sys.argv else []),
    ]:
        for mut in [dispatch(arm, i) for i in range(5)] + [thumb_fixture(arm)]:
            h, w = fixture(arm)
            mut(h, w)
            expected = b"".join(overlay(arm, mut)[3])
            run(Path(name).read_bytes(), elf, p.read_bytes(), bytes(h + w), 64, expected)
        print(name, "matched all six corrected overlays")
        if name=="xmenu.dat":
            run(Path(name).read_bytes(), elf, p.read_bytes(), bytes(h+w), 64, expected, fallback=True)
            corrupt = bytearray(p.read_bytes())
            corrupt[0x88fd8+0x200] ^= 1
            run(Path(name).read_bytes(), elf, bytes(corrupt), bytes(h+w), 64, None)
            print("PASS stock root fallback and refusal of damaged backup")
