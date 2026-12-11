#!/usr/bin/env python3
"""Check the built ARM9 recovery launcher against its original three SRLs."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP

BASE, STAGING, STOP = 0x02000000, 0x02300000, 0x022f0000
ASSETS = ("udisk", "stage2", "nriousb")


def replay(image, symbols, selector, expected, corrupt=False, external=None):
    off, _, dest, size = struct.unpack_from("<4I", image, 0x20)
    assert dest == BASE
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x400000)
    for addr, size_ in ((0x04000000, 0x1000), (0x06860000, 0x20000),
                        (0x02ff0000, 0x10000), (0x01000000, 0x8000)):
        cpu.mem_map(addr, size_)
    cpu.mem_write(BASE, image[off:off + size])
    cpu.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    cpu.reg_write(UC_ARM_REG_R0, selector)
    if corrupt and external is None:
        packed = symbols[f"recovery_{ASSETS[selector]}_bin"]
        cpu.mem_write(packed + 4, b"\0\0")
    heap = 0x02200000
    flushed = False
    reset = False

    def hook(emu, pc, size, _):
        nonlocal heap, flushed, reset
        r0 = emu.reg_read(UC_ARM_REG_R0)
        if pc in (symbols["calloc"], symbols["malloc"], symbols["_malloc_r"]):
            if pc == symbols["calloc"]:
                n = r0 * emu.reg_read(UC_ARM_REG_R1)
            elif pc == symbols["_malloc_r"]:
                n = emu.reg_read(UC_ARM_REG_R1)
            else:
                n = r0
            assert heap + n < STOP - 0x1000
            emu.reg_write(UC_ARM_REG_R0, heap)
            heap += (n + 7) & ~7
        elif pc == symbols["free"]:
            pass
        elif external is not None and pc == symbols["fopen"]:
            assert bytes(emu.mem_read(r0, 20)).split(b"\0", 1)[0] == b"fat:/nrio-udisk.nds"
            emu.reg_write(UC_ARM_REG_R0, heap if external else 0)
        elif external is not None and pc == symbols["fread"]:
            assert r0 == STAGING
            assert emu.reg_read(UC_ARM_REG_R1) == 1
            assert emu.reg_read(UC_ARM_REG_R2) == len(expected)
            emu.mem_write(STAGING, external[:len(expected)])
            emu.reg_write(UC_ARM_REG_R0, min(len(external), len(expected)))
        elif external is not None and pc == symbols["fgetc"]:
            emu.reg_write(UC_ARM_REG_R0, 0xffffffff if len(external) <= len(expected) else 0)
        elif external is not None and pc in (symbols["fclose"], symbols.get("ferror")):
            emu.reg_write(UC_ARM_REG_R0, 0)
        elif pc == symbols["DC_FlushRange"]:
            assert not corrupt and r0 == STAGING
            assert emu.reg_read(UC_ARM_REG_R1) == len(expected)
            assert emu.mem_read(STAGING, len(expected)) == expected
            flushed = True
        elif pc == symbols["resetARM7"]:
            assert r0 == 0x06020000
            reset = True
            emu.emu_stop()
            return
        else:
            return
        emu.reg_write(UC_ARM_REG_PC, emu.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(symbols["runSRLbinary"] | 1, STOP, count=80_000_000)
    if corrupt:
        assert not reset and not flushed and cpu.reg_read(UC_ARM_REG_R0) == 0xffffffff
    else:
        assert flushed and reset


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from importlib import import_module
    decode = import_module("pack-recovery").decode_lz10
    elf, nds = sys.argv[1:3]
    symbols = {}
    for line in subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            symbols[fields[-1]] = int(fields[0], 16)
    image = Path(nds).read_bytes()
    for i, asset in enumerate(ASSETS):
        path = Path(__file__).resolve().parents[1] / "arm9" / "binaries" / (asset + ".srl")
        original = decode(path.read_bytes())
        compact = i == 0 and symbols["recovery_udisk_bin_end"] - symbols["recovery_udisk_bin"] == 8
        if compact:
            companion = Path("nrio-udisk.nds").read_bytes()
            assert companion == original
            replay(image, symbols, i, original, external=companion)
            for bad in (b"", companion[:-1], companion + b"\0",
                        bytes([companion[0] ^ 1]) + companion[1:]):
                replay(image, symbols, i, original, corrupt=True, external=bad)
            print("udisk: compact companion verified; missing, short, long and bad CRC rejected.")
        else:
            replay(image, symbols, i, original)
            replay(image, symbols, i, original, corrupt=True)
            print(f"{asset}: all {len(original)} original bytes staged, bad stream rejected.")
