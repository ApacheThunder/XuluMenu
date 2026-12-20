"""Compare a previous Thumb or ARM build with the ARM sector ECC helper. Unicorn 2.x."""
import random,struct,sys,subprocess
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC
def load(elf,nds,thumb):
    addr=int(next(line.split()[0] for line in subprocess.check_output(['arm-none-eabi-nm',elf],text=True).splitlines() if line.endswith(' nrio_fifo_ecc')),16)
    rom=Path(nds).read_bytes()
    off,_,base,length=struct.unpack_from('<4I',rom,32)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM);cpu.mem_map(0x2000000,0x400000)
    cpu.mem_write(base,rom[off:off+length])
    result=[0]
    def step(*args):result[0]+=1
    hook=cpu.hook_add(UC_HOOK_CODE,step)
    def run(data,measure=False):
        cpu.mem_write(0x2300000,data)
        cpu.mem_write(0x2300400,b'000')
        for reg,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_SP,UC_ARM_REG_LR),(0x2300000,0x2300400,0x23fe000,0x23ff000)):cpu.reg_write(reg,v)
        result[0]=0
        cpu.emu_start(addr|thumb,0x23ff000,count=5000)
        assert cpu.reg_read(UC_ARM_REG_PC)==0x23ff000
        if measure:
            print(nds,result[0],"instructions for one sector")
            cpu.hook_del(hook)
        return bytes(cpu.mem_read(0x2300400,3))
    return run
a=load(sys.argv[1],sys.argv[2],0 if "--old-arm" in sys.argv else 1)
b=load(sys.argv[3],sys.argv[4],0)
r=random.Random(222)
v=r.randbytes(512)
assert a(v,True)==b(v,True)
for v in (bytes(512),bytes([255])*512,bytes(range(256))*2):
    assert a(v)==b(v)
for i in range(4096):
    v=(1<<i).to_bytes(512,'little')
    assert a(v)==b(v)
for _ in range(128):
    v=r.randbytes(512)
    assert a(v)==b(v)
print('PASS 4096 one-bit sectors and 128 random sectors')
