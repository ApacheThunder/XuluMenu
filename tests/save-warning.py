"""Run the compiled warning and DS cancellation path with injected key frames."""
from pathlib import Path
import struct
import subprocess
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R2, UC_ARM_REG_SP

rows = subprocess.check_output(["arm-none-eabi-nm","arm9/xulumenu-twl.elf"],text=True).splitlines()
sym = {f[2]:int(f[0],16) for row in rows if len(f:=row.split())==3}
stop = 0x023ff000

def run(file, choice):
    image = Path(file).read_bytes()
    offset, _, base, size = struct.unpack_from("<4I",image,32)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(base,0x1000000)
    cpu.mem_map(0x04000000,0x1000)
    cpu.mem_write(base,image[offset:offset+size])
    cpu.mem_write(sym["__dsimode"],b"\0")
    cpu.reg_write(UC_ARM_REG_SP,stop-0x100)
    cpu.reg_write(UC_ARM_REG_LR,stop|1)
    events=[]
    # Enter with A held. Ignore D-pad, then press A, B or both.
    held=[1,1,0,choice,0]
    down=[0,16,choice]
    def hook(u,pc,_,key):
        result=0
        if key=="keysHeld": result=held.pop(0)
        elif key=="keysDown": result=down.pop(0)
        elif key=="puts":
            events.append(bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0),192)).split(b"\0",1)[0])
        elif key in ("fopen","map_file_stat"): result=1
        elif key=="fread":
            result=u.reg_read(UC_ARM_REG_R2)
            u.mem_write(u.reg_read(UC_ARM_REG_R0),bytes(result))
        elif key=="xulu_launch_selector": result=4
        elif key=="xulu_prepare_retail_save":
            events.append("cancel")
            result=2
        elif key in ("launch_prompt","prepare_b7_map","runNativeRetail"):
            raise AssertionError(key)
        u.reg_write(UC_ARM_REG_R0,result)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for key in ("keysHeld","keysDown","scanKeys","swiWaitForVBlank","puts","xulu_spinner_step",
                "fopen","fread","fclose","map_file_stat","xulu_launch_selector",
                "xulu_prepare_retail_save","launch_prompt","prepare_b7_map","runNativeRetail"):
        cpu.hook_add(UC_HOOK_CODE,hook,key,begin=sym[key],end=sym[key])
    start="xulu_confirm_unpatched" if choice else "xulu_launch_native_game"
    cpu.emu_start(sym[start]|1,stop,count=50000)
    assert cpu.reg_read(UC_ARM_REG_PC)==stop
    if choice:
        assert not held and not down
        assert cpu.reg_read(UC_ARM_REG_R0)==int(choice==1)
        assert events[0].endswith(b"Unsupported save layout")
        assert b"A  Launch anyway" in events[1] and b"B  Return to browser" in events[1]
    else:
        assert events[-1]=="cancel"

for name in ("xmenu.dat","xulumenu.dsi"):
    for choice in (0,1,2,3):
        run(name,choice)
    print("PASS",name,"held A, fresh A, B, A+B, cancellation without map or second prompt")
