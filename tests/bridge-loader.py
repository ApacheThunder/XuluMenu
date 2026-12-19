"""Exercise the linked homebrew loader through the VRAM copy boundary."""
from pathlib import Path
import struct,subprocess
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
                                UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC)
symbols=subprocess.check_output(["arm-none-eabi-nm","arm9/xulu-bridge.elf"],text=True)
sym={f[2]:int(f[0],16) for line in symbols.splitlines() if len(f:=line.split())==3}
rom=Path("XuluDisk.nds").read_bytes()
loader=Path("data/load.bin").read_bytes()
off,_,base,size=struct.unpack_from("<4I",rom,32)
assert loader not in rom and "load_bin" not in sym
stop=0x023f0000

def replay(fault):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(base,0x400000)
    cpu.mem_map(0x04000000,0x1000)
    cpu.mem_write(base,rom[off:off+size])
    start=sym['__bss_start__']
    cpu.mem_write(start,bytes(sym['__bss_end__']-start))
    cpu.mem_write(stop+256,b"fat:/Apps/Example.nds\0")
    cpu.mem_write(stop+128,struct.pack("<II",stop+256,0))
    for reg,value in [(UC_ARM_REG_R0,stop+256),(UC_ARM_REG_R1,1),(UC_ARM_REG_R2,stop+128),
                      (UC_ARM_REG_SP,stop-256),(UC_ARM_REG_LR,stop|1)]:
        cpu.reg_write(reg,value)
    if fault in ("size","stream"):
        cpu.mem_write(sym["bridge_loader_bin"]+(0 if fault=="size" else 4),bytes(4))
    heap=0x02200000
    events=[]
    def hook(u,pc,n,name):
        nonlocal heap
        r0,r1,r2=[u.reg_read(reg) for reg in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
        result=0
        if name=="stat":
            u.mem_write(r1+4,struct.pack("<I",4))
        elif name in ("malloc","calloc","_malloc_r"):
            amount=r0*r1 if name=="calloc" else r1 if name=="_malloc_r" else r0
            if fault!="oom":
                result=heap
                heap+=(amount+7)&~7
                assert heap<stop-0x4000
        elif name=="irqDisable":
            assert not fault
            events.append("irq")
        elif name=="vramcpy":
            assert r0==0x06860000 and r2==len(loader)
            assert u.mem_read(r1,r2)==loader
            events.append("copy")
            u.emu_stop()
            return
        u.reg_write(UC_ARM_REG_R0,result)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for name in ("stat","malloc","calloc","_malloc_r","free","irqDisable","vramcpy"):
        cpu.hook_add(UC_HOOK_CODE,hook,name,begin=sym[name],end=sym[name])
    cpu.emu_start(sym['runNdsFile']|1,stop,count=4000000)
    if fault:
        assert not events and cpu.reg_read(UC_ARM_REG_PC)==stop and cpu.reg_read(UC_ARM_REG_R0)==4
    else:
        assert events==["irq","copy"]

for case in (None,"size","stream","oom"): replay(case)
print("PASS exact homebrew loader bytes and safe failures before IRQ/VRAM changes")
