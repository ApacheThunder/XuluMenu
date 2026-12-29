"""Read-only ARM7 storage replay for verified revision-zero SDK5 layouts.
Run with Unicorn 2 and one or more local ROM paths. No save or ROM writes.
"""
from pathlib import Path
from struct import pack, unpack_from
import sys
from zlib import crc32
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0

WRAM, DESC, BUF, STOP = 0x037f8000, 0x02100000, 0x02110000, 0x021ff000
CTRL, DATA = 0x040001a0, 0x040001a2
HALF, PAGE, SECTOR, BLOCK = 256*1024, 256, 4096, 65536
SIZE = HALF*2
HANDLERS = {6:0x03806e40, 7:0x03806f64, 8:0x03806eac, 9:0x0380701c,
            11:0x038070a4, 12:0x038071dc, 15:0x03807140}


def arm_image(path):
    with path.open('rb') as f:
        header = f.read(512)
        code = header[12:16].decode('ascii')
        assert code in ('IRBO','IRAO','IREO','IRDO','IRAI','IRDF','IREF','IRDI','IREI') and header[30]==0 and header[18]==2
        offset, entry, base, size = unpack_from('<4I',header,0x30)
        assert base==entry==0x02380000 and size==0x28f84
        f.seek(offset)
        arm = f.read(size)
    assert len(arm)==size and crc32(arm)==0x6960d3cb
    first, end, source = unpack_from('<III',arm,0x5d4)
    assert (first,end,source)==(base+0x28f64,base+size,base+0x644)
    dest,length,_,zeros = unpack_from('<4I',arm,first-base)
    assert (dest,length,zeros)==(WRAM,0x11414,0x2940)
    return code,arm


def image(path):
    code,arm=arm_image(path)
    source=unpack_from('<I',arm,0x5dc)[0]-0x02380000
    return code,arm[source:source+0x11414]


class Replay:
    handlers = HANDLERS

    def __init__(self, program):
        self.cpu = u = Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.mem_map(0x02000000,0x400000)
        u.mem_map(WRAM,0x18000)
        u.mem_map(0x04000000,4096)
        u.mem_write(WRAM,program)
        u.mem_write(0x0380b7c0,pack('<I',DESC))
        self.store = bytearray([255])*SIZE
        self.transaction = bytearray()
        self.enabled = False
        self.reply = 0
        self.fault = False
        # Model the OS lock and completion poll. Execute the actual command
        # dispatcher, page loops, SPI address framing and byte comparisons.
        for a in (0x037fc7fc,0x037fc790,0x037fc7ac,0x037fc894,0x03806990):
            u.hook_add(UC_HOOK_CODE,self.service,begin=a,end=a)
        for a in HANDLERS.values():
            u.hook_add(UC_HOOK_CODE,self.seen,begin=a,end=a)
        u.hook_add(UC_HOOK_MEM_WRITE,self.send,begin=DATA,end=DATA)
        u.hook_add(UC_HOOK_MEM_READ,self.receive,begin=DATA,end=DATA)

    def service(self,u,addr,size,ctx):
        if addr==0x03806990 and self.fault and self.ops:
            u.mem_write(DESC,pack('<I',4))
        u.reg_write(UC_ARM_REG_R0,0)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))

    def seen(self,u,addr,size,ctx):
        self.calls.append(addr)

    def receive(self,u,access,addr,size,value,ctx):
        u.mem_write(DATA,pack('<H',self.reply))

    def send(self,u,access,addr,size,value,ctx):
        t=self.transaction
        t.append(value&255)
        opcode=t[0]
        self.reply=0
        if opcode==3 and len(t)>4:
            self.reply=self.store[int.from_bytes(t[1:4],'big')+len(t)-5]
        if u.mem_read(CTRL,1)[0]&0x40:
            return
        # After a mismatch the verifier releases chip select early and
        # clocks out the remaining dummy bytes with the select line idle.
        if opcode==0 and self.calls==[HANDLERS[9]] and self.ops:
            assert len(t)==1 and self.ops[0][0]==3
        elif opcode==6:
            assert len(t)==1
            self.enabled=True
        else:
            pos=int.from_bytes(t[1:4],'big')
            if opcode==3:
                assert len(t)>4 and pos+len(t)-4<=SIZE
                self.ops.append((opcode,pos,len(t)-4))
            else:
                assert self.enabled,(t,self.ops,self.calls)
                self.enabled=False
                if opcode in (2,10):
                    data=t[4:]
                    assert data and pos%PAGE+len(data)<=PAGE
                else:
                    n={0x20:SECTOR,0xd8:BLOCK,0xc7:SIZE}[opcode]
                    assert len(t)==(1 if opcode==0xc7 else 4) and pos%n==0
                    data=b'\xff'*n
                assert pos+len(data)<=SIZE
                self.store[pos:pos+len(data)]=data
                self.ops.append((opcode,pos,len(data)))
        t.clear()

    def run(self,cmd,offset=0,count=0,payload=None,expected=0):
        u=self.cpu
        self.calls,self.ops=[],[]
        assert not self.transaction and not self.enabled
        src,dst=(offset,BUF) if cmd==6 else (BUF,offset)
        desc=bytearray(96)
        for at,value in [(12,src),(16,dst),(20,count),(24,SIZE),(28,BLOCK),
                         (32,SECTOR),(36,PAGE),(40,3),(88,1<<cmd)]:
            desc[at:at+4]=pack('<I',value)
        u.mem_write(DESC,bytes(desc))
        u.mem_write(0x0380b7c0+0x4e8,pack('<I',cmd))
        raw=payload if payload is not None else bytes(count)
        u.mem_write(BUF-4,b'left'+raw+b'next')
        u.reg_write(UC_ARM_REG_SP,0x0380f800)
        u.reg_write(UC_ARM_REG_LR,STOP)
        u.emu_start(0x03807430,STOP,count=3000000)
        assert u.reg_read(UC_ARM_REG_PC)==STOP and self.calls==[self.handlers[cmd]],(cmd,self.calls,hex(u.reg_read(UC_ARM_REG_PC)))
        assert not self.transaction and not self.enabled
        status=int.from_bytes(u.mem_read(DESC,4),'little')
        assert status==expected,(cmd,status,expected,self.ops)
        assert u.mem_read(BUF-4,4)==b'left' and u.mem_read(BUF+len(raw),4)==b'next'
        if cmd==6:
            assert u.mem_read(BUF,count)==self.store[offset:offset+count]
        elif payload is not None:
            assert u.mem_read(BUF,count)==payload
        return self.ops


def check(program):
    r=Replay(program)
    for cmd,op in [(7,10),(8,2)]:
        for pos,n in [(0,1),(255,3),(HALF-12,514),(HALF,256),(SIZE-513,513)]:
            data=bytes((i*47+cmd)%256 for i in range(n))
            before=r.store[:]
            events=r.run(cmd,pos,n,data)
            before[pos:pos+n]=data
            assert r.store==before and len(r.store)==SIZE
            expected=[]
            while n:
                size=min(n,PAGE-pos%PAGE)
                expected.append((op,pos,size))
                pos+=size
                n-=size
            assert events==expected
            pos,n=events[0][1],len(data)
            assert r.run(6,pos,n)==[(3,pos,n)]
            r.run(9,pos,n,data)
            for index in {0,n//2,n-1}:
                bad=bytearray(data)
                bad[index]^=1
                r.run(9,pos,n,bytes(bad),1)
            assert r.store==before
    for cmd,op,n in [(11,0xd8,BLOCK),(15,0x20,SECTOR)]:
        r.store[:]=bytes(SIZE)
        assert not r.run(cmd,1,n,expected=2)
        assert not r.run(cmd,0,n-1,expected=2)
        assert r.store==bytes(SIZE)
        assert r.run(cmd,HALF-n,2*n)==[(op,HALF-n,n),(op,HALF,n)]
        assert r.store==bytes(HALF-n)+b'\xff'*(2*n)+bytes(HALF-n)
    r.store[:]=bytes(SIZE)
    assert r.run(12)==[(0xc7,0,SIZE)] and r.store==b'\xff'*SIZE
    r.fault=True
    assert r.run(8,HALF-12,514,bytes(514),4)==[(2,HALF-12,12)]
    assert r.store[HALF:]==b'\xff'*HALF


if __name__=='__main__':
    assert __debug__ and len(sys.argv)>1
    for arg in sys.argv[1:]:
        code,program=image(Path(arg))
        check(program)
        print('PASS',code,'ARM7 read, both writes, verify, block/sector/chip erase and error stop')
