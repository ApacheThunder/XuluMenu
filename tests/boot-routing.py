#!/usr/bin/env python3
"""Run the linked top-level boot routing without performing a reset."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

BASE, STOP = 0x02000000, 0x023f0000
A, B, SELECT, UP, L, R = 1, 2, 4, 64, 512, 256


def replay(image, sym, expected, keys=0, usb=False, fat=True, dsi=False, files=(), auto=True, ready=True, saved=True, menu=None):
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
    # The bridge deliberately has no browser and the menu has no recovery code.
    sym = dict(sym)
    for i, key in enumerate(("scanKeys", "keysHeld", "keysDown", "xulu_mount_twl_cart",
                             "nrio_usb_detect", "_Z11FileBrowserv", "_Z14RecoveryPromptb",
                             "runSRLbinary", "runNdsFile", "access", "fatInitDefault")):
        sym.setdefault(key, -i-1)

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
        elif pc == sym["swiWaitForVBlank"] and (not saved or not ready or expected[-1]=="blocked"):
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
        elif pc == sym.get("stat"):
            assert path(emu) == "/xmenu.dat"
            st = emu.reg_read(UC_ARM_REG_R1)
            emu.mem_write(st+8,struct.pack("<I",0x8000))
            emu.mem_write(st+24,struct.pack("<Q",len(menu or b"")))
            result = 0 if menu is not None else 0xffffffff
        elif pc == sym.get("__errno"):
            result = STOP+4
            emu.mem_write(result,struct.pack("<I",2))
        elif pc == sym.get("fopen"):
            assert path(emu)=="/xmenu.dat"
            result = 1
        elif pc == sym.get("fread"):
            emu.mem_write(r0,menu[:0x214])
            result = 0x214
        elif pc == sym.get("fclose"):
            result = 0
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

    if "--split" in sys.argv:
        def linked(elf):
            lines = subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
            return {w[2]:int(w[0],16) for line in lines if len(w:=line.split())==3}
        menu = Path("xmenu.dat").read_bytes()
        bridge = Path("udisk-bridge.nds").read_bytes()
        ms = linked("arm9/xulu-menu.elf")
        bs = linked("arm9/xulu-bridge.elf")
        assert menu[12:19] == b"XUFM01\x02" and len(bridge)<=0xc0000
        assert "runSRLbinary" not in ms and "recovery_udisk_bin" not in ms
        assert not {"_Z11FileBrowserv", "bank_try_patch", "xulu_launch_native_game"} & bs.keys()
        replay(menu, ms, ["retail init","mount","browser"], files=("/boot.nds","/xmenu.dat"))
        replay(menu, ms, ["DSi mount","browser"], dsi=True)
        replay(menu, ms, ["retail init","mount","blocked"], fat=False)
        replay(bridge, bs, normal+["/xmenu.dat"], menu=menu)
        replay(bridge, bs, normal+["/xmenu.dat"], menu=menu, files=("/boot.nds",), keys=B)
        replay(bridge, bs, normal+["save check","/boot.nds"], menu=menu, files=("/boot.nds",))
        replay(bridge, bs, normal+["save check","payload 0"], menu=menu, files=autoruns)
        replay(bridge, bs, normal+["save check","blocked"], menu=menu, files=autoruns, saved=False)
        replay(bridge, bs, normal+["blocked"], menu=menu[:-1])
        broken = bytearray(menu)
        struct.pack_into("<I",broken,0x30,len(menu)-1)
        replay(bridge, bs, normal+["blocked"], menu=bytes(broken))
        stock = bytes(0x1000)
        replay(bridge, bs, normal+["save check","payload 0"], menu=stock)
        replay(bridge, bs, normal+["blocked"], menu=stock, auto=False)
        replay(bridge, bs, normal+["blocked"], menu=None)
        replay(bridge, bs, ["shortcut"], keys=L|R)
        replay(bridge, bs, ["USB probe","payload 2"], usb=True)
        print("PASS split menu DS and DSi routing, bridge priorities, recovery and truncation")
