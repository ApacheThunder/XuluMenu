"""Exercise the linked ARM9 switcher with lost, late and stuck replies."""
import struct
import subprocess
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

root = Path(__file__).resolve().parents[1]
image = (root/'data/dual.bin').read_bytes()[512:]
symbols = {p[2]:int(p[0],16) for row in subprocess.check_output(
    ['arm-none-eabi-nm',root/'data/dual.elf'],text=True).splitlines() if len(p:=row.split())==3}
ctrl, fifo, cmd, ime, dma = 0x40001a4, 0x4100010, 0x40001a8, 0x4000208, 0x40000b8
state, end = 0x2004940, 0x23f9000
seq = [0x07000000,0x08320000,0x09000000,0x0fb40000]

def exercise(missing=(), fault=0):
    u=Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for a,n in [(0x2004000,4096),(0x23f0000,65536),(0x4000000,4096),(0x4100000,4096),(0x5000000,4096)]:
        u.mem_map(a,n)
    def put(a,v): u.mem_write(a,struct.pack('<I',v))
    def get(a): return int.from_bytes(u.mem_read(a,4),'little')
    u.mem_write(0x2004a00,image)
    put(state,0x300000)
    put(state+4,0x320000)
    put(dma,0xa9000080)
    put(ime,1)
    if fault==1: put(ctrl,0x80000000)
    calls=[]
    def begin(cpu,access,a,n,value,data):
        assert value==0xaf000000 and not get(ime) and not get(dma)
        assert cpu.mem_read(cmd,1)==b'\xc1'
        calls.append(int.from_bytes(cpu.mem_read(cmd+1,4),'big'))
    def poll(*args):
        if get(ctrl)==0xaf000000:
            put(ctrl,0 if len(calls) in missing else 0x80800000)
    u.hook_add(UC_HOOK_MEM_WRITE,begin,begin=ctrl,end=ctrl)
    u.hook_add(UC_HOOK_MEM_READ,poll,begin=ctrl,end=ctrl)
    u.hook_add(UC_HOOK_MEM_READ,lambda *_:put(ctrl,0),begin=fifo,end=fifo)
    u.reg_write(UC_ARM_REG_R0,0xb7)
    u.reg_write(UC_ARM_REG_R1,0x20000000 if fault==3 else 0x10008000)
    u.reg_write(UC_ARM_REG_SP,0x023ff000)
    u.reg_write(UC_ARM_REG_LR,end)
    u.emu_start(symbols['issue'],end,count=20000000 if fault==1 else 4000)
    assert get(state+24)==fault
    if fault:
        assert u.reg_read(UC_ARM_REG_PC)!=end and not get(ime)
        assert get(state+8)==get(state+12)==0
        assert get(0x5000000)==[0,31,0x21f,0x7c1f][fault]
        assert calls==([seq[0]]*2 if fault==2 else [])
    else:
        assert u.reg_read(UC_ARM_REG_PC)==end and get(ime)==1
        assert get(dma)==0xa9000080 and get(state+8)==get(state+12)==1
        assert calls==seq[:missing[0]]+seq
        assert bytes(u.mem_read(cmd,8))==bytes.fromhex('b700008000000000')
for k in range(1,5): exercise([k])
exercise([1,2],2)
exercise(fault=1)
exercise(fault=3)
print("PASS four lost-reply recoveries, retry limit, busy timeout, out-of-window read and bank state")
