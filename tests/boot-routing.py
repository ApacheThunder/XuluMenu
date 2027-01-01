#!/usr/bin/env python3
"""Run the linked top-level boot routing without performing a reset."""
from pathlib import Path
import struct
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

X, Y = 1024, 2048
BASE, STOP = 0x02000000, 0x023f0000
A, B, SELECT, UP, L, R = 1, 2, 4, 64, 512, 256


def slot2(cpu, sym, d14, d12):
    """Load the linked probe as crt0 does and supply only the Slot-2 registers."""
    start = sym["__itcm_start"]
    cpu.mem_write(start, bytes(cpu.mem_read(sym["__itcm_lma"], sym["__itcm_end"]-start)))
    control, cmd, data = 0x04000204, 0x09fffffe, 0x09fdfffe
    for addr in (control, cmd, data, 0x08e00000, 0x08e40000):
        cpu.mem_map(addr & ~4095, 4096)
    cpu.mem_write(control, struct.pack("<H", 0x4080))
    cpu.mem_write(0x08e00000, struct.pack("<H", d14 & 65535))
    cpu.mem_write(0x08e40000, struct.pack("<H", d14 >> 16))
    reads = []

    def read(emu, access, addr, size, value, context):
        assert size == 2 and emu.mem_read(cmd,2) == b"\xfd\0"
        assert emu.mem_read(control,2) == b"\x0f\x40"
        emu.mem_write(data, bytes((d12[len(reads)], 0xff)))
        reads.append(addr)

    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=data, end=data)
    return reads


def ds_mount(image, sym):
    """Run the actual mount selector, with only platform I/O stubbed."""
    offset,_,base,size=struct.unpack_from("<4I",image,32)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(BASE,0x400000)
    cpu.mem_write(base,image[offset:offset+size])
    calls=[]
    def stub(u,pc,_,name):
        calls.append(name)
        result=1
        if name=="dldiGetInternal":
            result=STOP+32 if identity else 0
        elif name=="fatMountSimple":
            interface=u.reg_read(UC_ARM_REG_R1)
            assert bytes(u.mem_read(interface,4))==b"NRIO"
            callbacks=struct.unpack("<6I",u.mem_read(interface+8,24))
            for ptr,fn in zip(callbacks,("Startup","IsInserted","ReadSectors","WriteSectors","ClearStatus","Shutdown")):
                assert ptr&~1==sym["DLDI_"+fn]
            result=int(mount)
        elif name=="chdir":
            assert bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0),6))==b"fat:/\0"
            result=int(not folder)
        u.reg_write(UC_ARM_REG_R0,result)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for name in ("dldiGetInternal","fatInitDefault","fatMountSimple","sysSetCardOwner","chdir"):
        cpu.hook_add(UC_HOOK_CODE,stub,name,begin=sym[name],end=sym[name])
    for identity,mount,folder in [(b"NRIO",1,1),(b"NRIO",0,1),(b"NRIO",1,0),(b"DLDI",1,1),(None,1,1)]:
        calls.clear()
        if identity: cpu.mem_write(STOP+32,identity)
        cpu.reg_write(UC_ARM_REG_SP,STOP-16)
        cpu.reg_write(UC_ARM_REG_LR,STOP|1)
        cpu.emu_start(sym["xulu_mount_ds_cart"]|1,STOP,count=200)
        assert cpu.reg_read(UC_ARM_REG_PC)==STOP
        assert cpu.reg_read(UC_ARM_REG_R0)==int(mount and folder)
        expected=["sysSetCardOwner","fatMountSimple"]+["chdir"]*mount if identity==b"NRIO" else ["fatInitDefault"]
        assert calls==["dldiGetInternal"]+expected,calls
        assert cpu.mem_read(sym["linked_ds"],1)[0]==int(identity==b"NRIO" and mount and folder)
    print("PASS linked DS NRIO callbacks, mount errors, foreign and absent DLDI fallback")


def quiet_log(image,sym):
    # No LCD memory is mapped. A quiet write must still record the reason.
    offset,_,base,size=struct.unpack_from("<4I",image,32)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(base,0x400000)
    cpu.mem_write(base,image[offset:offset+size])
    start=sym["__bss_start__"]
    cpu.mem_write(start,bytes(sym["__bss_end__"]-start))
    cpu.mem_write(sym["_ZN6bridgeL7captureE"],b"\1")
    msg=b"\x1b[2JWriting previous save...\nSave read failed.\n"
    cpu.mem_write(STOP+64,msg)
    for reg,val in ((UC_ARM_REG_R2,STOP+64),(UC_ARM_REG_R3,len(msg)),
                    (UC_ARM_REG_SP,STOP-128),(UC_ARM_REG_LR,STOP|1)):
        cpu.reg_write(reg,val)
    cpu.emu_start(sym["_ZN2uiL12writeConsoleEP6_reentPvPKcj"]|1,STOP,count=100000)
    assert cpu.reg_read(UC_ARM_REG_PC)==STOP and cpu.reg_read(UC_ARM_REG_R0)==len(msg)
    messages=sym["_ZN6bridgeL6reportE"]+5*7*72
    for i,line in enumerate((b"Writing previous save...",b"Save read failed.")):
        assert bytes(cpu.mem_read(messages+i*72+4,64)).split(b"\0")[0]==line
    print("PASS quiet writeback captures messages without initialized video")


def replay(image, sym, expected, keys=0, usb=False, fat=True, dsi=False, files=(), auto=True, ready=True, saved=True, menu=None, buttons=None,
           fault=None, lookups=None, reason=None, trace=None, browse=False, board=None, boot_verbose=False, quiet=False, format_keys=False, formatted=None):
    offset, _, base, size = struct.unpack_from("<4I", image, 32)
    assert base == BASE
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(BASE, 0x400000)
    cpu.mem_map(0x01000000, 0x8000)
    cpu.mem_write(BASE, image[offset:offset + size])
    if board:
        reads = slot2(cpu, sym, *board[:2])
    start = sym["__bss_start__"]
    cpu.mem_write(start,bytes(sym["__bss_end__"]-start))
    cpu.mem_write(sym["__dsimode"], bytes([dsi]))
    cpu.reg_write(UC_ARM_REG_SP, STOP - 0x100)
    cpu.reg_write(UC_ARM_REG_LR, STOP)
    events = []
    screens = []
    checked = []
    presses = list(buttons or [])
    directory = iter(())
    xy_enabled = False
    repeat = 0
    header_reads = 0
    menu_pos = 0
    if browse:
        send = next(addr for name,addr in sym.items() if name.startswith("_ZN6bridgeL4sendE"))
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
        nonlocal directory, repeat, header_reads, xy_enabled, menu_pos
        r0 = emu.reg_read(UC_ARM_REG_R0)
        if keys&B and buttons is None and pc in (sym.get("stat"),sym.get("access"),
                                               sym.get("fopen"),sym.get("_ZN7browser9readStateEv")):
            raise AssertionError("B boot consulted an override, menu or settings")
        if pc == sym.get("bridgeFiles"):
            if browse:
                return
            events.append("lite")
            result = 0
        elif browse and pc in (sym["_ZN2ui12clearConsoleEv"],
                             sym["_ZN6bridge4Lite4drawERNS_6CanvasEb"],
                             send):
            result = 0
        elif browse and pc == sym["opendir"]:
            assert path(emu) == "fat:/"
            directory = iter([".hidden.nds"] + [name[5:] for name in files])
            result = 0 if fault == "root" else 1
        elif browse and pc == sym["readdir"]:
            name = next(directory, None)
            result = STOP+64 if name else 0
            if name:
                # devkitARM dirent has d_name after d_ino and d_type.
                emu.mem_write(result+5, name.encode()+bytes(1))
        elif browse and pc == sym["closedir"]:
            result = 0
        elif browse and pc == sym["keysDownRepeat"]:
            result = repeat
        elif pc == sym.get("_ZN2ui14connectConsoleEv"):
            result = 0
        elif pc in (sym.get("bridgeVideo"),sym.get("bridgeDisplay")):
            if quiet:
                raise AssertionError("Quiet stock startup touched video")
            if pc == sym.get("bridgeDisplay"):
                screens.append(pc)
            result = 0
        elif pc == sym.get("_ZN6bridge14stockMenuCheckEPKc"):
            events.append("stock check")
            if fault in ("real menu","short menu"): return
            result=0
        elif pc == sym.get("checkSRLbinary"):
            assert not xy_enabled
            events.append(f"test {r0}")
            result = 65536
        elif pc == sym["_Z14RecoveryPromptb"] and buttons is not None:
            return
        elif pc == sym.get("fifoSendValue32") and "bridgeFiles" in sym:
            assert r0 == 9
            xy_enabled = bool(emu.reg_read(UC_ARM_REG_R1))
            result = 1
        elif pc == sym.get("disk_plan_read"):
            assert format_keys
            events.append("format plan")
            sectors=0x400000 if fault=="large" or (fault=="changed plan" and events.count("format plan")==2) else 0x200000
            emu.mem_write(r0,struct.pack("<6I",1,sectors,128,0,0,0))
            result = int(fault!="bad plan")
        elif pc == sym.get("fatUnmount"):
            assert format_keys and path(emu)=="fat:"
            events.append("unmount")
            result = 0
        elif format_keys and pc == sym.get("FindDevice"):
            assert path(emu)=="fat:/"
            result = 0xffffffff
        elif pc == sym.get("disk_run"):
            assert format_keys
            events.append(("format",emu.reg_read(UC_ARM_REG_R1),emu.reg_read(UC_ARM_REG_R2)))
            if formatted is None:
                emu.emu_stop()
                return
            out=struct.unpack("<I",emu.mem_read(emu.reg_read(UC_ARM_REG_SP),4))[0]
            emu.mem_write(out,struct.pack("<4I",5,0,0,488064))
            result=1
        elif formatted is not None and pc==sym["DLDI_Startup"]:
            events.append("reopen")
            result=1
        elif formatted is not None and pc==sym["DLDI_ReadSectors"]:
            assert r0==0 and emu.reg_read(UC_ARM_REG_R1)==1
            events.append("read back")
            if formatted: emu.mem_write(emu.reg_read(UC_ARM_REG_R2),formatted)
            result=int(bool(formatted))
        elif formatted is not None and pc==sym["DLDI_Shutdown"]:
            events.append("closed")
            result=1
        elif formatted is not None and events and events[-1]=="closed" and pc==sym["swiWaitForVBlank"]:
            emu.emu_stop()
            return
        elif pc == sym["scanKeys"]:
            result = 0
        elif pc == sym["keysHeld"]:
            if format_keys and len(presses)<len(buttons): result=repeat
            else: result = keys if xy_enabled or "bridgeFiles" not in sym else keys & ~(X|Y)
        elif pc == sym["keysDown"]:
            assert not dsi, "DSi startup should enter the browser without waiting for A"
            if buttons is not None and not presses:
                emu.emu_stop()
                return
            result = presses.pop(0) if presses else A
            if "bridgeFiles" in sym and result & (X|Y):
                assert xy_enabled, "ARM7 X/Y sampling disabled"
            repeat = result
        elif pc == sym["swiWaitForVBlank"] and buttons is None and (events or not xy_enabled) and (not saved or not ready or expected[-1]=="blocked"):
            events.append("blocked")
            emu.emu_stop()
            return
        elif pc in (sym["_Z7InitGUIb"], sym["puts"], sym["swiWaitForVBlank"]):
            result = 0
        elif pc == sym["xulu_mount_twl_cart"]:
            events.append("DSi mount")
            result = 1
        elif pc == sym["nrio_usb_detect"]:
            if board:
                events.append("USB probe")
                return
            emu.mem_write(r0, struct.pack("<3H", 12 if usb else 0, 0, 0))
            events.append("USB probe")
            result = r0
        elif pc == sym["xulu_stock_browser_init"]:
            events.append("retail init")
            result = ready
        elif pc == sym["_ZN7browser9readStateEv"]:
            emu.mem_write(sym["_ZN7browser5prefsE"]+8*4, struct.pack("<I", auto))
            emu.mem_write(sym["_ZN7browser5prefsE"]+9*4, struct.pack("<I", boot_verbose))
            result = 0
        elif pc == sym["xulu_finish_pending_native_save"]:
            events.append("save check")
            result = saved
        elif pc in (sym["fatInitDefault"],sym.get("xulu_mount_ds_cart")):
            events.append("mount")
            result = fat
        elif pc == sym.get("stat"):
            name = path(emu)
            if not name.startswith("fat:/DSYSTEM/LASTSAVE.SDB"): checked.append(name)
            st = emu.reg_read(UC_ARM_REG_R1)
            exists = menu is not None if name == "/xmenu.dat" else name in files
            length = len(menu or b"") if name == "/xmenu.dat" else 4096
            if browse: length = len(menu)
            mode = 0x4000 if fault == (name,"directory") else 0x8000
            emu.mem_write(st+8,struct.pack("<I",mode))
            emu.mem_write(st+24,struct.pack("<Q",0 if fault == (name,"empty") else length))
            result = 0 if exists and fault != (name,"io") else 0xffffffff
        elif pc == sym.get("__errno"):
            result = STOP+4
            code = 5 if fault=="journal" or (checked and fault == (checked[-1],"io")) else 2
            emu.mem_write(result,struct.pack("<I",code))
        elif browse and pc == sym.get("fopen"):
            events.append("check " + path(emu))
            result = 1
        elif browse and pc == sym.get("fread"):
            size = emu.reg_read(UC_ARM_REG_R2)
            assert size == 0x160
            emu.mem_write(r0, menu[:size])
            header_reads += 1
            result = size - int(fault == ("short", header_reads))
        elif pc == sym.get("fopen") and path(emu)=="fat:/DSYSTEM/LASTSAVE.SDB":
            events.append("journal")
            result = 0
        elif pc == sym.get("fopen"):
            assert path(emu)=="/xmenu.dat"
            result = 0 if fault == ("/xmenu.dat","open") else 1
            menu_pos=0
        elif fault in ("real menu","short menu") and pc in (sym.get("fgetc"),sym.get("ferror")):
            result=0xffffffff if pc==sym.get("fgetc") else 0
        elif fault in ("real menu","short menu") and pc==sym.get("fread"):
            result=emu.reg_read(UC_ARM_REG_R2)
            if fault=="short menu" and menu_pos: result-=1
            chunk=menu[menu_pos:menu_pos+result]
            assert len(chunk)==result
            emu.mem_write(r0,chunk)
            menu_pos+=result
        elif pc == sym.get("fread"):
            emu.mem_write(r0,menu[:0x214])
            result = 0x213 if fault == ("/xmenu.dat","read") else 0x214
        elif pc == sym.get("fclose"):
            result = 1 if fault == ("/xmenu.dat","close") else 0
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
                if browse:
                    assert emu.reg_read(UC_ARM_REG_R1) == 1
                    argv = emu.reg_read(UC_ARM_REG_R2)
                    assert struct.unpack("<I", emu.mem_read(argv,4))[0] == r0
            if fault=="handoff" and pc in (sym["runSRLbinary"],sym["runNdsFile"]):
                result=0xffffffff
            else:
                emu.emu_stop()
                return
        else:
            return
        emu.reg_write(UC_ARM_REG_R0, int(result))
        emu.reg_write(UC_ARM_REG_PC, emu.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(sym["main"] | 1, STOP, count=300000 if fault=="real menu" else 100000)
    if browse and (fault == "handoff" or not events[-1].startswith("fat:/")):
        assert cpu.reg_read(UC_ARM_REG_PC) == sym["keysDown"], events
    assert events == expected and not presses, (events, expected, presses)
    if lookups is not None:
        assert checked==list(lookups),(checked,lookups)
    if reason is not None or trace is not None:
        # ARM9 Report has six pages of seven 72-byte rows.
        report=sym["_ZN6bridgeL6reportE"]
        if reason is not None:
            addr=struct.unpack("<I",cpu.mem_read(report+6*7*72+12,4))[0]
            actual=bytes(cpu.mem_read(addr,64)).split(b"\0",1)[0].decode()
            assert actual==reason,(actual,reason)
        if trace is not None:
            rows=[bytes(cpu.mem_read(report+i*72+4,64)).split(b"\0",1)[0].decode()
                  for i in range(7)]
            assert trace in rows,(trace,rows)
    if board:
        _, _, model, identity = board
        system = sym["_ZN6bridgeL6reportE"] + 7*72
        values = [bytes(cpu.mem_read(system+72*i+4,64)).split(b"\0",1)[0].decode()
                  for i in range(2)]
        assert values == [model, identity], values
        assert len(reads) == (0 if model == "D14" else 3)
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
        ds_mount(menu, ms)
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
        quiet_log(bridge,bs)
        normal = ["USB probe", "retail init", "mount"]
        autoruns = ("/autorun1.nds", "/autorun2.nds", "/autorun3.nds")
        replay(bridge, bs, normal+["mount failure"], fat=False)
        replay(bridge, bs, ["payload 1"], keys=L|R|A|B|UP, fat=False)
        replay(bridge, bs, normal+["save check","/udisk.nds"], files=("/udisk.nds", *autoruns))
        replay(bridge, bs, normal+["/xmenu.dat"], keys=SELECT, usb=True, menu=menu)
        for path in autoruns:
            replay(bridge, bs, normal+["save check","payload 0"], auto=False, files=(path,))
        replay(bridge, bs, normal+["/xmenu.dat"], menu=menu)
        # Run the linked minimal browser up to the loader boundary.
        apps = tuple(f"fat:/Tool{i}.NDS" for i in range(8))
        def browse_case(buttons, checks=(), save=False, launch=False, **kwargs):
            expected = normal + ["check "+apps[i] for i in checks]
            if save: expected.append("save check")
            if launch: expected.append(apps[checks[-1]])
            replay(bridge, bs, expected, keys=B, buttons=buttons, browse=True,
                   files=apps, menu=menu, **kwargs)
        down = 128
        browse_case([B])
        browse_case([], fault="root", reason="Cannot open N-Card root")
        browse_case([A,B,B], [0])
        browse_case([A,A], [0,0], save=True, launch=True)
        browse_case([R,down,down,A,UP,L,A], [7,7], save=True, launch=True)
        browse_case([R,L,UP,A,A], [0,0], save=True, launch=True)
        browse_case([A,B], [0], fault=("short",1))
        browse_case([A,A,B], [0,0], fault=("short",2))
        browse_case([A,A,down,A,B], [0,0], save=True, saved=False,
                    reason="Save writeback failed")
        browse_case([A,A], [0,0], save=True, launch=True, fault="handoff",
                    reason="Homebrew launch failed")
        print("PASS minimal browser navigation, cancel, save lock and homebrew handoff")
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
        assert replay(bridge, bs, normal+["save check","payload 0"], menu=stock,quiet=True)==0
        assert replay(bridge, bs, normal+["save check","payload 0"], menu=stock,boot_verbose=True)>0
        assert replay(bridge, bs, normal+["save check","payload 0"], menu=stock,keys=X)>0
        assert replay(bridge, bs, normal+["save check","blocked"], menu=stock,saved=False,reason="Save writeback failed")>0
        replay(bridge, bs, normal+["blocked"], menu=stock, auto=False)
        replay(bridge, bs, normal+["lite","blocked"], menu=None)
        replay(bridge, bs, ["shortcut"], keys=L|R)
        replay(bridge, bs, normal+["journal","payload 2"], usb=True)
        replay(bridge,bs,["lite"]+normal+["journal","payload 0"],keys=L|R,buttons=[down,A,UP,UP,A,A])
        replay(bridge,bs,[],keys=L|R,buttons=[UP,A,B])
        replay(bridge,bs,["USB probe"],keys=L|R,buttons=[down,down,A],reason="No USB adapter")
        replay(bridge,bs,["USB probe"],keys=L|R,buttons=[down,down,A,B],usb=True)
        replay(bridge,bs,["USB probe"]+normal+["journal","payload 2"],
               keys=L|R,buttons=[down,down,A,A],usb=True)
        replay(bridge,bs,normal,usb=True,fault="journal",buttons=[],
               reason="Check pending save")
        replay(bridge,bs,normal,usb=True,fat=False,buttons=[],reason="USB needs readable FAT")
        assert "bridgeFiles" not in ms and "load_bin" not in bs and "bridge_loader_bin" in bs
        assert not replay(bridge,bs,normal+["/xmenu.dat"],menu=menu)
        assert replay(bridge,bs,normal+["/xmenu.dat"],menu=menu,keys=X)>=5
        assert replay(bridge,bs,normal+["journal","payload 0"],keys=L|R,buttons=[R,L,Y,UP,A,A])>=4
        replay(bridge,bs,normal+["/xmenu.dat"],keys=L|R,buttons=[A],menu=menu)
        replay(bridge,bs,["test 0","test 1","test 2"]+normal,keys=L|R,buttons=[X],fat=False)
        replay(bridge,bs,normal+["save check"],files=("/boot.nds",),buttons=[UP,A],saved=False)
        print("PASS quiet and verbose boots, recovery controls, unmounted scan, save failure lock")
        print("PASS split menu DS and DSi routing, bridge priorities, recovery and truncation")

        # Probe both controller families, range boundaries and floating buses.
        for board in (
            (0x158100, (), "D14", "1581 / 00"),
            (0x1582ab, (), "D14", "1582 / AB"),
            (0x1583ff, (), "D14", "1583 / FF"),
            (0x1580ff, (0x12,0x10,0xff), "D12", "1012 / 00"),
            (0x158400, (0x21,0x12,0x12), "D12", "1221 / 00"),
            (0xffffff, (255,)*3, "Not detected", "--"),
            (0, (0,)*3, "Not detected", "--"),
            (0, (0x55,)*3, "Not detected", "--"),
        ):
            for held in (0, X, SELECT, B):
                if held == B: end = normal+["lite","blocked"]
                elif held == SELECT or board[2] == "Not detected":
                    end = normal+["save check","payload 0"]
                else: end = normal+["journal","payload 2"]
                replay(bridge,bs,end,keys=held,board=board,menu=stock)
        print("PASS 32 linked Slot-2 probe, system report and boot routes")

        # Exhaust all override subsets, both Auto XMenu settings and all
        # menu states. Stock uDisk owns the numbered files after handoff.
        order=("/boot.nds","/udisk.nds",*autoruns)
        for mask in range(32):
            active=[p for i,p in enumerate(order) if mask & (1<<i)]
            for auto in (False,True):
                for candidate in (menu,stock,None,menu[:-1]):
                    if active:
                        winner=active[0]
                        end=["save check",winner if winner in order[:2] else "payload 0"]
                        paths=order[:order.index(winner)+1]
                    else:
                        winner=None
                        paths=(*order,"/xmenu.dat")
                        if candidate==menu: end=["/xmenu.dat"]
                        elif candidate==stock: end=["save check","payload 0"] if auto else ["blocked"]
                        else: end=["lite","blocked"]
                    replay(bridge,bs,normal+end,menu=candidate,auto=auto,files=active,
                           lookups=paths,trace=winner[1:] if winner else "None")
        print("PASS 256 boot priority cases including exact lookup order and trace")
        for i,name in enumerate(order):
            for failure in ("io","empty","directory"):
                replay(bridge,bs,normal+["blocked"],menu=menu,files=order[i:],
                       fault=(name,failure),lookups=order[:i+1],trace=name[1:],
                       reason="Boot file read error" if failure=="io" else "Invalid boot file")
        for failure in ("io","open","read","close"):
            replay(bridge,bs,normal+["blocked"],menu=menu,fault=("/xmenu.dat",failure),
                   lookups=(*order,"/xmenu.dat"),reason="Cannot read xmenu.dat",trace="Read error")
        print("PASS 19 lookup, file type and I/O failures stop in recovery")
        # Hold each subset of the stage-2 chord with USB and boot.nds present.
        for mask in range(32):
            held=sum(key for i,key in enumerate((L,R,A,B,UP)) if mask & (1<<i))
            if held==L|R|A|B|UP: expected=["payload 1"]
            elif held&(L|R)==L|R: expected=["shortcut"]
            elif held&B: expected=normal+["lite","blocked"]
            else: expected=normal+["journal","payload 2"]
            replay(bridge,bs,expected,keys=held,usb=True,files=order,menu=menu,lookups=())
        print("PASS all 32 stage-2 key combinations against USB, files and recovery")

        # Returning from a handoff is a failure. Show it in recovery and
        # do not silently launch the next file in the priority list.
        for keys,usb,files,expected in (
            (0,False,order,normal+["save check","/boot.nds"]),
            (0,False,order[1:],normal+["save check","/udisk.nds"]),
            (X,False,(),normal+["/xmenu.dat"]),
            (0,False,autoruns,normal+["save check","payload 0"]),
            (L|R|A|B|UP,True,order,["payload 1"]),
            (0,True,order,normal+["journal","payload 2"]),
        ):
            reason="File launch failed" if expected[-1].startswith("/") else "Built-in loader failed"
            assert replay(bridge,bs,expected,keys=keys,usb=usb,files=files,menu=menu,
                          buttons=[],fault="handoff",reason=reason,trace="Returned -1")
        print("PASS six returned handoffs preserve the diagnostic in recovery")
