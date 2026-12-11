#!/usr/bin/env python3
"""Replay the stock XMenu 2.56 ARM9 map loop against a synthetic FAT chain."""
import hashlib
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R9, UC_ARM_REG_SP,
)

STOCK = "e6570e7fe26bebb924993853980c5061cdab4b6cc9eb66027324631e53c270a1"
BASE = 0x02000000
DATA_LBA = 128
CLUSTER_SECTORS = 128


def replay(image):
    offset, _, address, size = struct.unpack_from("<4I", image, 0x20)
    assert address == BASE and offset + size <= len(image)
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(BASE, 0x400000)
    u.mem_write(address, image[offset:offset + size])
    sp, volume, map_address = 0x02200000, 0x02210000, 0x02220000
    u.mem_write(sp + 20, struct.pack("<I", volume))
    u.mem_write(volume + 0x1c, struct.pack("<III", DATA_LBA, 0, CLUSTER_SECTORS))
    for reg, value in (
        (UC_ARM_REG_SP, sp), (UC_ARM_REG_R4, 0), (UC_ARM_REG_R5, 2),
        (UC_ARM_REG_R7, map_address), (UC_ARM_REG_R9, 4),
    ):
        u.reg_write(reg, value)

    links = {2: 5, 5: 7, 7: 0x0FFFFFFF}
    lookups, translation = [], []

    def hook(emu, pc, _, ctx):
        if pc == 0x02034ACC:
            cluster = emu.reg_read(UC_ARM_REG_R1)
            lookups.append(cluster)
            assert emu.reg_read(UC_ARM_REG_R0) == volume
            emu.reg_write(UC_ARM_REG_R0, links[cluster])
        elif pc == 0x02034AC0:
            translation.append(emu.reg_read(UC_ARM_REG_R0))
            emu.reg_write(UC_ARM_REG_R0, translation[-1] + 0x800000)
        elif pc == 0x020097F0:
            emu.emu_stop()
            return
        else:
            return
        emu.reg_write(UC_ARM_REG_PC, emu.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, hook)
    u.emu_start(0x02009754, 0, count=5000)
    assert lookups == [2, 5, 7]
    expected = [(DATA_LBA + (c - 2) * CLUSTER_SECTORS) * 512 + i * 0x4000
                for c in lookups for i in range(4)]
    assert translation == expected
    assert u.reg_read(UC_ARM_REG_R6) == 4 * len(expected)
    assert list(struct.unpack("<12I", u.mem_read(map_address, 48))) == [v + 0x800000 for v in expected]
    print("Stock map loop visited all three FAT clusters and emitted all twelve 16 KiB entries.")


if __name__ == "__main__":
    image = Path(sys.argv[1]).read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK
    replay(image)
