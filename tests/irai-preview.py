"""Replay the IRAI test targets, or set IRAI_MENU=xulumenu.dsi or xmenu.dat
to exercise regular menu images with the same save and switching traces.
"""
import ctypes as ct
import os, runpy, subprocess, sys, tempfile
from mmap import mmap, ACCESS_READ
from pathlib import Path
from struct import pack, unpack_from
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR

root=Path(__file__).resolve().parents[1]
tests=root/'tests'
native=runpy.run_path(str(tests/'sdk5-native.py'))
direct,stock,sdk=(native[k] for k in ('direct','stock','sdk'))
word=stock.word
flag,worker,heap=(native[k] for k in ('FLAG','WORKER','HEAP'))
menu,rompath,sav,build=[Path(p).resolve() for p in sys.argv[1:5]]
assert __debug__
with rompath.open('rb') as f: header=f.read(4096)
code=header[12:16]
assert code in (b'IRAI',b'IRBO',b'IRAO',b'IRAF')
armoff=unpack_from('<I',header,48)[0]
base=armoff & ~16383
stem='Test '+code.decode()
leaf=(stem+'.nds').encode()
ds=Path(stem+'.SAV')
dsiname=stem+'.dsi.SAV'
raw=sav.read_bytes()
trace=Path(sys.argv[5]).read_text().splitlines() if len(sys.argv)>5 else []
write_test=len(sys.argv) in (7,9)
switch_test=len(sys.argv)==9
if switch_test:
    other_rom=Path(sys.argv[7]).resolve()
    diamond=Path(sys.argv[8]).read_bytes()
    assert len(diamond)==524288
if write_test:
    from zlib import crc32
    after=Path(sys.argv[6]).read_bytes()
    assert len(after)==524288 and after!=raw
assert len(raw)==524288
half=stock.HALF
menuarm=stock.arm9(menu,stock.XMENU)
loader=(build/'data/load.bin').read_bytes()
lsym=native['symbols'](build/'bootloader/load.elf')
if write_test and os.environ.get('IRAI_MENU'):
    sym=native['symbols'](build/'arm9/xulumenu-twl.elf')
    binary=(build/os.environ['IRAI_MENU']).read_bytes()
    assert b'Native DSi save test' not in binary and b'Checking 4 Mbit save' in binary
elif write_test:
    sym=native['symbols'](build/'arm9/irai-write.elf')
    binary=(build/'XuluWrite.dsi').read_bytes()
    assert b'Native DSi save test' in binary and b'Uses IRAI.dsi.SAV' in binary
else:
    sym=native['symbols'](build/'arm9/irai-preview.elf')
    binary=(build/'XuluRead.dsi').read_bytes()
    assert b'Native DSi preview' in binary and b'Saving is disabled.' in binary
assert subprocess.check_output(['python3',root/'tools/irai-preview.py'])==(root/'arm9/source/native/irai-preview.inc').read_bytes()

def storage(tmp):
    src=root/'arm9/source'
    wrapper=tmp/'storage.c'
    wrapper.write_text('''#include "bank-fixture.c"
#include "native/irai-preview.h"
int preview(unsigned char *window,unsigned char *out,int *active){
    struct xulu_sram_bus bus={NULL,transfer,NULL};
    memcpy(sram,window,BANK_BYTES);
    return irai_preview_storage("TEST_LEAF",&bus,out,active);
}
'''.replace('TEST_LEAF',leaf.decode()))
    subprocess.run(['cc','-O2','-fPIC','-shared','-DXULU_IRAI_PREVIEW',*(['-DXULU_IRAI_WRITE'] if write_test else []),
        '-I',src,'-I',tests,wrapper,*[src/'native'/(f+'.c') for f in
        ('save-files','save-transport','save-session','save-record','bank-patch')],'-o',tmp/'lib.so'],check=True)
    return ct.CDLL(str(tmp/'lib.so'))

def stage(header,size,arm,overlay,index):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(0x02000000,0x1000000)
    cpu.mem_map(0x04000000,0x2000)
    off,_,base,n=unpack_from('<4I',binary,0x20)
    cpu.mem_write(base,binary[off:off+n])
    ptr=0x02600000
    at=0x02602000+((unpack_from('<I',header,44)[0]+3)&~3)
    cpu.mem_write(ptr,bytes(header))
    word(cpu,ptr+0x1200,size)
    cpu.mem_write(at,arm)
    arm7i=at+((len(arm)+3)&~3)+((unpack_from('<I',header,0x1cc)[0]+3)&~3)
    cpu.mem_write(arm7i+0x470d8,pack('<8I',0x03000000,0x1f340,0,0x11104,0x02f88000,0x27d94,0,0x23f60))
    cpu.mem_write(0x02300000,pack('<5I',armoff,0x2380000,0x2380000,len(arm),at))
    def intercept(u,pc,n,what):
        result=0
        if what=='malloc':result=0x02200000
        if what=='irai_restore_banks':
            assert index==-2 and u.mem_read(u.reg_read(UC_ARM_REG_R0),half)==overlay
            restored.append(True)
            result=1
        if what=='irai_preview_storage':
            assert u.reg_read(UC_ARM_REG_R2)==0x02200000
            u.mem_write(0x02200000,overlay)
            word(u,u.reg_read(UC_ARM_REG_R3),index&0xffffffff)
            result=1
        u.reg_write(UC_ARM_REG_R0,result)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    restored=[]
    for k in ('malloc','free','irai_preview_storage','irai_restore_banks','xulu_browser_writes'):
        if k not in sym:continue
        cpu.hook_add(UC_HOOK_CODE,intercept,k,begin=sym[k],end=sym[k])
    fn=sym['irai_preview_prepare']|1
    for pos in (ptr+12,ptr+28,ptr+0x1200,at+0x644):
        v=word(cpu,pos)
        word(cpu,pos,v^0x10000)
        before=cpu.mem_read(at,len(arm))
        assert not stock.run(cpu,fn,0,ptr,0x02300000)
        assert cpu.mem_read(at,len(arm))==before
        word(cpu,pos,v)
    assert stock.run(cpu,fn,0,ptr,0x02300000)==1
    assert restored==([True] if index==-2 else [])
    patched=bytes(cpu.mem_read(at,len(arm)))
    assert word(cpu,ptr+0x120c)==native['native']['checksum'](patched)
    return patched

def check(cart,arm,active):
    from zlib import crc32
    cpu=cart.u
    direct['startup'](cpu,arm,loaded=True)
    cpu.mem_write(flag,bytes(0x02ffc000-flag))
    assert stock.run(cpu,0x037fde88,1,flag,0x02ffc000,1)==heap+32
    word(cpu,0x0380b7c0,sdk['DESC'])
    g=direct['Direct'].__new__(direct['Direct'])
    g.cpu=cpu
    g.store=bytearray(raw)
    g.transaction=g.enabled=False
    g.heap_header=bytes(cpu.mem_read(heap,32))
    if not write_test:g.handlers={k:direct['BASE']+(0 if k==6 else 0x1f4) for k in direct['calls']}
    def unexpected(*args): raise AssertionError('Unexpected write or legacy access')
    cpu.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,unexpected,begin=0x027fce00,end=0x027ffeff)
    g.attach_services()
    g.initialize()
    overlay=cart.fs[stock.SDB]
    reads=[]
    pending=[False]
    def fifo(u,access,addr,n,v,unused):
        if addr==0x040001a4:
            word(u,addr,0 if pending[0] else 0x80800000)
            pending[0]=False
        else:
            assert u.mem_read(0x040001a8,1)==b'\xb7'
            pos=int.from_bytes(u.mem_read(0x040001a9,4),'big')+4*(len(reads)%128)
            reads.append(pos)
            u.mem_write(addr,overlay[pos:pos+4])
            pending[0]=len(reads)%128==0
    hooks=[cpu.hook_add(UC_HOOK_MEM_READ,fifo,begin=a,end=a) for a in (0x040001a4,0x04100010)]
    assert stock.run(cpu,direct['BASE']+0x6d)==worker
    assert reads==list(range(512,8704,4))
    for h in hooks:cpu.hook_del(h)
    assert word(cpu,flag)==0x55aa9988
    assert word(cpu,worker+24)==(0 if active<0 else 0x55aa8866)
    assert word(cpu,worker+28)==(2 if active<0 else active)
    with direct['patch'].object(stock,'RUNTIME',worker):cart.hook_runtime()
    for offset in range(0,len(raw),1024):g.run(6,offset,1024)
    if write_test:
        counts={6:0,7:0,9:0}
        for line in trace:
            if not line.startswith('IO '):continue
            cmd,pos,n,digest=(int(x,16) for x in line.split()[1:])
            buf=bytes((after if cmd==7 else g.store)[pos:pos+n])
            assert crc32(buf)==digest
            g.run(cmd,pos,n,None if cmd==6 else buf)
            if cmd==7:g.store[pos:pos+n]=buf
            counts[cmd]+=1
        assert g.store==after and counts[7]==counts[9]>0 and counts[6]>0
        for off in range(0,len(raw),1024):g.run(6,off,1024)
        return
    if len(sys.argv)>5 and active==1:
        from zlib import crc32
        n=0
        for line in trace:
            if not line.startswith('IO 6 '):continue
            pos,length,digest=(int(x,16) for x in line.split()[2:])
            assert crc32(raw[pos:pos+length])==digest
            g.run(6,pos,length)
            n+=1
        assert n>2000
        print('PASS reload reads',n,flush=True)
    g.run(6,half-12,514)
    for k in (7,8,9,11,12,15):g.run(k,0,256,raw[:256],2)
    assert not any(e[0] in ('flush','load','sram write') for e in cart.events)

def switch_back(pages,trial,backup,journal):
    # Exercise the ordinary DS patch and save journal before returning to White.
    test=Path('fat:/test.SAV')
    test.write_bytes(diamond)
    assert lib.stage_route()==1
    disk=Path('fat:/dsystem/system.sdb')
    previous=disk.read_bytes()
    assert previous[12:16]==b'ADAE'
    before=lib.changes()
    out=ct.create_string_buffer(half)
    idx=ct.c_int(-3)
    assert not lib.preview(bytes(half),out,ct.byref(idx))
    assert journal.exists() and lib.changes()==before
    assert lib.stage(bytes(half)) and not journal.exists()
    assert test.read_bytes()==diamond
    assert lib.preview(bytes(half),out,ct.byref(idx)) and idx.value==-2
    assert out.raw==overlay
    assert stage(rom[:4096],len(rom),rom[armoff:armoff+0x28f84],overlay,-2)
    # Invalid, incomplete and conflicting data must stop before the first erase.
    trial.write_bytes(after[:-1])
    assert not lib.irai_restore_banks(out,leaf)
    trial.write_bytes(after)
    journal.write_bytes(b'new pending owner')
    assert not lib.irai_restore_banks(out,leaf)
    journal.unlink()
    ds.write_bytes(raw[:-1])
    assert not lib.irai_restore_banks(out,leaf)
    ds.write_bytes(raw)
    lib.corrupt()
    assert not lib.irai_restore_banks(out,leaf)
    assert lib.changes()==before and disk.read_bytes()==previous
    lib.set_half(1,diamond[half:])
    assert lib.irai_restore_banks(out,leaf)
    assert lib.changes()>before and disk.read_bytes()==overlay
    actual=ct.create_string_buffer(2*half)
    lib.fetch(actual)
    assert actual.raw==after
    before=lib.changes()
    assert lib.preview(bytes(half),out,ct.byref(idx)) and idx.value==-1
    assert lib.irai_trial_begin(b'fat:/',leaf,code)
    assert lib.stage(bytes(half)) and not journal.exists()
    assert lib.changes()==before and test.read_bytes()==diamond
    assert trial.read_bytes()==after and backup.read_bytes()==raw
    assert ds.read_bytes()==raw
    print('PASS Diamond round trip, guarded restore and unchanged backup',pages,flush=True)

def writeback(cart,pages):
    journal=Path("fat:/dsystem/lastsave.sdb")
    trial=Path('fat:')/dsiname
    backup=Path(str(trial)+'.xulu-4m-bak')
    assert not lib.irai_trial_begin(b"sd:/",leaf,code)
    # An internally valid save of the wrong language or edition must
    # never seed a fresh DSi file, even for the same trainer.
    for other in (b'IRAI',b'IRAO',b'IRBO',b'IRAF'):
        if other!=code:
            assert not lib.irai_trial_begin(b"fat:/",leaf,other)
            assert not trial.exists() and not journal.exists()
    assert lib.irai_trial_begin(b"fat:/",leaf,code)
    assert trial.read_bytes()==raw and journal.exists()
    assert not lib.irai_trial_begin(b"fat:/",leaf,code)
    owner=journal.read_bytes()
    assert owner.count(dsiname.encode())==3
    # A renamed or missing ROM must not silently disable native validation.
    sibling=Path('fat:')/leaf.decode()
    sibling.unlink()
    assert not lib.stage(bytes(cart.sram))
    assert journal.read_bytes()==owner and trial.read_bytes()==raw
    sibling.symlink_to(rompath)
    lib.initialize(pages)
    for j,base in enumerate(stock.BANKS):
        parts=[cart.nand.get(base+k) for k in range(0,half,cart.block)]
        assert all(x is None for x in parts) or all(x is not None for x in parts)
        lib.set_half(j,None if parts[0] is None else b''.join(parts))
    bad=bytearray(cart.sram)
    bad[0x19404]^=1
    assert not lib.stage(bytes(bad))
    assert journal.read_bytes()==owner and trial.read_bytes()==raw and not backup.exists()
    assert lib.stage(bytes(cart.sram))
    assert trial.read_bytes()==after and backup.read_bytes()==raw and not journal.exists()
    assert lib.stage(bytes(cart.sram)) and not lib.changes()
    assert trial.read_bytes()==after and backup.read_bytes()==raw
    assert ds.read_bytes()==raw
    # A new boot sees the DSi copy and leaves the original save and
    # previous DSi backup untouched if the user quits without saving.
    idx=ct.c_int(-2)
    out=ct.create_string_buffer(half)
    assert lib.preview(bytes(cart.sram),out,ct.byref(idx))
    assert lib.irai_trial_begin(b'/',leaf,code)
    assert lib.stage(bytes(cart.sram))
    assert trial.read_bytes()==after and backup.read_bytes()==raw
    assert not journal.exists() and ds.read_bytes()==raw
    if switch_test:
        # Never replace a newer valid resident save with an older disk file.
        trial.write_bytes(raw)
        assert not lib.preview(bytes(cart.sram),out,ct.byref(idx))
        assert not lib.changes() and not journal.exists()
        trial.write_bytes(after)
        switch_back(pages,trial,backup,journal)
        if os.environ.get('IRAI_MENU') and pages==128 and not Path('picker').exists():
            subprocess.run(['cc','-c',root/'arm9/source/native/save-record.c','-o','record.o'],check=True)
            subprocess.run(['c++','-std=c++17','-I',root/'arm9/source',tests/'irai-library.cpp',
                'record.o','-o','picker'],check=True)
            (Path('fat:')/ds).symlink_to(ds.resolve())
            subprocess.run(['./picker',leaf.decode()],check=True)
            note=Path(dsiname+'.xulu-restore')
            token=note.read_bytes()
            note.write_bytes(token[:-1])
            assert not lib.preview(bytes(cart.sram),out,ct.byref(idx))
            note.write_bytes(token)
            assert lib.preview(bytes(cart.sram),out,ct.byref(idx)) and idx.value==-2
            assert lib.irai_restore_banks(out,leaf) and lib.irai_trial_begin(b'/',leaf,code)
            assert not note.exists() and lib.stage(bytes(cart.sram))
            assert trial.read_bytes()==raw and ds.read_bytes()==raw
            assert not journal.exists()
            print("PASS reject torn receipt and accept exact approved restore",flush=True)
    trial.unlink()
    backup.unlink()

with tempfile.TemporaryDirectory() as work:
    folder=Path(work)
    lib=storage(folder)
    os.chdir(folder)
    Path('fat:/DSYSTEM').mkdir(parents=True)
    Path('fat:/xmenu.dat').symlink_to(menu)
    Path(leaf.decode()).symlink_to(rompath)
    (Path('fat:')/leaf.decode()).symlink_to(rompath)
    Path(dsiname+'.xulu-restore').symlink_to(Path('fat:')/(dsiname+'.xulu-restore'))
    if switch_test:Path('fat:/test.nds').symlink_to(other_rom)
    if write_test:Path(dsiname).symlink_to(Path('fat:')/dsiname)
    ds.write_bytes(raw)
    Path('fat:/dsystem').symlink_to('DSYSTEM')
    with rompath.open('rb') as f,mmap(f.fileno(),0,access=ACCESS_READ) as rom:
        for pages in (64,128):
            pair=pack('<III',*stock.BANKS,pages)
            Path('fat:/dsystem/savetype.sdb').write_bytes(pack('<4I',0xfeefab01,stock.BANKS[0],0xfeefab02,stock.BANKS[1]))
            image=ct.create_string_buffer(rom[:16384]+rom[base:base+245760])
            assert lib.bank_try_patch(image,pair)==2
            overlay=image.raw[:-1]
            Path('fat:/dsystem/system.sdb').write_bytes(overlay)
            for i in (-1,0,1):
                cart=stock.Cart(menuarm,pages)
                cart.saved=cart.fs['/test.SAV']=raw
                cart.launch()
                cart.fs[stock.SDB]=overlay
                lib.initialize(pages)
                for j in range(2):
                    lib.set_half(j,None if j==i else raw[half*j:half*(j+1)])
                if i>=0:
                    cart.sram[:]=raw[half*i:half*(i+1)]
                    for j in range(0,half,cart.block):del cart.nand[stock.BANKS[i]+j]
                out=ct.create_string_buffer(half)
                idx=ct.c_int(-2)
                assert lib.preview(bytes(cart.sram),out,ct.byref(idx)) and idx.value==i
                assert not lib.changes() and out.raw==overlay
                journal=Path('fat:/dsystem/lastsave.sdb')
                journal.write_bytes(b'pending')
                assert not lib.preview(bytes(cart.sram),out,ct.byref(idx))
                assert journal.read_bytes()==b'pending'
                journal.unlink()
                ds.write_bytes(raw[:-1])
                assert not lib.preview(bytes(cart.sram),out,ct.byref(idx))
                ds.write_bytes(raw)
                if i>=0:
                    assert not lib.preview(bytes(half),out,ct.byref(idx))
                else:
                    lib.corrupt()
                    assert not lib.preview(bytes(cart.sram),out,ct.byref(idx))
                assert not lib.changes()
                patched=stage(rom[:4096],len(rom),rom[armoff:armoff+0x28f84],overlay,i)
                cart.u=native['native']['replay'](loader,lsym,rom,prepare=lambda h,n,a:patched)
                check(cart,patched,i)
                if write_test:writeback(cart,pages)
                assert ds.read_bytes()==raw
                print('PASS native write' if write_test else 'PASS native preview',pages,i,flush=True)
