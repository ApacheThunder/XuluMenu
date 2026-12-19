#!/usr/bin/env python3
"""Run the linked top-level boot routing without performing a reset."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

BASE, STOP = 0x02000000, 0x023f0000
A, B, SELECT, UP, L, R = 1, 2, 4, 64, 512, 256


def replay(image, sym, expected, keys=0, usb=False, fat=True, dsi=False, files=(), auto=True, ready=True, saved=True):
    offset, _, base, size = struct.unpack_from("<4I", image, 32)
    assert base == BASE
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x400000)
    cpu.mem_map(0x01000000, 0x8000)
    cpu.mem_write(BASE, image[offset:offset + size])
    cpu.mem_write(sym["__dsimode"], bytes([dsi]))
    cpu.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    events = []

    def path(emu):
        at = emu.reg_read(UC_ARM_REG_R0)
        return bytes(emu.mem_read(at, 32)).split(b"\0", 1)[0].decode()

    def hook(emu, pc, _, __):
        r0 = emu.reg_read(UC_ARM_REG_R0)
        if pc == sym["scanKeys"]:
            result = 0
        elif pc == sym["keysHeld"]:
            result = keys
        elif pc == sym["keysDown"]:
            assert not dsi, "DSi startup should enter the browser without waiting for A"
            result = A
        elif pc == sym["swiWaitForVBlank"] and (not saved or not ready):
            events.append("blocked")
            emu.emu_stop()
            return
        elif pc in (sym["_Z7InitGUIb"], sym["puts"], sym["swiWaitForVBlank"]):
            result = 0
        elif pc == sym["xulu_mount_twl_cart"]:
            events.append("DSi mount")
            result = 1
        elif pc == sym["nrio_usb_detect"]:
            emu.mem_write(r0, struct.pack("<3H", 12 if usb else 0, 0, 0))
            events.append("USB probe")
            result = r0
        elif pc == sym["xulu_stock_browser_init"]:
            events.append("retail init")
            result = ready
        elif pc == sym["_ZN7browser9readStateEv"]:
            emu.mem_write(sym["_ZN7browser5prefsE"]+8*4, struct.pack("<I", auto))
            result = 0
        elif pc == sym["xulu_finish_pending_native_save"]:
            events.append("save check")
            result = saved
        elif pc == sym["fatInitDefault"]:
            events.append("mount")
            result = fat
        elif pc == sym["access"]:
            result = 0 if path(emu) in files else 0xffffffff
        elif pc in (sym["_Z11FileBrowserv"], sym["_Z14RecoveryPromptb"],
                    sym["runSRLbinary"], sym["runNdsFile"]):
            events.append({sym["_Z11FileBrowserv"]: "browser",
                           sym["_Z14RecoveryPromptb"]: "mount failure" if r0 else "shortcut",
                           sym["runSRLbinary"]: f"payload {r0}",
                           sym["runNdsFile"]: "override"}[pc])
            if pc == sym["runNdsFile"]:
                events[-1] = path(emu)
            emu.emu_stop()
            return
        else:
            return
        emu.reg_write(UC_ARM_REG_R0, int(result))
        emu.reg_write(UC_ARM_REG_PC, emu.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(sym["main"] | 1, STOP, count=10000)
    assert events == expected, (events, expected)


if __name__ == "__main__":
    elf, nds = sys.argv[1:3]
    sym = {}
    for line in subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            sym[fields[-1]] = int(fields[0], 16)
    image = Path(nds).read_bytes()
    normal = ["USB probe", "retail init", "mount"]
    replay(image, sym, normal + ["save check", "payload 0"], files=("/xmenu.dat",))
    autoruns = ("/autorun1.nds", "/autorun2.nds", "/autorun3.nds")
    for path in autoruns:
        replay(image, sym, normal + ["save check", "payload 0"], files=(path, "/xmenu.dat"))
    replay(image, sym, normal + ["save check", "/boot.nds"], files=("/boot.nds", "/udisk.nds", *autoruns))
    replay(image, sym, normal + ["save check", "/udisk.nds"], files=("/udisk.nds", *autoruns))
    replay(image, sym, normal + ["browser"], keys=B, usb=True, files=("/boot.nds", *autoruns))
    replay(image, sym, normal + ["mount failure"], fat=False)
    replay(image, sym, ["shortcut"], keys=L | R, fat=False, usb=True, files=("/boot.nds",))
    replay(image, sym, ["payload 1"], keys=L | R | A | B | UP, fat=False)
    replay(image, sym, ["USB probe", "payload 2"], usb=True)
    replay(image, sym, normal + ["save check", "payload 0"], keys=SELECT, usb=True, files=("/xmenu.dat",))
    replay(image, sym, normal + ["browser"])
    replay(image, sym, normal + ["browser"], auto=False, files=("/xmenu.dat",))
    for path in autoruns:
        replay(image, sym, normal + ["save check", "payload 0"], auto=False, files=(path,))
    for path in (*autoruns, "/boot.nds", "/udisk.nds", "/xmenu.dat"):
        replay(image, sym, normal + ["save check", "blocked"], saved=False, files=(path,))
        replay(image, sym, normal + ["blocked"], ready=False, files=(path,))
    replay(image, sym, ["DSi mount", "browser"], dsi=True)
    print("Boot browser, overrides, USB, safe mode, and no-filesystem recovery passed.")
