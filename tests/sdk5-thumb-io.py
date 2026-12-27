"""Replay compact SDK5 ARM7 EEPROM and flash commands in RAM. Reads local files only."""
from pathlib import Path
from struct import pack, unpack_from
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0

WRAM, DESC, BUF, STOP = 0x037f8000, 0x02100000, 0x02110000, 0x021ff000
CTRL, DATA = 0x040001a0, 0x040001a2
LAYOUTS = {(0x22b40,0x77bb4a5d):0, (0x22b40,0xaa25a985):0, (0x22bcc,0x4b2de807):0x48}


def load(path):
    with path.open('rb') as f:
        h = f.read(512)
        offset, entry, base, size = unpack_from('<4I',h,48)
        assert h[18]==2 and not any(h[150:152]) and entry==base==0x2380000
        assert size in (0x22bcc,0x22b40)
        f.seek(offset)
        arm = f.read(size)
    assert len(arm)==size
    key=2166136261
    for i,b in enumerate(arm):
        key=((key^(0 if i==0x5ec else b))*16777619)&0xffffffff
    shift=LAYOUTS[size,key]
    first,end,src=unpack_from('<3I',arm,0x5d4)
    assert (first,end,src)==(base+size-32,base+size,base+0x644)
    dest,n=unpack_from('<2I',arm,size-32)
    assert dest==WRAM and n in (0xd9d4,0xda60)
    return h[12:16].decode(),arm[0x644:0x644+n],shift


class Replay:
    def __init__(self,program,shift,size,page):
        self.store=bytearray([255])*size
        self.width=1 if size==512 else 2 if size<=65536 else 3
        self.page=page
        self.shift=shift
        self.ptr=unpack_from('<I',program,0xc2cc if shift else 0xc254)[0]
        assert WRAM<=self.ptr<WRAM+0x17000
        self.cpu=u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
        u.mem_map(0x02000000,0x400000)
        u.mem_map(WRAM,0x18000)
        u.mem_map(0x04000000,4096)
        u.mem_write(WRAM,program)
        u.mem_write(self.ptr,pack('<I',DESC))
        self.tx=bytearray()
        self.enabled=False
        self.reply=0
        # Stub only OS lock services and the completion timer.
        locks=(0xc2dc,0xc1a0,0x507c,0xc2e8) if shift else (0xc260,0xc26c)
        for offset in (0x4464,0x4478,0xba24+shift,*locks):
            addr=WRAM+offset
            u.hook_add(UC_HOOK_CODE,self.service,begin=addr,end=addr)
        u.hook_add(UC_HOOK_MEM_WRITE,self.send,begin=DATA,end=DATA)
        u.hook_add(UC_HOOK_MEM_READ,self.receive,begin=DATA,end=DATA)

    def service(self,u,addr,size,ctx):
        u.reg_write(UC_ARM_REG_R0,0)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))

    def receive(self,u,access,addr,size,value,ctx):
        u.mem_write(DATA,pack('<H',self.reply))

    def send(self,u,access,addr,size,value,ctx):
        t=self.tx
        t.append(value&255)
        op=t[0]
        start=1+self.width
        pos=int.from_bytes(t[1:start],'big')
        if self.width==1:
            pos|=(op&8)<<5
            op&=~8
        self.reply=self.store[pos+len(t)-start-1] if op==3 and len(t)>start else 0
        if u.mem_read(CTRL,1)[0]&0x40:
            return
        if op==6:
            assert len(t)==1
            self.enabled=True
        elif op==3:
            assert len(t)>start
            self.ops.append((op,pos,len(t)-start))
        elif op==0 and self.ops and self.ops[0][0]==3:
            assert len(t)==1
        else:
            assert op==2 and self.enabled and len(t)>start,(op,len(t))
            self.enabled=False
            n=len(t)-start
            assert pos+n<=len(self.store) and pos%self.page+n<=self.page
            self.store[pos:pos+n]=t[start:]
            self.ops.append((op,pos,n))
        t.clear()

    def run(self,cmd,pos,data,status=0):
        u=self.cpu
        self.ops=[]
        src,dst=(pos,BUF) if cmd==6 else (BUF,pos)
        d=bytearray(96)
        for at,value in [(12,src),(16,dst),(20,len(data)),(24,len(self.store)),
                         (36,self.page),(40,self.width),(88,1<<cmd)]:
            d[at:at+4]=pack('<I',value)
        u.mem_write(DESC,bytes(d))
        u.mem_write(self.ptr+0x4e8,pack('<I',cmd))
        u.mem_write(BUF-4,b'left'+(bytes(len(data)) if cmd==6 else data)+b'next')
        u.reg_write(UC_ARM_REG_SP,0x0380f800)
        u.reg_write(UC_ARM_REG_LR,STOP|1)
        u.emu_start(WRAM+(0xc1c9 if self.shift else 0xc159),STOP,count=500000)
        assert u.reg_read(UC_ARM_REG_PC)==STOP,hex(u.reg_read(UC_ARM_REG_PC))
        assert not self.tx and not self.enabled
        assert int.from_bytes(u.mem_read(DESC,4),'little')==status,(cmd,self.ops)
        assert u.mem_read(BUF-4,len(data)+8)==b'left'+data+b'next'
        return self.ops


def check(path):
    code,program,shift=load(path)
    for size,page in [(512,16),(8192,32),(65536,128),(524288,256)]:
        r=Replay(program,shift,size,page)
        for pos,n in [(0,1),(page-1,3),(size//2-1,page*2+1),(size-page,page)]:
            data=bytes((i*47+11)%256 for i in range(n))
            expected=r.store[:]
            expected[pos:pos+n]=data
            events=r.run(8,pos,data)
            assert r.store==expected and sum(e[2] for e in events)==n
            assert r.run(6,pos,data)==[(3,pos,n)]
            r.run(9,pos,data)
            for i in {0,n//2,n-1}:
                bad=bytearray(data)
                bad[i]^=1
                r.run(9,pos,bytes(bad),1)
            assert r.store==expected
    print('PASS',code,'Thumb EEPROM and flash read, write, page splits, verify and mismatches')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)<2:
        raise SystemExit('Run without -O and supply compact SDK5 ROM paths')
    for arg in sys.argv[1:]:
        check(Path(arg))
