"""Replay DS homebrew staging through to the ARM7 entry. Mock FAT and external hardware."""
from pathlib import Path
import struct, subprocess, sys, zlib
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,
    UC_ARM_REG_PC,UC_ARM_REG_LR,UC_ARM_REG_SP)

def syms(elf):
    return {r[2]:int(r[0],16) for l in subprocess.check_output(['arm-none-eabi-nm',elf],text=True).splitlines() if len(r:=l.split())==3}

def replay(file,cancel=False,force_ds=False,game=None):
    rom=file.read_bytes()
    extra=[struct.unpack_from('<4I',rom,i) for i in (0x1c0,0x1d0)]
    # Images based below TWLCFG use the DS fallback even with both i sections.
    twl=(not force_ds and rom[18]==2 and struct.unpack_from("<I",rom,0x28)[0]>=0x02004000
         and all(x[0] and x[3] for x in extra))
    path=b'fat:/'+file.name.encode()+b'\0'
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,length in [(0x02000000,0x1000000),(0x037f8000,0x18000),(0x03fff000,0x6000),(0x06020000,0x20000)]:
        u.mem_map(base,length)
    def word(a):return struct.unpack('<I',u.mem_read(a,4))[0]
    def put(a,b):u.mem_write(a,struct.pack('<I',b))
    s=syms('arm9/xulumenu-twl.elf')
    image=Path('xulumenu.dsi').read_bytes()
    off,_,base,n=struct.unpack_from('<4I',image,32)
    u.mem_write(base,image[off:off+n])
    # Direct entry skips crt0. The ITCM load image initially overlaps .bss.
    start = s["__bss_start__"]
    u.mem_write(start, bytes(s["__bss_end__"] - start))
    u.mem_write(0x023ef000,path[5:])
    u.reg_write(UC_ARM_REG_R0,0x023ef000)
    u.reg_write(UC_ARM_REG_SP,0x023e0000)
    u.reg_write(UC_ARM_REG_R1,int(force_ds))
    if game:
        u.mem_write(0x023ef100,path)
        u.mem_write(0x023ef200,game)
        u.mem_write(0x023ef300,struct.pack('<II',0x023ef100,0x023ef200))
        u.reg_write(UC_ARM_REG_R0,0x023ef100)
        u.reg_write(UC_ARM_REG_R2,2)
        u.reg_write(UC_ARM_REG_R3,0x023ef300)
    cursor=0
    raw=(len(rom),zlib.crc32(rom)) in ((131072,0xbeb19b72),(308288,0xdefcf224))
    setup=[]
    steps=[]
    reads=[]
    def hook(cpu,pc,size,name):
        nonlocal cursor
        a,b,c,d=[cpu.reg_read(i) for i in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        result=0
        if name=='swiWaitForVBlank':
            u.mem_write(0x023fc004,struct.pack('<7I',0x4d4b4237,0,0,0,0x8000,1,0))
        elif name=='keysDown':result=2 if cancel else 1
        elif name=='xulu_finish_pending_native_save':
            setup.append('finish')
            result=1
        elif name=='retail_transfer':
            assert a==0xc1 and c==0xaf000000
            setup.append(b)
            result=1
        elif name=='stat':
            assert bytes(u.mem_read(a,len(path)+8))==path[:-1]+b'.savtype\0'
            result=0xffffffff
        elif name=='__errno':
            result=0x023ef900
            put(result,2)
        elif name=='fopen':cursor=0;result=1
        elif name=='fseek':cursor=len(rom) if c==2 else b
        elif name=='ftell':result=cursor
        elif name=='fread':
            reads.append((cursor,b*c))
            data=rom[cursor:cursor+b*c];u.mem_write(a,data);cursor+=len(data);result=len(data)//b
        elif name=='getcwd':u.mem_write(a,b'fat:/\0');result=a
        elif name=='snprintf':
            assert u.mem_read(d,6)==b'fat:/\0'
            u.mem_write(a,path);result=len(path)-1
        elif name=='puts':
            steps.append(bytes(u.mem_read(a,50)).split(b'\0',1)[0])
        cpu.reg_write(UC_ARM_REG_R0,result)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    handles=[u.hook_add(UC_HOOK_CODE,hook,k,begin=s[k],end=s[k]) for k in
        ('keysHeld','keysDown','scanKeys','retail_transfer','xulu_finish_pending_native_save','stat','__errno','fopen','fread','fclose','ftell','fseek','swiWaitForVBlank','DC_FlushRange','DC_InvalidateRange','snprintf','getcwd','puts')]
    stop=0x023ef800
    u.reg_write(UC_ARM_REG_LR,stop|1)
    if raw and cancel:
        u.emu_start(s['xulu_launch_twl_homebrew']|1,stop,count=30000000)
        assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_R0)==1
        assert not setup and any(b'Raw SRAM test' in line for line in steps)
        print(file.name,'PASS homebrew B cancel before SRAM activation')
        return
    if rom[0x12]==3:
        u.emu_start(s['xulu_launch_twl_homebrew']|1,stop,count=30000000)
        assert u.reg_read(UC_ARM_REG_PC)==stop and steps[-1].startswith(b'DSi-only header.')
        assert reads==[(0,4096)]
        print(file.name,'DSi-only header stopped before staging')
        return
    u.emu_start(s['xulu_launch_twl_homebrew']|1,s['runNativeTwlRetail'],count=30000000)
    if raw:
        assert setup==['finish',0x0b740000,0x0c330000], (steps,setup)
        assert b'Raw SRAM test' in steps[2]
        del steps[1:4]
        assert sum(n for _,n in reads[3:])==len(rom)
        del reads[3:]
    else: assert not setup
    assert steps==[b'\x1b[2JLoading homebrew...',b'\x1b[2JStarting homebrew...'],steps
    assert u.reg_read(UC_ARM_REG_PC)==s['runNativeTwlRetail'],hex(u.reg_read(UC_ARM_REG_PC))
    args=[u.reg_read(i) for i in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
    assert args[:2]==[1,len(rom)] and args[3]==int(twl)
    for handle in handles:u.hook_del(handle)
    s=syms('bootloader/load.elf')
    u.mem_write(0x06020000,Path('data/load.bin').read_bytes())
    for k,v in zip(['retailSlot','retailSize','retailHeaderHash','dsiMode'],args[:3]+[1 if twl else 2]):put(s[k],v)
    u.reg_write(UC_ARM_REG_SP,0x06037700)
    def ready(cpu,access,a,size,val,data):
        if a==0x4000006:
            u.mem_write(a,struct.pack('<H',191 if not u.mem_read(a,1)[0] else 0))
        else:u.mem_write(a,b'\0')
    for a in (0x02fffdfb,0x023ffdfb,0x04000006):
        u.hook_add(UC_HOOK_MEM_READ,ready,begin=a,end=a)
    a=s['prepare_dsi_nds_peripherals']
    u.hook_add(UC_HOOK_CODE,lambda c,*_:c.reg_write(UC_ARM_REG_PC,c.reg_read(UC_ARM_REG_LR)),begin=a,end=a)
    src,entry,dest,n,src7,entry7,dest7,n7=struct.unpack_from('<8I',rom,32)
    expected=[(0,4096),(src,n),(src7,n7)]
    if twl: expected.extend((x[0],x[3]) for x in extra)
    assert reads==expected,reads
    u.emu_start(s['main']|1,entry7,count=65000000)
    assert u.reg_read(UC_ARM_REG_PC)==entry7,hex(u.reg_read(UC_ARM_REG_PC))
    assert u.mem_read(dest7,n7)==rom[src7:src7+n7]
    header=0x02fffe00 if twl else 0x023ffe00
    if twl:
        for offset,_,addr,size in extra:
            assert u.mem_read(addr,size)==rom[offset:offset+size]
    assert word(header+0x24)==entry and word(header+0x70)==0x5f617267
    assert u.mem_read(word(header+0x74),word(header+0x78))==path+(game or b"")
    assert u.mem_read(header+0x12,1)==rom[0x12:0x13]
    slot=rom.find(b'\xed\xa5\x8d\xbf Chishm',src,src+n)
    if slot<0:
        assert u.mem_read(dest,n)==rom[src:src+n]
        print(file.name,'DS entry, ARM7, unmodified slotless ARM9 and argv passed')
        return
    d=dest+slot-src
    runtime=struct.unpack_from("<I",rom,slot+64)[0] or d
    assert word(d+64)==runtime and u.mem_read(d+96,4)==b'NRIO' and word(d+100)==0x123
    assert word(d+0x70)==runtime+0xe9 and u.mem_read(d+15,1)==rom[d-dest+src+15:d-dest+src+16]
    assert u.mem_read(dest,d-dest)==rom[src:src+d-dest]
    assert u.mem_read(d+16384,n-(d-dest)-16384)==rom[src+d-dest+16384:src+n]
    print(file.name,'DSi extended' if twl else 'DS','entry, ARM7 image, ARM9 image, NRIO V2 and argv passed')

for name in sys.argv[1:]:
    file=Path(name)
    replay(file)
    if file.name.lower().startswith('gbarunner'):
        for mode in (False,True):
            replay(file,force_ds=mode,game=b'fat:/Games/Test Game.gba\0')
        print('PASS game argument with spaces, default and forced DS launches')
    if file.read_bytes()[18]==2: replay(file,force_ds=True)
    if (file.stat().st_size,zlib.crc32(file.read_bytes())) in ((131072,0xbeb19b72),(308288,0xdefcf224)):
        replay(file,True)
