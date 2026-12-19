#!/usr/bin/env python3
"""Run the linked top-level boot routing without performing a reset."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

X, Y = 1024, 2048
BASE, STOP = 0x02000000, 0x023f0000
A, B, SELECT, UP, L, R = 1, 2, 4, 64, 512, 256


def replay(image, sym, expected, keys=0, usb=False, fat=True, dsi=False, files=(), auto=True, ready=True, saved=True, menu=None, buttons=None):
    offset, _, base, size = struct.unpack_from("<4I", image, 32)
    assert base == BASE
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x400000)
    cpu.mem_map(0x01000000, 0x8000)
    cpu.mem_write(BASE, image[offset:offset + size])
    start = sym["__bss_start__"]
    cpu.mem_write(start,bytes(sym["__bss_end__"]-start))
    cpu.mem_write(sym["__dsimode"], bytes([dsi]))
    cpu.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    events = []
    screens = []
    presses = list(buttons or [])
    # XuluDisk has its own minimal browser. Neither menu contains recovery.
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
        if keys&B and buttons is None and pc in (sym.get("stat"),sym.get("access"),
                                               sym.get("fopen"),sym.get("_ZN7browser9readStateEv")):
            raise AssertionError("B boot consulted an override, menu or settings")
        if pc == sym.get("bridgeFiles"):
            events.append("lite")
            result = 0
        elif pc in (sym.get("bridgeVideo"),sym.get("bridgeDisplay")):
            if pc == sym.get("bridgeDisplay"):
                screens.append(pc)
            result = 0
        elif pc == sym.get("checkSRLbinary"):
            events.append(f"test {r0}")
            result = 65536
        elif pc == sym["_Z14RecoveryPromptb"] and buttons is not None:
            return
        elif pc == sym["scanKeys"]:
            result = 0
        elif pc == sym["keysHeld"]:
            result = keys
        elif pc == sym["keysDown"]:
            assert not dsi, "DSi startup should enter the browser without waiting for A"
            if buttons is not None and not presses:
                emu.emu_stop()
                return
            result = presses.pop(0) if presses else A
        elif pc == sym["swiWaitForVBlank"] and buttons is None and (not saved or not ready or expected[-1]=="blocked"):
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
    cpu.emu_start(sym["main"] | 1, STOP, count=100000)
    assert events == expected and not presses, (events, expected, presses)
    return len(screens)


if __name__ == "__main__":
    def linked(elf):
        lines = subprocess.check_output(["arm-none-eabi-nm", elf], text=True).splitlines()
        return {w[2]:int(w[0],16) for line in lines if len(w:=line.split())==3}

    ms = linked("arm9/xulumenu-twl.elf")
    recovery = {"runSRLbinary", "recovery_udisk_bin", "recovery_stage2_bin",
                "recovery_nriousb_bin", "udiskloader_bin", "_Z14RecoveryPromptb", "nrio_usb_detect"}
    browser = {"_Z11FileBrowserv", "bank_try_patch", "xulu_launch_native_game",
               "hbmenu_bannerBitmap", "consolebgBitmap", "menu_dsi_bin", "xulu_spinner_step"}
    assert browser <= ms.keys() and not recovery & ms.keys()
    for name, signature in (("xulumenu.dsi", b"XUTW01\x03"), ("xmenu.dat", b"XUFM01\x02")):
        menu = Path(name).read_bytes()
        assert menu[12:19] == signature and b"Boot stock uDisk" not in menu
        replay(menu, ms, ["retail init","mount","browser"], keys=L|R, usb=True,
               files=("/boot.nds","/xmenu.dat"))
        replay(menu, ms, ["DSi mount","browser"], dsi=True, keys=L|R)
        replay(menu, ms, ["retail init","mount","blocked"], fat=False)
        replay(menu, ms, ["retail init","blocked"], ready=False)
        print("PASS", name, "browser only, mount errors stop without recovery")

    if "--split" in sys.argv:
        bridge = Path("XuluDisk.nds").read_bytes()
        bs = linked("arm9/xulu-bridge.elf")
        assert len(bridge)<=0xc0000 and b"Boot stock uDisk" in bridge
        banner=struct.unpack_from("<I",bridge,0x68)[0]
        for i in range(6):
            start=banner+0x240+256*i
            assert bridge[start:start+256].decode("utf-16le").rstrip("\0")=="XuluDisk"
        assert recovery <= bs.keys() and not (browser | {"menu_ds_bin"}) & bs.keys()
        normal = ["USB probe", "retail init", "mount"]
        autoruns = ("/autorun1.nds", "/autorun2.nds", "/autorun3.nds")
        replay(bridge, bs, normal+["mount failure"], fat=False)
        replay(bridge, bs, ["payload 1"], keys=L|R|A|B|UP, fat=False)
        replay(bridge, bs, normal+["save check","/udisk.nds"], files=("/udisk.nds", *autoruns))
        replay(bridge, bs, normal+["/xmenu.dat"], keys=SELECT, usb=True, menu=menu)
        for path in autoruns:
            replay(bridge, bs, normal+["save check","payload 0"], auto=False, files=(path,))
        replay(bridge, bs, normal+["/xmenu.dat"], menu=menu)
        # The simulated browser returns immediately, leaving recovery on screen.
        for candidate in (menu, menu[:-1], None, bytes(0x1000)):
            replay(bridge, bs, normal+["lite","blocked"], menu=candidate, keys=B,
                   files=("/boot.nds", "/udisk.nds", *autoruns), usb=True)
        replay(bridge, bs, normal+["lite","blocked"], menu=menu, keys=B|SELECT, auto=False)
        replay(bridge, bs, normal+["mount failure"], keys=B, fat=False)
        replay(bridge, bs, normal+["blocked"], keys=B, ready=False)
        replay(bridge, bs, ["shortcut"], keys=L|R|B, usb=True)
        print("PASS B enters XuluDisk files before settings, overrides or xmenu.dat")
        replay(bridge, bs, normal+["save check","/boot.nds"], menu=menu, files=("/boot.nds",))
        replay(bridge, bs, normal+["save check","payload 0"], menu=menu, files=autoruns)
        replay(bridge, bs, normal+["save check","blocked"], menu=menu, files=autoruns, saved=False)
        replay(bridge, bs, normal+["lite","blocked"], menu=menu[:-1])
        broken = bytearray(menu)
        struct.pack_into("<I",broken,0x30,len(menu)-1)
        replay(bridge, bs, normal+["lite","blocked"], menu=bytes(broken))
        stock = bytes(0x1000)
        replay(bridge, bs, normal+["save check","payload 0"], menu=stock)
        replay(bridge, bs, normal+["blocked"], menu=stock, auto=False)
        replay(bridge, bs, normal+["lite","blocked"], menu=None)
        replay(bridge, bs, ["shortcut"], keys=L|R)
        replay(bridge, bs, ["USB probe","payload 2"], usb=True)
        replay(bridge,bs,["lite","payload 0"],keys=L|R,buttons=[128,A])
        assert "bridgeFiles" not in ms and "load_bin" not in bs and "bridge_loader_bin" in bs
        assert not replay(bridge,bs,normal+["/xmenu.dat"],menu=menu)
        assert replay(bridge,bs,normal+["/xmenu.dat"],menu=menu,keys=X)>=5
        assert replay(bridge,bs,["payload 0"],keys=L|R,buttons=[R,L,Y,A])>=4
        replay(bridge,bs,normal+["/xmenu.dat"],keys=L|R,buttons=[B],menu=menu)
        replay(bridge,bs,["test 0","test 1","test 2"]+normal,keys=L|R,buttons=[X],fat=False)
        replay(bridge,bs,normal+["save check"],files=("/boot.nds",),buttons=[A],saved=False)
        print("PASS quiet and verbose boots, recovery controls, unmounted scan, save failure lock")
        print("PASS split menu DS and DSi routing, bridge priorities, recovery and truncation")
