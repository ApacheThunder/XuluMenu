"""Exercise staged native 4 Mbit adapters with local images and disposable banks.

Usage: python3 tests/twl-banked.py STOCK_XMENU COMPATIBLE_GAME [...]
Inputs are opened read-only. A generated header covers the DSi-only
cartridge path and rejects a mismatched title category.
"""
import argparse
import ctypes as C
import runpy
import os, struct, subprocess, tempfile
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('stock', type=Path)
parser.add_argument('games', nargs='+', type=Path)
parser.add_argument('--reject-records', action='store_true',
                    help='Require explicit negative fixtures to fail before SRAM restore')
args=parser.parse_args()
stock=args.stock.resolve()
sources=[game.resolve() for game in args.games]
reject_records=args.reject_records
build=Path.cwd()
binary=Path("xulumenu.dsi").read_bytes()
symbols={w[2]:int(w[0],16) for line in subprocess.check_output(
    ["arm-none-eabi-nm","arm9/xulumenu-twl.elf"],text=True).splitlines() if len(w:=line.split())==3}
def word(b,pos):return struct.unpack_from('<I',b,pos)[0]
def put(u,pos,n):u.mem_write(pos,struct.pack('<I',n))
def execute(u,entry,args):
    stop=0x023ed000
    for i,v in enumerate(args): u.reg_write(UC_ARM_REG_R0+i,v)
    u.reg_write(UC_ARM_REG_SP,stop-64)
    u.reg_write(UC_ARM_REG_LR,stop|1)
    u.emu_start(entry,stop,count=12000000)
    assert u.reg_read(UC_ARM_REG_PC)==stop,hex(u.reg_read(UC_ARM_REG_PC))
    return u.reg_read(UC_ARM_REG_R0)

def staged(h,arm,overlay,size,records,success=True,cheats=False,output=None):
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for a,n in [(0x02000000,0x1000000),(0x04000000,0x2000),(0x037f8000,0x18000)]:
        u.mem_map(a,n)
    off,_,base,n=struct.unpack_from('<4I',binary,32)
    u.mem_write(base,binary[off:off+n])
    stage=0x02600000
    at=stage+0x2000+((word(h,44)+3)&~3)
    shift=0x2c if len(arm)==0x2af18 else 0
    if cheats:
        put(u,symbols['ar_native'],1)
        u.mem_write(symbols['ar_selected'],struct.pack('<III',word(arm,0x178+shift),0x178+shift,1))
    u.mem_write(stage,bytes(h))
    put(u,stage+0x1200,size)
    u.mem_write(at,bytes(arm))
    extra=at+((len(arm)+3)&~3)+((word(h,0x1cc)+3)&~3)
    u.mem_write(extra+word(arm,0x5bc+shift)-word(h,0x1d8),records)
    u.mem_write(0x02300000,struct.pack('<5I',word(h,48),0x2380000,0x2380000,len(arm),at))
    restored=[]
    def hook(cpu,pc,length,name):
        ret=0
        if name=='malloc':ret=0x02200000
        if name=='irai_preview_storage':
            assert cpu.reg_read(UC_ARM_REG_R2)==0x02200000
            cpu.mem_write(0x02200000,overlay)
            put(cpu,cpu.reg_read(UC_ARM_REG_R3),0xfffffffe)
            ret=1
        if name=='irai_restore_banks':
            restored.append(True)
            ret=1
        cpu.reg_write(UC_ARM_REG_R0,ret)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    for name in ['malloc','free','irai_preview_storage','irai_restore_banks','xulu_browser_writes','puts']:
        u.hook_add(UC_HOOK_CODE,hook,name,begin=symbols[name],end=symbols[name])
    rc=execute(u,symbols['irai_preview_prepare']|1,[0,stage,0x02300000])
    assert rc==int(success) and restored==([True] if success else []),(h[12:16],rc,restored)
    loaded=bytes(u.mem_read(at,len(arm)))
    if not success:
        assert loaded==arm
        return
    overlay=bytes(u.mem_read(0x02200000,len(overlay)))
    compact=len(arm)==0x22b40
    w=loaded[0x644+shift:0x644+shift+word(arm,len(arm)-28)]
    if compact:
        read,heap,worker=0xbd48,0x218,0x02fd4000
        heap_end=0x02fd7020
        assert w[0xbd10:0xbd48]==arm[0x644+0xbd10:0x644+0xbd48]
        assert w[0xbfe8:0xc158]==arm[0x644+0xbfe8:0x644+0xc158]
    else:
        read,heap,call={0x28f84:(0xee40,0x5e88,0xf4dc),0x2909c:(0xeea4,0x5ee4,0xf540),
                        0x2914c:(0xeef4,0x5ee4,0xf5d0),0x29164:(0xeef4,0x5ee4,0xf5d0),
                        0x2a318:(0xf554,0x6130,0xfc20),0x2a2ec:(0xf538,0x6144,0xfc04),
                        0x2af18:(0xf658,0x63a0,0xfcf4)}[len(arm)]
        r4=len(arm) in (0x2a318,0x2a2ec)
        high=r4 or shift
        for at in (0x1f4,0x1fc,0x220):
            assert word(w,read+at)==(0xe5943000 if r4 else 0xe5953000)
        worker=0x02fd8000 if high else 0x02fd4000
        heap_end=max(worker+0x2000,0x02fd7000 if cheats else 0)+32
        for delta,target in zip([0,24,48,72,92,112,120],[0,0x1fc,0x1fc,0x1f4,0x204,0x20c,0x28]):
            p=call+delta
            assert word(w,p)==0xeb000000|(((read+target-p-8)>>2)&0xffffff)
        assert word(w,read+0x320+(0x34 if cheats else 0x44))==0x037f8000+heap+4
        assert word(w,read+0x320+0xa8)==0x037f8000+read+0x8f
    u.mem_write(0x037f8000,w)
    start=(word(records,16)+word(records,20)+word(records,28)+31)&~31
    def reserve():
        if not compact:
            return execute(u,0x037f8000+heap,[1,start,0x02ffc000,1])
        for i,v in enumerate([1,start,0x02ffc000,1]):
            u.reg_write(UC_ARM_REG_R0+i,v)
        u.reg_write(UC_ARM_REG_SP,0x0380f800)
        u.emu_start(0x037f8219,0x037f821c,count=100000)
        assert u.reg_read(UC_ARM_REG_PC)==0x037f821c,hex(u.reg_read(UC_ARM_REG_PC))
        return u.reg_read(UC_ARM_REG_R0)
    if cheats:
        u.mem_map(0x06020000,0x20000)
        runtime=(build/'data/twlarengine.bin').read_bytes()
        payload=runtime.ljust(2048,b'\0')+struct.pack('<5I',word(arm,0x178+shift),0x178,1,0xd2000000,0)
        payload=payload.ljust(0xc0c,b'\0')
        check=2166136261
        for (value,) in struct.iter_unpack('<I',payload):
            check=((check^value)*16777619)&0xffffffff
        put(u,0x0380fffc,word(arm,0x178+shift))
        u.mem_write(0x06038000,payload)
        for mapped, signature in [(0,check),(2,check^1)]:
            put(u,0x04000240,mapped)
            put(u,0x06038c0c,signature)
            assert reserve()==heap_end
            assert word(u.mem_read(0x0380fffc,4),0)==word(arm,0x178+shift)
        put(u,0x06038c0c,check)
    assert reserve()==heap_end
    if cheats:
        assert bytes(u.mem_read(0x02fd6000,len(payload)))==payload
        assert word(u.mem_read(0x0380fffc,4),0)==0x02fd6000
    u.mem_map(0x04100000,4096)
    reads=[]
    ready=[False]
    def fetch(cpu,access,addr,length,v,ctx):
        if addr==0x040001a4:
            put(cpu,addr,0 if ready[0] else 0x80800000)
            ready[0]=False
            return
        assert cpu.mem_read(0x040001a8,1)==b'\xb7'
        sector=int.from_bytes(cpu.mem_read(0x040001a9,4),'big')
        pos=sector+4*(len(reads)%128)
        assert pos==512+4*len(reads)
        reads.append(pos)
        put(cpu,addr,word(overlay,pos))
        ready[0]=len(reads)%128==0
    hooks=[u.hook_add(UC_HOOK_MEM_READ,fetch,begin=a,end=a) for a in [0x040001a4,0x04100010]]
    if compact:
        # A damaged pointer list must never be applied or cached.
        saved=overlay
        overlay=overlay[:0x21ff]+bytes([overlay[0x21ff]^1])+overlay[0x2200:]
        u.reg_write(UC_ARM_REG_SP,0x023ec000)
        u.emu_start(0x037f8000+read+0x6d,0x023ed000,count=500000)
        assert u.reg_read(UC_ARM_REG_PC)==0x037f8000+0xbca8+0x40
        assert word(u.mem_read(worker-0x300,4),0)==0 and len(reads)==2048
        reads.clear()
        overlay=saved
    assert execute(u,0x037f8000+read+0x6d,[])==worker
    assert len(reads)==2048
    assert bytes(u.mem_read(worker-0x300,4))==struct.pack('<I',0x55aa9988)
    assert bytes(u.mem_read(worker+24,8))==struct.pack('<II',0,2)
    assert execute(u,0x037f8000+read+0x6d,[])==worker and len(reads)==2048

    for hook_id in hooks: u.hook_del(hook_id)
    # Run the relocated read and write veneers. Only NAND, SRAM and the
    # hardware FIFO are modeled. No source game file is opened for writing.
    import trace_banked as hardware
    from unittest.mock import patch
    cart=hardware.Cart.__new__(hardware.Cart)
    cart.u=u
    cart.pages=word(overlay,0x20c)
    cart.block=cart.pages*2048
    cart.events=[]
    cart.sram=bytearray(262144)
    cart.nand={base+i:bytearray([k+7])*cart.block for k,base in enumerate(hardware.BANKS)
               for i in range(0,262144,cart.block)}
    with patch.object(hardware,'RUNTIME',worker): cart.hook_runtime()
    cart.entry=0x037f8000+read
    put(u,0x02fffe60,0xb11802fe)
    if compact:
        replay=runpy.run_path(str(root/'tests/compact-banks.py'))
        with patch.object(hardware,'RUNTIME',worker):
            active=int(cheats)
            expected=replay['commands'](cart,w,active)
        base=hardware.BANKS[1-active]
        inactive=b''.join(cart.nand[base+i] for i in range(0,hardware.HALF,cart.block))
        assert inactive==expected[(1-active)*hardware.HALF:(2-active)*hardware.HALF]
        if output is not None:
            output.update(active=active,sram=bytes(cart.sram),other=inactive,
                          expected=bytes(expected),overlay=overlay)
        return loaded
    assert cart.io(262140,8)==bytes([7]*4+[8]*4)
    # The erase adapter must return an alignment error via the right
    # descriptor. Put different sentinels behind r4 and r5.
    for offset in (0x204,0x20c):
        for reg in (4,5):
            put(u,0x02230000+reg*4,0x02230100+reg*4)
            put(u,0x02230100+reg*4,0xdeadbeef)
            u.reg_write(UC_ARM_REG_R0+reg,0x02230000+reg*4)
        execute(u,cart.entry+offset,[1,1])
        for reg in (4,5):
            value=word(u.mem_read(0x02230100+reg*4,4),0)
            assert value==(2 if reg==(4 if r4 else 5) else 0xdeadbeef)
    sample=bytes(range(32))
    cart.io(262132,32,sample)
    assert cart.io(262132,32)==sample

    return loaded

def unit3_boot(loaded):
    from mmap import mmap, ACCESS_READ
    import runpy
    runner=runpy.run_path(str(root/'tests/native-twl-handoff.py'))
    binary=(build/'data/load.bin').read_bytes()
    syms={w[2]:int(w[0],16) for l in subprocess.check_output(
        ["arm-none-eabi-nm",build/"bootloader/load.elf"],text=True).splitlines() if len(w:=l.split())==3}
    with open('Local.nds','rb') as f, mmap(f.fileno(),0,access=ACCESS_READ) as rom:
        # File-backed synthetic cartridge. The inactive sections are zeros.
        cpu=runner['replay'](binary,syms,rom,prepare=lambda *_:loaded)
        assert cpu.mem_read(0x02ffe012,1)==b'\x03'
        runner['replay_entries'](binary,syms,rom)
        print('PASS DSi-only synthetic cartridge, both CPU handoffs')

def test(lib,path,unit3=False):
    with path.open("rb") as f:
        h=bytearray(f.read(4096))
        off=word(h,48)
        f.seek(off)
        arm=f.read(word(h,60))
        f.seek(word(h,0x1d0)+word(arm,0x5e8 if len(arm)==0x2af18 else 0x5bc)-word(h,0x1d8))
        original_records=records=f.read(32)
    if unit3:
        h[18]=3
        h[12:16]=b'TSTX'
        h[0x230:0x238]=b'XTST\x00\x00\x03\x00'
        h[30]=2
    negative=reject_records or (unit3 and path.stat().st_size>0x10000000)
    leaf=b'Local.nds'
    code=bytes(h[12:16])
    with open('Local.nds','wb') as f:
        f.write(h); f.seek(off); f.write(arm); f.truncate(path.stat().st_size)
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        os.mkdir(tmp+'/fat:')
        os.chdir(tmp+'/fat:')
        os.symlink('../../Local.nds','Local.nds')
        os.mkdir('dsystem')
        os.symlink('.','fat:')
        os.symlink(stock,'xmenu.dat')
        for pages in [64,128]:
            lib.initialize(pages)
            Path('dsystem/savetype.sdb').write_bytes(struct.pack('<4I',0xfeefab01,0x480000,0xfeefab02,0x500000))
            target=Path('Local.dsi.SAV')
            previous=Path('Local.SAV')
            journal=Path('dsystem/lastsave.sdb')
            seed=bytes([pages])*524288
            if pages==64: previous.write_bytes(seed)
            image=C.create_string_buffer(262144)
            active=C.c_int()
            assert lib.irai_preview_storage(leaf,None,image,C.byref(active)) and active.value==-2,code
            assert not lib.changes()
            # A synthetic TSTX cannot use the dual map reserved for exact
            # large profiles. The original title was tested separately.
            if negative:
                assert len(records)==32
                staged(h,arm,image.raw,path.stat().st_size,records,False)
                assert not lib.changes() and not journal.exists()
                print('PASS',code.decode(),pages,'pages, rejected before bank restore',
                      'invalid records' if reject_records else 'unknown large title')
                continue
            compact=code==b'VDEE'
            transfer={}
            if pages==64 or compact:
                if compact:
                    # The archived sample fails the actual bounds checks.
                    # Use synthetic ranges only in the host fixture. Never
                    # replace game records in the launcher or on disk.
                    if len(original_records)==32 and word(original_records,0)!=0x03000000:
                        staged(h,arm,image.raw,path.stat().st_size,original_records,False)
                    a=0x18000
                    b=word(arm,0x5bc)-word(arm,0x5c4)-a
                    records=struct.pack('<8I',0x3000000,a,0,0x1000,0x2f88000,b,0,0x2000)
                    for at in (0x21e0,16384+off%16384+0x644+0xc1d4):
                        bad=bytearray(image.raw)
                        bad[at]^=1
                        staged(h,arm,bytes(bad),path.stat().st_size,records,False)
                loaded=staged(h,arm,image.raw,path.stat().st_size,records,output=transfer if pages==64 else None)
                if unit3: unit3_boot(loaded)
                else:
                    staged(h,arm,image.raw,path.stat().st_size,records,cheats=True,output=transfer if pages==128 else None)
                    # Never stage into a game BSS extending into the AR page.
                    conflict=bytearray(records)
                    struct.pack_into('<I',conflict,28,0x02fd6004-word(records,16)-word(records,20))
                    staged(h,arm,image.raw,path.stat().st_size,bytes(conflict),False,True)
                    print('PASS native AR heap and save isolation',code.decode())
                staged(h,arm,image.raw,path.stat().st_size,bytes(32),False)
                bad=bytearray(arm);bad[0x644]^=1
                staged(h,bad,image.raw,path.stat().st_size,records,False)
                if unit3:
                    h[0x234]=4
                    staged(h,arm,image.raw,path.stat().st_size,records,False)
                    h[0x234]=0
            Path('Local.dsi.nds').write_bytes(b'x')
            assert not lib.irai_preview_storage(leaf,None,image,C.byref(active))
            Path('Local.dsi.nds').unlink()
            assert lib.irai_preview_storage(leaf,None,image,C.byref(active))
            if compact:
                image.raw=transfer['overlay']
            target.write_bytes(b'bad')
            assert not lib.irai_restore_banks(image,leaf) and not lib.changes()
            target.unlink()
            assert lib.irai_restore_banks(image,leaf)
            assert target.read_bytes()==(seed if pages==64 else b'\xff'*524288)
            assert lib.irai_trial_begin(b'fat:/',leaf,code)
            assert journal.exists() and not lib.irai_preview_storage(leaf,None,image,C.byref(active))
            before=target.read_bytes()
            if compact:
                active_bank=transfer['active']
                lib.set_half(active_bank,None)
                lib.set_half(1-active_bank,transfer['other'])
                assert lib.stage(transfer['sram']) and not journal.exists()
                result=transfer['expected']
            else:
                lib.set_half(0,None)
                lib.set_half(1,b'B'*262144)
                assert lib.stage(b'A'*262144) and not journal.exists()
                result=b'A'*262144+b'B'*262144
            assert target.read_bytes()==result and Path(str(target)+'.xulu-4m-bak').read_bytes()==before
            assert lib.irai_preview_storage(leaf,None,image,C.byref(active))
            if compact:
                image.raw=transfer['overlay']
            assert lib.irai_restore_banks(image,leaf)
            buf=C.create_string_buffer(524288);lib.fetch(buf)
            assert buf.raw==result
            if pages==64:
                assert previous.read_bytes()==seed
                previous.unlink()
            target.unlink()
            Path("dsystem/system.sdb").unlink()
        os.chdir('../..')
    if negative: return
    if code==b'VDEE': print('Synthetic ARM7i relocation fixture, both SRAM owners, failed fetch, actual worker writeback')
    print('PASS',code.decode(),'unit',h[18],'native stage, heap, worker fetch/reuse, 7 calls, seed, fresh, switch, both geometries',flush=True)

with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    src=root/'arm9/source'
    subprocess.run(['cc','-shared','-fPIC','-O2','-DXULU_IRAI_PREVIEW','-DXULU_IRAI_WRITE','-I',src,
                    root/'tests/bank-fixture.c',*[src/'native'/(a+'.c') for a in
                    ('save-files','save-transport','save-session','save-record','bank-patch')],'-o','fixture.so'],check=True)
    lib=C.CDLL('./fixture.so')
    for path in sources:test(lib,path)
    with sources[0].open('rb') as f:
        first=f.read(16)[12:]
    if not reject_records and first!=b'VDEE':
        test(lib,sources[0],True)
