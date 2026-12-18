"""Execute the linked worker's Thumb write loop. Intercept the stripe bus call only."""
from pathlib import Path
import sys,zlib
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_LR,UC_ARM_REG_SP,UC_ARM_REG_PC
worker=Path(sys.argv[1]).read_bytes()[0x891d8:0x891d8+0x1960]
assert zlib.crc32(worker)==0x8c36de51 and worker[0xa3e:0xa40]==bytes.fromhex('00d8')
base=0x027fce00
def exercise(bounded):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for addr in (0x027f0000,0x03800000):cpu.mem_map(addr,65536)
    cpu.mem_write(base,worker)
    if bounded:cpu.mem_write(base+0xa3e,bytes.fromhex('c046'))
    bursts=[]
    def intercept(u,pc,size,user):
        if pc==base+0x908:
            bursts.append(tuple(u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)))
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for pc in (base+0x874,base+0x908):cpu.hook_add(UC_HOOK_CODE,intercept,begin=pc,end=pc)
    def write(offset,n,src):
        bursts.clear()
        for r,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_SP,UC_ARM_REG_LR),
                       (offset,src,n,0x380f000,0x3808001)):cpu.reg_write(r,v)
        cpu.emu_start(base+0xa15,0x3808000,count=5000)
        assert cpu.reg_read(UC_ARM_REG_PC)==0x3808000
    write(0xfff4,256,0x3801000)
    print('bounded',bounded,'offset 0xfff4 lengths',[x[2] for x in bursts])
    assert [x[2] for x in bursts]==[12 if bounded else 128,128,116]
    if not bounded:return
    for offset in range(128):
        for n in (0,1,2,3,12,116,127,128,129,244,255,256,512,2048):
            for src in (0,0x3801000):
                write(offset,n,src)
                pos=0
                for a,b,c in bursts:
                    assert a==offset+pos and b==(src+pos if src else 0)
                    assert 0<c<=128-(a%128)
                    pos+=c
                assert pos==n
    print('PASS all 3584 data and erase request shapes')
exercise(False)
exercise(True)
