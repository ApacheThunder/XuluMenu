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


def replay(image, symbols, selector, expected, corrupt=False, check=False):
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
    if corrupt:
        packed = symbols[f"recovery_{ASSETS[selector]}_bin"]
        cpu.mem_write(packed + 4, b"\0\0")
    # Recovery must still stage every payload with no filesystem available.
    file_calls = {symbols[name] for name in ("fopen", "fread", "access", "fatInitDefault")
                  if name in symbols}
    heap = 0x02100000
    flushed = False
    reset = False

    def hook(emu, pc, size, _):
        nonlocal heap, flushed, reset
        assert pc not in file_calls, "recovery attempted filesystem I/O"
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
        elif pc == symbols["DC_FlushRange"]:
            assert not check and not corrupt and r0 == STAGING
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

    # Only cross into Python at intercepted functions. The decompression
    # loop itself can run millions of instructions for stock uDisk.
    calls = {symbols[name] for name in ("calloc", "malloc", "_malloc_r", "free",
                                       "DC_FlushRange", "resetARM7")}
    for address in calls | file_calls:
        cpu.hook_add(UC_HOOK_CODE, hook, begin=address, end=address)
    cpu.emu_start(symbols["checkSRLbinary" if check else "runSRLbinary"] | 1, STOP, count=80_000_000)
    if check:
        assert not reset and not flushed and cpu.reg_read(UC_ARM_REG_PC)==STOP
        assert cpu.reg_read(UC_ARM_REG_R0)==(0xffffffff if corrupt else len(expected))
        assert not any(cpu.mem_read(STAGING,len(expected)))
        return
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
        replay(image, symbols, i, original)
        replay(image, symbols, i, original, corrupt=True)
        replay(image, symbols, i, original, check=True)
        replay(image, symbols, i, original, corrupt=True, check=True)
        print(f"{asset}: all {len(original)} original bytes staged, bad stream rejected.")
