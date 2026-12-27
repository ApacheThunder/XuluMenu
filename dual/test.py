"""Exercise the assembled ARM9 switcher on a disposable melonDS NAND fixture."""
import os,tempfile,sys,ctypes as c,struct,subprocess,random
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
root=Path(__file__).resolve().parents[1]
base=0x023fa000
bus=c.CDLL(os.getenv("BENCH_LIB","./bench.so"))
bus.begin.argtypes=[c.c_char_p,c.c_uint,c.c_char_p]
scratch=tempfile.TemporaryDirectory()
mapped=0
def u32(addr): return int.from_bytes(emu.mem_read(addr,4),'little')
def put(addr,x): emu.mem_write(addr,struct.pack('<I',x))
def send(cpu,access,addr,n,value,ctx):
    global mapped
    cmd=bytes(emu.mem_read(0x40001a8,8))
    assert value==0xaf000000 and cmd[0]==0xc1
    v=int.from_bytes(cmd[1:5],'big')
    assert v==[0x07000000,0x08340000 if phase else 0x083c0000,0x09000000,0x0fb40000][len(commands)%4]
    assert not delay and not u32(0x04000208)
    assert not u32(0x040000b8) and not u32(0x040000d0) and not u32(0x040000dc)
    assert u32(0x040000c4)==0x84000000
    assert bus.save(0,False)==sentinel
    commands.append(v)
    assert bus.transfer(cmd,buf,4)==0
def ctrl(*args):
    global delay
    if delay:
        delay-=1
        if not delay: put(0x40001a4,0)
        return
    if u32(0x40001a4)==0xaf000000:put(0x40001a4,0x80800000)
def fifo(*args):put(0x40001a4,0)
def sector(at):
    global phase,mapped,delay
    delay=5
    put(0x40001a4,0x80000000)
    put(0x40001a0,0x8043)
    put(0x4000208,(at>>9)&1)
    phase=at>>28
    old=len(commands)
    emu.reg_write(UC_ARM_REG_R0,0xb7)
    emu.reg_write(UC_ARM_REG_R1,at)
    emu.reg_write(UC_ARM_REG_LR,0x023f9000)
    emu.emu_start(issue,0x023f9000,count=3000)
    assert emu.reg_read(UC_ARM_REG_PC)==0x023f9000 and u32(0x04000208)==((at>>9)&1)
    assert delay==0 and u32(0x40001a0)==0xc043
    assert u32(0x040000b8)==0xa9000080 and u32(0x040000c4)==0x84000000
    assert u32(0x040000d0)==0xab000080 and u32(0x040000dc)==0xa8000080
    assert len(commands)-old==4*(phase!=mapped)
    mapped=phase
    cmd=bytes(emu.mem_read(0x040001a8,8))
    local=int.from_bytes(cmd[1:5],'big')
    assert cmd[0]==0xb7 and 0x8000<=local<0x10000000 and not any(cmd[5:])
    assert bus.transfer(cmd,buf,512)==0
    return buf.raw
def read(at,size):
    end=at+size
    data=b''.join(sector(p) for p in range(at&~511,end,512))
    f.seek(at)
    assert data[at%512:at%512+size]==f.read(size),hex(at)
image=(root/'data/dual.bin').read_bytes()
issue=int(next(s.split()[0] for s in subprocess.check_output(['arm-none-eabi-nm',root/'data/dual.elf'],text=True).splitlines() if s.endswith(' T issue')),16)
for game in sys.argv[1:]:
    cart=Path('lab')/game
    import re
    fat=cart/'fat.bin'
    chain=subprocess.check_output(['mshowfat','-i',fat,'::Games/'+game+'.nds'],text=True)
    a,z=map(int,re.search(r'<(\d+)-(\d+)>',chain).groups())
    assert z-a+1==16384
    with fat.open('rb') as fh: b=fh.read(512)
    start=struct.unpack_from('<H',b,14)[0]+b[16]*struct.unpack_from('<H',b,22)[0]+struct.unpack_from('<H',b,17)[0]//16+(a-2)*64
    journal=bytes(Path(scratch.name)/(game+'.ncs'))
    bus.begin(bytes(cart/'nand.bin'),start,journal)
    mapped=0
    emu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for p,size in [(0x02004000,0x1000),(0x023f0000,0x10000),(0x04000000,0x2000),(0x04100000,0x1000)]:emu.mem_map(p,size)
    emu.mem_write(base,image)
    emu.mem_write(0x02004a00,image[512:])
    emu.reg_write(UC_ARM_REG_SP,0x023ff000)
    put(0x02004940,0x3c0000)
    put(0x02004944,0x340000)
    put(0x04000208,1)
    put(0x040000b8,0xa9000080)
    put(0x040000c4,0x84000000)
    put(0x040000d0,0xab000080)
    put(0x040000dc,0xa8000080)
    sentinel=bus.save(0,False)
    commands=[]
    buf=c.create_string_buffer(512)
    emu.hook_add(UC_HOOK_MEM_WRITE,send,begin=0x40001a4,end=0x40001a4)
    emu.hook_add(UC_HOOK_MEM_READ,ctrl,begin=0x40001a4,end=0x40001a4)
    emu.hook_add(UC_HOOK_MEM_READ,fifo,begin=0x4100010,end=0x4100010)
    with open(game+'.nds','rb') as f:
        f.seek(-49152,2)
        assert f.read()==b'\xff'*49152
        for point in [0x10000000,0x10004000,0x10008000,0x1fff4000,0x1fff8000,0x1fffc000]:
            read(point-179,3611)
        read(0x1ffffff0,16)
        rng=random.Random(512)
        for i in range(2048):
            read(rng.randrange(32768,0x1ffff000),rng.randrange(1,4097))
            bus.window(True)
            sentinel=(i*13+67)%251
            assert bus.save(sentinel,True)==sentinel
            bus.window(False)
            read((i%2)*0x10000000+0x8000,512)
            assert bus.save(0,False)==sentinel
        assert bus.reopen(bytes(cart/'nand.bin'),journal)==sentinel
        print('PASS',game,'journal reopen',sentinel,'random and crossing reads, DMA register restoration, SPI save, switches',len(commands)//4)
