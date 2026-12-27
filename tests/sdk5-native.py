"""Build a temporary test loader. Never package it or write a modified ROM."""
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from mmap import mmap, ACCESS_READ
from pathlib import Path
from struct import pack_into,unpack_from
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM

here=Path(__file__).resolve().parent
direct=runpy.run_path(str(here/'sdk5-direct.py'))
native=runpy.run_path(str(here/'native-twl-handoff.py'))
stock,sdk=direct['stock'],direct['sdk']
model=direct['model']
word=stock.word
FLAG,WORKER,HEAP=(direct[k] for k in ('FLAG','WORKER','HEAP'))
trap=0x022b1000


def symbols(elf):
    return {row[2]:int(row[0],16) for line in
            subprocess.check_output(['arm-none-eabi-nm',elf],text=True).splitlines()
            if len(row:=line.split())==3}


def build(tmp,cart,arm):
    adapter,_=direct['assemble'](tmp)
    shim=bytearray(direct['shim_bytes'](cart.fs[stock.SDB],adapter)[:0x320])
    obj=tmp/'reserve.o'
    source=(here/'sdk5-reserve.s').read_text()
    source+=''.join(f'    .hword {pos},{delta}\n' for pos,delta in direct['POINTERS'].items())
    subprocess.run(['arm-none-eabi-as','-o',obj,'-'],check=True,
                   input=source+'finish:\n',text=True)
    subprocess.run(['arm-none-eabi-objcopy','-O','binary',obj,tmp/'reserve.bin'],check=True)
    stub=(tmp/'reserve.bin').read_bytes()
    shim+=stub
    assert len(shim)<=0x3f8
    # The heap hook and fixup live in WRAM. Put verify scratch in the
    # newly reserved area, away from executable code and the worker.
    assert unpack_from('<I',shim,0x248)[0]==0xe28f80d0
    assert shim[0x2c0:0x2c4]==bytes(4)
    pack_into('<I',shim,0x248,0xe59f8070)
    pack_into('<I',shim,0x2c0,FLAG+0x200)
    dest=0x320+symbols(obj)['fix']
    assert 0<dest-0x8c<2048
    pack_into('<H',shim,0x88,0xe000+((dest-0x8c)//2))
    patched=bytearray(arm)
    redirects=[]
    def redirect(site,prior,new):
        offset=site-sdk['WRAM']
        old=direct['branch'](site,prior)
        value=direct['branch'](site,new)
        assert arm[offset+0x644:offset+0x648]==old
        redirects.append((offset,int.from_bytes(old,'little'),int.from_bytes(value,'little')))
        patched[offset+0x644:offset+0x648]=value
    for cmd,(site,delta) in direct['calls'].items():
        redirect(site,sdk['HANDLERS'][cmd],direct['BASE']+delta)
    offset=0x037fde88-sdk['WRAM']
    assert unpack_from('<I',arm,offset+0x644)[0]==0xe92d40f8
    jump=unpack_from('<I',direct['branch'](0x037fde88,direct['BASE']+0x320))[0]&~0x01000000
    redirects.append((offset,0xe92d40f8,jump))
    pack_into('<I',patched,offset+0x644,jump)
    pos=direct['BASE']-sdk['WRAM']+0x644
    patched[pos:pos+len(shim)]=shim
    assert native['checksum'](arm)==0xc5798938
    gen = (f"#define EXPECTED_ARM7 {native['checksum'](patched)}u\n"
           "static const uint8_t adapter[]={"+','.join(map(str,shim))+"};\n"
           "static const uint32_t redirects[][3]={"+','.join('{%d,%d,%d}'%r for r in redirects)+"};\n")
    (tmp/'sdk5-data.h').write_text(gen)
    prepare=build_arm9(tmp,bytes(patched))
    boot=tmp/'bootloader'
    shutil.copytree(here.parent/'bootloader',boot,ignore=shutil.ignore_patterns('build','*.map','*.elf','*.bin'))
    shutil.copytree(here.parent/'common',tmp/'common')
    (tmp/'dual').symlink_to(here.parent/'dual',target_is_directory=True)
    (tmp/'arm9').symlink_to(here.parent/'arm9',target_is_directory=True)
    subprocess.run(['make','-j2','LIBNDS='+os.environ['LIBNDS']],cwd=boot,check=True)
    return (boot/'load.bin').read_bytes(),symbols(boot/'load.elf'),bytes(patched),prepare


def build_arm9(tmp,expected):
    src=tmp/'stage.c'
    src.write_text("""
#include "native/sdk5-stage.h"
int prepare(struct xulu_twl_staging *s) {
    struct xulu_twl_segment images[4];
    if(!xulu_twl_layout(s,images,true) || !sdk5_stage_fixture(s,&images[1])) return 0;
    s->hashes[1]=xulu_twl_checksum((uint8_t*)images[1].staging,images[1].length);
    return 1;
}
""")
    elf=tmp/'stage.elf'
    subprocess.run(['arm-none-eabi-gcc','-Os','-march=armv5te','-marm','-nostdlib',
                    '-DXULU_SDK5_SIMULATION','-I',tmp,'-I',here.parent/'arm9/source',
                    '-Wl,-Ttext=0x02000000,-e,prepare',src,'-o',elf],check=True)
    subprocess.run(['arm-none-eabi-objcopy','-O','binary',elf,tmp/'stage.bin'],check=True)
    entry=symbols(elf)['prepare']
    def prepare(header,size,raw):
        u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.mem_map(0x02000000,0x1000000)
        u.mem_write(0x02000000,(tmp/'stage.bin').read_bytes())
        base=native['STAGE']
        at=native['DATA']+0x6f864
        u.mem_write(base,bytes(header))
        word(u,base+0x1200,size)
        u.mem_write(at,raw)
        for addr in (base+12,base+28,base+0x1200,at+0x644):
            old=word(u,addr)
            word(u,addr,old^0x10000)
            previous=bytes(u.mem_read(at,len(raw)))
            assert stock.run(u,entry,base)==0
            assert u.mem_read(at,len(raw))==previous
            word(u,addr,old)
        assert stock.run(u,entry,base)==1
        assert word(u,base+0x120c)==native['checksum'](expected)
        assert u.mem_read(at,len(raw))==expected
        assert stock.run(u,entry,base)==0
        return bytes(u.mem_read(at,len(raw)))
    return prepare


def run_cpu(cpu,expected,cart):
    direct['startup'](cpu,expected,loaded=True)
    # Native DSi startup clears the arena before entering the shared allocator.
    # Its arguments and boundaries were captured in melonDS.
    cpu.mem_write(FLAG,bytes(0x02ffc000-FLAG))
    args=[1,FLAG,0x02ffc000,1]
    for i in (1,2,3):
        bad=args.copy()
        bad[i]+=4
        stock.run(cpu,0x037fde88,*bad,end=trap)
        assert not any(cpu.mem_read(FLAG,HEAP+32-FLAG))
    # Other arena calls must retain their original bounds.
    assert stock.run(cpu,0x037fde88,8,0x03030860,0x03040000,1)==0x03030880
    assert word(cpu,0x038098ec)==0x03030860
    assert stock.run(cpu,0x037fde88,*args)==HEAP+32
    assert word(cpu,0x038098d0)==HEAP and word(cpu,HEAP+12)==0x02ffc000
    assert word(cpu,FLAG)==0
    assert word(cpu,0x02fffe60)==0xb11802fe
    # Follow the staged Thumb branch for each rejected relocation.
    entry=direct['BASE']+0x88
    original=cart.fs[stock.SDB][0x200:0x2200]
    for pos in direct['POINTERS']:
        bad=bytearray(original)
        bad[pos]^=4
        cpu.mem_write(WORKER,bytes(bad))
        stock.run(cpu,entry|1,end=trap)
        assert word(cpu,FLAG)==0 and cpu.mem_read(WORKER,len(bad))==bad
    cpu.mem_write(WORKER,bytes(0x2000))
    word(cpu,0x0380b7c0,sdk['DESC'])
    game=direct['Direct'].__new__(direct['Direct'])
    game.cpu=cpu
    game.store=bytearray(cart.saved)
    game.transaction=game.enabled=False
    game.heap_header=bytes(cpu.mem_read(HEAP,32))
    game.attach_services()
    return direct['fetch_worker'](cart,game)


def main(tmp,menu,path):
    code,arm=sdk['arm_image'](path)
    assert code=='IRAI'
    lib=model['library'](tmp)
    stockarm=stock.arm9(menu,stock.XMENU)
    for pages in (64,128):
        cart=stock.Cart(stockarm,pages)
        cart.launch()
        cart.fs[stock.SDB]=bytes(model['corrected'](cart.fs[stock.SDB]))
        if pages==64:
            loader,sym,expected,prepare=build(tmp,cart,arm)
        with path.open('rb') as f,mmap(f.fileno(),0,access=ACCESS_READ) as rom:
            if pages==64:
                native['replay'](loader,sym,rom,bad_sample=True)
                native['replay'](loader,sym,rom,damaged_stage=True)
                native['replay'](loader,sym,rom,bad_layout=True)
            cpu=native['replay'](loader,sym,rom,prepare=prepare)
        old=cart.u
        cart.u=cpu
        game=run_cpu(cpu,expected,cart)
        for cmd,pos in ((7,stock.HALF-12),(8,2*stock.HALF-514),(7,0)):
            payload=bytes((i+cmd)%256 for i in range(514))
            game.run(cmd,pos,len(payload),payload)
            game.store[pos:pos+len(payload)]=payload
            game.run(6,pos,len(payload))
            game.run(9,pos,len(payload),payload)
        active=word(cpu,WORKER+28)
        model['check_xulu'](lib,cart,game.store,pages,active)
        cart.u=old
        cart.writeback()
        assert cart.fs['/test.SAV']==game.store
        print('PASS IRAI compiled loader to ARM7 heap, worker and 512 KiB recovery',pages)


if __name__=='__main__':
    assert __debug__ and len(sys.argv)==3
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp),Path(sys.argv[1]),Path(sys.argv[2]))
