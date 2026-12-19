"""Execute each linked ARM9 cue and verify the exact sample passed to libnds."""
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC,UC_ARM_REG_LR,UC_ARM_REG_SP,UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3
import subprocess,struct,hashlib

for mode,suffix,rate in [('ds','',14000),('dsi','-twl',24000)]:
    rom=Path('xulumenu.'+('nds' if mode=='ds' else 'dsi')).read_bytes()
    elf='arm9/xulumenu'+suffix+'.elf'
    nm=subprocess.check_output(['arm-none-eabi-nm',elf],text=True)
    syms={t[2]:int(t[0],16) for line in nm.splitlines() if len(t:=line.split())==3}
    bank=Path('arm9/audio/menu_'+mode+'.bin').read_bytes()
    freq,*offsets=struct.unpack_from('<7I',bank)
    assert freq==rate and offsets[0]==28 and offsets[-1]==len(bank)
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    u.mem_map(0x02000000,0x1000000)
    off,_,base,n=struct.unpack_from('<4I',rom,32)
    u.mem_write(base,rom[off:off+n])
    calls=[]
    heap=0x02200000
    def hook(cpu,pc,size,name):
        global heap
        if name in ('malloc','_malloc_r','calloc'):
            a,b=[cpu.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1)]
            length=a*b if name=='calloc' else b if name=='_malloc_r' else a
            cpu.reg_write(UC_ARM_REG_R0,heap)
            heap+=(length+7)&~7
            assert heap<0x02300000
        elif name!='free':
            calls.append(name)
        if name=='soundPlaySample':
            address,fmt,length,hz=[cpu.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
            start,end=offsets[cue:cue+2]
            assert not (address%4 or length%4)
            if cue==0:
                assert (fmt,hz,length)==(0,44100,24252)
                assert hashlib.sha256(cpu.mem_read(address,length)).hexdigest()=='afca08bf1b4461419a39c488da6ce8ce45f0383f131f0e1f9cd8f9c3c0b7e96a'
                assert struct.unpack('<II',cpu.mem_read(cpu.reg_read(UC_ARM_REG_SP),8))==(127,64)
            else:
                assert fmt==2 and hz==rate and length==end-start and length>4
                assert cpu.mem_read(address,length)==bank[start:end]
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    for name in ['soundEnable','soundPlaySample','DC_FlushRange','malloc','_malloc_r','calloc','free']:
        u.hook_add(UC_HOOK_CODE,hook,name,begin=syms[name],end=syms[name])
    stop=0x023f0000
    for cue in range(5):
        u.reg_write(UC_ARM_REG_R0,cue)
        u.reg_write(UC_ARM_REG_SP,stop-256)
        u.reg_write(UC_ARM_REG_LR,stop|1)
        u.emu_start(syms['menuCue']|1,stop,count=4000000)
        assert u.reg_read(UC_ARM_REG_PC)==stop
    assert calls==['soundEnable','DC_FlushRange']+['soundPlaySample']*5
    print('PASS',mode,'stock startup PCM at 44100 Hz, select, back, launch, error at',rate,'Hz')

# Optional reference: replay the initial selection change on a populated
# stock menu. Stop at its sound dispatch, before any physical I/O.
import sys
if len(sys.argv)>1:
    from unicorn.arm_const import UC_ARM_REG_R8
    image=Path(sys.argv[1]).read_bytes()
    assert hashlib.sha256(image).hexdigest()=='e6570e7fe26bebb924993853980c5061cdab4b6cc9eb66027324631e53c270a1'
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(0x02000000,0x400000)
    cpu.mem_write(0x02000000,image[512:512+0xcc800])
    cpu.reg_write(UC_ARM_REG_SP,0x023f0000)
    cpu.reg_write(UC_ARM_REG_LR,0x023e0000)
    cpu.emu_start(0x020067e0,0x023e0000,count=100)
    assert struct.unpack('<IBBB',cpu.mem_read(0x020ca948,7))==(44100,127,64,1)
    def first_page(c,*args):
        # Simulate successful enumeration of page zero.
        c.mem_write(0x020456f8,bytes(4))
        c.reg_write(UC_ARM_REG_PC,c.reg_read(UC_ARM_REG_LR))
    cpu.hook_add(UC_HOOK_CODE,first_page,begin=0x02003fcc,end=0x02003fcc)
    cpu.emu_start(0x02004578,0x02004644,count=200)
    assert cpu.reg_read(UC_ARM_REG_PC)==0x02004644
    cpu.reg_write(UC_ARM_REG_R8,0x020cdd64)
    cpu.emu_start(0x02009d64,0x02034b5c,count=50)
    assert cpu.reg_read(UC_ARM_REG_PC)==0x02034b5c
    ptr=cpu.reg_read(UC_ARM_REG_R0)
    size=cpu.reg_read(UC_ARM_REG_R1)&~3
    assert hashlib.sha256(cpu.mem_read(ptr,size)).hexdigest()=='afca08bf1b4461419a39c488da6ce8ce45f0383f131f0e1f9cd8f9c3c0b7e96a'
    print('PASS stock first selection and both linked builds use the same PCM')
