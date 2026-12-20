"""RAM-only dispatcher experiment. No ROM output or hardware access.
Supply a stock menu and one or more supported local SDK5 images.
"""
from pathlib import Path
from struct import pack, pack_into, unpack_from
import re
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR

root = Path(__file__).resolve().parents[1]
model = runpy.run_path(str(root/'tests/sdk5-bank-model.py'))
stock, sdk = model['stock'], model['sdk']
HALF = stock.HALF
INIT = 0x03806de8
BASE = 0x03806e40
SCRATCH = 192  # Leave initialization and both status handlers intact.
# Ordinary ARM7 save command call sites and test entry offsets.
calls = {6:(0x038074dc,0), 7:(0x038074f4,0x1fc), 8:(0x0380750c,0x1fc),
         9:(0x03807524,0x1f4), 11:(0x03807538,0x204),
         15:(0x0380754c,0x20c), 12:(0x03807554,0x28)}

# r5 is preserved across OS locks. r3 is volatile.
adapters = """
.org 0x18
erase_entry:
.org 0x1f4
    ldr r3,[r5]
    b verify
    ldr r3,[r5]
    b checked_write
    mov r2,#65536
    b alignment
    mov r2,#4096
alignment:
    sub r2,r2,#1
    orr ip,r0,r1
    tst ip,r2
    beq erase_entry
    ldr r3,[r5]
    mov r2,#2
    str r2,[r3]
    bx lr
"""


def assemble(work):
    source = (root/'tools/city-verify.s').read_text()
    assert source.count('#256')==2
    source = source.replace('#256',f'#{SCRATCH}')
    obj, raw = Path(work)/'test.o', Path(work)/'test.bin'
    subprocess.run(['arm-none-eabi-as','-o',obj,'-'], text=True, check=True,
                   input=source.replace('.org 0x234',adapters+'\n.org 0x234'))
    subprocess.run(['arm-none-eabi-objcopy','-O','binary',obj,raw],check=True)
    result = raw.read_bytes()
    inc = (root/'arm9/source/native/city-verify.inc').read_text()
    original = b''.join(pack('<I',int(x,16)) for x in re.findall(r'0x([\da-fA-F]+)u',inc))
    # Only the two immediate operands for the chunk limit may differ.
    expected = original.replace(pack('<I',0xe3560c01),pack('<I',0xe3560000|SCRATCH))
    expected = expected.replace(pack('<I',0x83a09c01),pack('<I',0x83a09000|SCRATCH))
    assert result[0x234:]==expected and expected!=original
    assert len(result)==0x320 and BASE+len(result)+SCRATCH <= 0x03807238
    source = (root/'tests/sdk5-heap.s').read_text()
    source += ''.join(f'    .word {pos}, {delta}\n' for pos,delta in POINTERS.items())
    source += 'finish:\n'
    subprocess.run(['arm-none-eabi-as','-o',obj,'-'], text=True, check=True,input=source)
    subprocess.run(['arm-none-eabi-objcopy','-O','binary',obj,raw],check=True)
    harness = raw.read_bytes()
    assert len(harness)<WORKER-FLAG-32
    return result[0x1f4:],harness


def branch(site, target):
    delta = target-site-8
    assert delta%4==0 and -(1<<25)<=delta<(1<<25)
    return pack('<I',0xeb000000 | ((delta>>2)&0xffffff))


# Host-only model of the IREO main heap reservation. The first 0x300
# bytes hold state, ARM relocation code and padding before the 8 KiB worker.
FLAG, WORKER, HEAP = 0x02fd3d00, 0x02fd4000, 0x02fd6000


POINTERS = {0xb24:0x14,0xf54:0x14,0x1410:0x14,0x1420:0x834,0x1698:0xc,
        0x169c:0x34,0x16a0:0x86c,0x16a4:0x14,0x1934:0x14,0x1938:0x834,
        0x193c:0x34,0x1940:0x1c,0x1944:0x18,0x194c:4,0x1950:0xc}


def relocate(overlay):
    # Only known pointer literals in the stock worker. Reject unknown layouts.
    old = 0x027fce00
    out = bytearray(overlay)
    for pos,delta in POINTERS.items():
        assert unpack_from('<I',out,0x200+pos)[0]==old+delta
        pack_into('<I',out,0x200+pos,WORKER+delta)
    # The card timing word is at offset 0x60 in the native DSi header.
    for pos,prior,new in ((0xa0,old,WORKER),(0xa8,0x027ffe7c,FLAG),
                          (0x1dc,0x027ffe40,0x02fffe40)):
        assert unpack_from('<I',out,0x5900+pos)[0]==prior
        pack_into('<I',out,0x5900+pos,new)
    return bytes(out)


def conflicts(records):
    # Reject a copy or a zero-fill even if the bytes happen to match.
    protected = ((0x03806a34,0x038075a8), (0x0380b7c0,0x0380bcc8),
                 (FLAG,HEAP))
    for dst,length,_,zeros in records:
        end = dst+length+zeros
        if end>2**32 or (end>dst and any(dst<b and a<end for a,b in protected)):
            return True
    return False


def check_conflicts():
    for addr in (INIT,BASE,0x03807430,0x0380b7c0,WORKER,FLAG):
        assert conflicts([(addr,4,0,0)])
        assert conflicts([(addr-4,4,0,4)])
    assert conflicts([(0xfffffffc,4,0,4)])
    assert not conflicts([(FLAG-8,4,0,4),(HEAP,4,0,4)])


def startup(u,program,loaded=False):
    # Run the ordinary loader, then its DSi record loop with observed
    # ranges and synthetic payloads. No ARM7i code or data from the game is executed here.
    start = 0x02380000
    table,end,src = unpack_from('<3I',program,0x5bc)
    assert (table,end,src)==(0x02ec70d8,0x02ec70f8,0x02e80004)
    if not loaded:
        u.mem_map(0x02fe0000,0x20000)
        u.mem_map(0x02e80000,0x50000)
        u.mem_write(start,program)
    else:
        assert u.mem_read(start,len(program))==program
    u.reg_write(stock.UC_ARM_REG_SP,0x0380f000)
    u.emu_start(start+0x278,start+0x2e4,count=2000000)
    assert u.reg_read(UC_ARM_REG_PC)==start+0x2e4
    assert u.mem_read(sdk['WRAM'],0x11414)==program[0x644:0x644+0x11414]
    # Revision 0 IRBO, IRAO and IREO in melonDS 1.1. The third
    # field is ignored by this loop. No game payloads are recorded.
    records = [(0x03000000,0x1f340,0,0x11104),(0x02f88000,0x27d94,0,0x23f60)]
    assert not conflicts(records)
    assert src+sum(row[1] for row in records)==table
    u.mem_map(0x03000000,0x40000)
    if not loaded:
        u.mem_map(0x02f88000,0x50000)
    payloads = []
    for index,(dst,n,_,zeros) in enumerate(records):
        data = bytes([0x41+index])*n
        payloads.append(data)
        u.mem_write(src,data)
        src += n
        u.mem_write(dst,b'\xaa'*(n+zeros+4))
    u.mem_write(table,b''.join(pack('<4I',*row) for row in records))
    u.emu_start(start+0x300,start+0x344,count=2000000)
    assert u.reg_read(UC_ARM_REG_PC)==start+0x344
    for (dst,n,_,zeros),data in zip(records,payloads):
        assert u.mem_read(dst,n)==data
        assert u.mem_read(dst+n,zeros+4)==bytes(zeros)+b'\xaa'*4
    assert u.mem_read(sdk['WRAM'],0x11414)==program[0x644:0x644+0x11414]


def shim_bytes(overlay,adapter):
    shim = bytearray(relocate(overlay)[0x5900:0x5af4])
    assert unpack_from('<I',shim,0x188)[0]==0x320122ff
    pack_into('<I',shim,0x188,0x46c01c0a)
    # The fetch thunk has already saved r0-r4 and lr. Switch to the
    # ARM fixup through the spare literal after the verification buffer.
    assert shim[0x88:0x8e]==bytes.fromhex('074908480860')
    literal = 0x320+SCRATCH
    assert BASE+literal+4<=0x03807238
    shim[0x88:0x8e] = pack('<3H',0x4a00+(literal-0x8c)//4,0x4710,0x46c0)
    return bytes(shim)+adapter+bytes(SCRATCH)+pack('<I',FLAG+32)


class Direct(sdk['Replay']):
    handlers = {cmd:BASE+offset for cmd,(_,offset) in calls.items()}

    def __init__(self,cart,program,adapter):
        self.cpu = u = cart.u
        self.store = bytearray(cart.saved)
        self.transaction = self.enabled = False
        startup(u,program)
        adapter,harness = adapter
        self.harness = harness
        u.mem_write(0x0380b7c0,pack('<I',sdk['DESC']))
        for cmd,(site,_) in calls.items():
            assert u.mem_read(site,4)==branch(site,sdk['HANDLERS'][cmd])
        u.mem_write(BASE,shim_bytes(cart.fs[stock.SDB],adapter))
        for cmd,(site,_) in calls.items():
            u.mem_write(site,branch(site,self.handlers[cmd]))
        assert u.mem_read(0x038074b0,4)==branch(0x038074b0,INIT)
        assert u.mem_read(INIT,BASE-INIT)==program[0x644+INIT-sdk['WRAM']:0x644+BASE-sdk['WRAM']]
        u.ctl_flush_tb()

        self.attach_services()

    def attach_services(self):
        u = self.cpu
        def lock(cpu,addr,size,ctx):
            cpu.reg_write(UC_ARM_REG_R0,0)
            cpu.reg_write(UC_ARM_REG_R3,0xdeadbeef)
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

        def unexpected(*args):
            raise AssertionError('Unexpected direct save SPI access')

        for addr in (0x037fc7fc,0x037fc790,0x037fc7ac,0x037fc894):
            u.hook_add(UC_HOOK_CODE,lock,begin=addr,end=addr)
        for addr in set(self.handlers.values()):
            u.hook_add(UC_HOOK_CODE,self.seen,begin=addr,end=addr)
        u.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,unexpected,begin=sdk['DATA'],end=sdk['DATA'])

    def initialize(self):
        # Execute the original init code. Model the status register at
        # the device boundary. No real status register is ever accessed.
        u = self.cpu
        events = []

        def register(cpu,addr,size,ctx):
            if addr==0x03806a34:
                events.append('read')
                cpu.reg_write(UC_ARM_REG_R0,0)
            else:
                events.append(('write',cpu.reg_read(UC_ARM_REG_R0)))
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

        hooks = [u.hook_add(UC_HOOK_CODE,register,begin=a,end=a)
                 for a in (0x03806a34,0x03807238)]
        for status,configured,expected in ((255,0,[]),(0,1,[]),(0,0,['read']),
                                           (4,0,['read',('write',4)])):
            events.clear()
            desc = bytearray(96)
            desc[84] = status
            pack_into('<I',desc,88,1<<2)
            pack_into('<I',desc,0,0xffffffff)
            u.mem_write(sdk['DESC'],bytes(desc))
            stock.word(u,0x0380bcc0,configured)
            stock.word(u,0x0380b7c0+0x4e8,2)
            reached = []
            hook = u.hook_add(UC_HOOK_CODE,lambda *_: reached.append(INIT),begin=INIT,end=INIT)
            try:
                stock.run(u,0x03807430)
                assert reached==[INIT] and stock.word(u,sdk['DESC'])==0
                assert events==expected
                assert stock.word(u,0x0380bcc0)==int(configured or bool(expected))
                assert stock.word(u,FLAG)==0
            finally:
                u.hook_del(hook)
        for hook in hooks:
            u.hook_del(hook)

    def seen(self,u,addr,size,ctx):
        # Checked writes and verification nest reads inside the command.
        if self.calls and addr==BASE:
            return
        self.calls.append(addr)

    def run(self,cmd,offset=0,count=0,payload=None,expected=0):
        # Command 2 runs separately before any data request.
        assert cmd in calls and 0<=offset<=offset+count<=2*HALF
        super().run(cmd,offset,count,payload,expected)
        assert stock.word(self.cpu,FLAG)==0x55aa9988
        assert self.cpu.mem_read(HEAP,32)==self.heap_header


def cold_start(cart,program,adapter):
    # Start with both worker and ready flag cleared as in the TWL loader.
    # Model the B7 FIFO for the synthetic overlay only. The relocated thunk
    # must issue all sixteen reads on demand and reuse them on the next call.
    u = cart.u
    u.mem_map(sdk['WRAM'],0x18000)
    u.mem_map(0x04100000,0x1000)
    game = Direct(cart,program,adapter)
    assert HEAP-WORKER==0x2000
    stock.word(u,0x02fffe60,0xb11802fe)
    # Run the reservation and original heap initializer on the same
    # emulated CPU as the save dispatcher. This harness is host-only.
    entry = 0x022b0000
    u.mem_write(entry,game.harness)
    u.mem_write(FLAG,b'\xa5'*(HEAP-FLAG))
    args = [1,FLAG,0x02ffc000,1]
    for index in range(4):
        wrong=args.copy()
        wrong[index]+=4
        assert stock.run(u,entry,*wrong)==0
        assert u.mem_read(FLAG,HEAP-FLAG)==b'\xa5'*(HEAP-FLAG)
    assert stock.run(u,entry,*args)==HEAP+32
    assert stock.word(u,0x038098d0)==HEAP
    assert stock.word(u,HEAP+12)==args[2]
    assert stock.word(u,FLAG)==0
    game.heap_header=bytes(u.mem_read(HEAP,32))
    # A mismatch even in the last pointer must leave the worker untouched.
    original = cart.fs[stock.SDB][0x200:0x2200]
    for offset in POINTERS:
        wrong = bytearray(original)
        wrong[offset] ^= 4
        u.mem_write(WORKER,bytes(wrong))
        stock.run(u,FLAG+32,end=0x022b1000)
        assert u.mem_read(WORKER,0x2000)==wrong
        assert stock.word(u,FLAG)==0
    u.mem_write(WORKER,bytes(0x2000))
    return fetch_worker(cart,game)


def fetch_worker(cart,game):
    u = cart.u
    def old_access(cpu,access,addr,size,value,ctx):
        raise AssertionError(f'legacy main RAM access at {addr:#x}')
    legacy = u.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,old_access,
                        begin=0x027fce00,end=0x027ffeff)
    game.initialize()
    # Bind the stock device callbacks to the test address for this CPU only.
    with patch.object(stock,'RUNTIME',WORKER):
        cart.hook_runtime()
    overlay = cart.fs[stock.SDB]
    reads = []
    pending = False

    def fifo(cpu,access,addr,size,value,ctx):
        nonlocal pending
        if stock.word(cpu,FLAG)==0x55aa9988:
            return
        if addr==0x040001a4:
            stock.word(cpu,addr,0 if pending else 0x80800000)
            pending = False
            return
        assert cpu.mem_read(0x040001a8,1)==b'\xb7'
        start = int.from_bytes(cpu.mem_read(0x040001a9,4),'big')
        pos = start + (len(reads)%128)*4
        assert pos==0x200+4*len(reads) and pos<0x2200
        reads.append(pos)
        cpu.mem_write(addr,overlay[pos:pos+4])
        pending = len(reads)%128==0

    hooks = [u.hook_add(UC_HOOK_MEM_READ,fifo,begin=a,end=a)
             for a in (0x040001a4,0x04100010)]
    ready = []

    def loaded(cpu,access,addr,size,value,ctx):
        if value==0x55aa9988:
            assert len(reads)==2048
            # The ARM routine has already fixed the pointers. The host
            # checks its result against the independent byte-level model.
            assert cpu.mem_read(WORKER,0x2000)==relocate(overlay)[0x200:0x2200]
            # Resume the modeled NAND status response after the final B7 word.
            stock.word(cpu,0x04100010,0x80808080)
            ready.append(value)

    hooks.append(u.hook_add(UC_HOOK_MEM_WRITE,loaded,begin=FLAG,end=FLAG))
    try:
        for _ in range(2):
            game.run(6,0,4)
            assert len(reads)==2048 and len(ready)==1
    finally:
        for hook in hooks:
            u.hook_del(hook)
    game.legacy_hook = legacy
    return game


def trial(arm,program,adapter,lib,pages,active):
    cart = stock.Cart(arm,pages)
    cart.launch()
    cart.fs[stock.SDB] = bytes(model['corrected'](cart.fs[stock.SDB]))
    game = cold_start(cart,program,adapter)

    def write(cmd,pos,n):
        data = bytes((i*47+cmd+active)%256 for i in range(n))
        game.run(cmd,pos,n,data)
        game.store[pos:pos+n] = data
        game.run(6,pos,n)
        game.run(9,pos,n,data)
        game.run(9,pos,n,data[:-1]+bytes([data[-1]^1]),1)

    game.run(12)
    game.store[:] = b'\xff'*(2*HALF)
    for pos in (0,HALF-1,2*HALF-2):
        game.run(6,pos,2)
    for cmd,unit in ((11,65536),(15,4096)):
        pos = HALF-unit
        write(7,pos-1,3)
        write(8,pos+unit*2-1,3)
        game.run(cmd,pos+1,unit,expected=2)
        game.run(cmd,pos,unit-1,expected=2)
        game.run(6,pos-1,3)
        game.run(cmd,pos,unit*2)
        game.store[pos:pos+2*unit] = b'\xff'*(2*unit)
        game.run(6,pos-1,3)
        game.run(6,pos+2*unit-1,3)
    for n in (SCRATCH-1,SCRATCH,SCRATCH+1):
        write(8,HALF-1,n)
    write(7,HALF-12,514)
    write(8,2*HALF-513,513)
    write(8,active*HALF+255,258)
    status_start = 0x03807238
    offset = 0x644+status_start-sdk['WRAM']
    assert cart.u.mem_read(status_start,0x1f8)==program[offset:offset+0x1f8]
    assert cart.sram==game.store[active*HALF:(active+1)*HALF]
    model['check_xulu'](lib,cart,game.store,pages,active)
    cart.u.hook_del(game.legacy_hook)
    cart.writeback()
    assert cart.fs['/test.SAV']==game.store
    print('PASS observed DSi ranges with synthetic data, four initialization cases, direct dispatch, 512 KiB recovery',pages,'pages, final bank',active)


if __name__=='__main__':
    assert __debug__ and len(sys.argv)>=3
    check_conflicts()
    images = [sdk['arm_image'](Path(p)) for p in sys.argv[2:]]
    program = images[0][1]
    assert all(data==program for _,data in images)
    print('Shared ordinary ARM7 layout',*[code for code,_ in images])
    arm = stock.arm9(Path(sys.argv[1]),stock.XMENU)
    with tempfile.TemporaryDirectory() as work:
        lib = model['library'](work)
        adapter = assemble(work)
        for geometry in (64,128):
            for bank in (0,1):
                trial(arm,program,adapter,lib,geometry,bank)
