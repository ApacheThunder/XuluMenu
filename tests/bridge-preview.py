"""Replay the SD recovery UI with Slot-1 mounting simulated on and off."""
import struct
import subprocess
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_SP)

lines = subprocess.check_output(["arm-none-eabi-nm", "arm9/disk-preview.elf"], text=True)
sym = {w[2]: int(w[0], 16) for line in lines.splitlines() if len(w:=line.split()) == 3}
assert not {"runNdsFile", "runSRLbinary", "DLDI_WriteSectors", "nrio_usb_detect",
            "disk_run", "disk_plan_read", "nand_program_page", "nand_erase_block",
            "xulu_finish_pending_native_save"} & sym.keys()
rom = Path("XuluDiskTest.dsi").read_bytes()
off, _, base, n = struct.unpack_from("<4I", rom, 32)
A, B, UP, DOWN, R, L, X, Y = 1, 2, 64, 128, 256, 512, 1024, 2048


def replay(mount, bad_tool=False):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x02000000, 0x400000)
    cpu.mem_write(base, rom[off:off+n])
    cpu.mem_write(sym["__dsimode"], bytes([1]))
    cpu.reg_write(UC_ARM_REG_SP, 0x023eff00)
    # Thumb return false, with no call to the write driver.
    assert cpu.mem_read(sym["write_twl_save_sectors"],4) == bytes.fromhex("00207047")
    events, stages, selections = [], [], []
    enabled = False
    summaries = []
    buttons = [A, B, UP, A, X, Y, UP, A, DOWN, DOWN, DOWN, A, DOWN, A, R, L, Y, X, DOWN, DOWN, A, DOWN, A]

    def hook(c, pc, size, context):
        nonlocal enabled
        result = 0
        if pc == sym["fifoSendValue32"]:
            assert c.reg_read(UC_ARM_REG_R0) == 9
            enabled = bool(c.reg_read(UC_ARM_REG_R1))
            result = 1
        elif pc == sym["bridgeDisplay"]:
            addr = sym["_ZN6bridgeL6reportE"] + 6*7*72+16
            stage, selected = struct.unpack("<II", c.mem_read(addr, 8))
            if stage: stages.append(stage)
            selections.append(selected)
            if not stage and events:
                report=addr-16
                page=struct.unpack("<I", c.mem_read(report,4))[0]
                ptr=struct.unpack("<I", c.mem_read(report+12,4))[0]
                reason=bytes(c.mem_read(ptr,48)).split(b"\0",1)[0]
                summaries.append((page,reason))
        elif pc == sym["keysDown"]:
            assert enabled
            if not buttons:
                c.emu_stop()
                return
            result = buttons.pop(0)
        elif pc == sym["checkSRLbinary"]:
            assert not enabled
            events.append(c.reg_read(UC_ARM_REG_R0))
            result = 0xffffffff if bad_tool and events[-1]==1 else 65536
        elif pc == sym["xulu_mount_twl_cart"]:
            events.append("mount")
            result = mount
        elif pc == sym["bridge_sram_sample"]:
            events.append("sram")
            result=3
        elif pc == sym["keysHeld"]:
            result=0
        elif pc == sym["statvfs"]:
            result = 0xffffffff
        elif pc == sym["_ZN6bridge9scanFilesERNS_6ReportE"]:
            events.append("scan")
        elif pc == sym["bridgeFiles"]:
            events.append("files")
        elif pc not in (sym["swiWaitForVBlank"],sym["scanKeys"],sym["_ZN7browser9readStateEv"]):
            return
        c.reg_write(UC_ARM_REG_R0, result)
        c.reg_write(UC_ARM_REG_PC, c.reg_read(UC_ARM_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, hook)
    cpu.emu_start(sym["main"] | 1, 0x023f0000, count=200000)
    assert not buttons and cpu.reg_read(UC_ARM_REG_PC) == sym["keysDown"]
    assert events == ["files",0,1,2,"mount"] + (["scan","sram","scan","sram","scan"] if mount else ["mount"]*2), events
    assert set(stages) == set(range(1,7 if mount else 5)), stages
    assert set(selections) == set(range(8)), selections
    if mount:
        # The mock reports an unavailable statvfs. A tool error outranks it.
        assert (4,b"Check built-in tools") in summaries if bad_tool else (1,b"Space unavailable") in summaries
        assert (3,b"Check complete") in summaries
        assert summaries[-1]==(1,b"Space unavailable")
    else:
        assert summaries[-1]==(1,b"FAT mount failed")
    print("PASS read-only preview, eight actions, full scan and quick reports, mount",mount)


for available in (0,1):
    replay(available)
replay(1, bad_tool=True)
