"""Read-only XuluDisk recovery review. Stop at handoffs, before any device operation."""
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import zlib

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_PC

root = Path(__file__).resolve().parents[1]
decode = runpy.run_path(str(root/'tools/pack-recovery.py'))['decode_lz10']
embedded = decode((root/'arm9/binaries/udisk.srl').read_bytes())
bundle = Path(sys.argv[1]).read_bytes()
assert bundle[:8] == b'NRIOSD01'
stock = b''.join(zlib.decompress(bundle[o:o+n]) for o,n,_,_ in
                 struct.iter_unpack('<4I',bundle[12:108]))
assert len(stock)==0xc0000 and zlib.crc32(stock)==0x3dbef02e
assert zlib.crc32(embedded)==0xdb50bedb

def section(image, offset):
    pos,_,_,length=struct.unpack_from('<4I',image,offset)
    data=image[pos:pos+length]
    assert len(data)==length
    return data

assert section(embedded,48)==section(stock,48)
code=section(embedded,32)
assert code[:0xba00]==section(stock,32)[:0xba00]
assert code!=section(stock,32)
print('PASS stock and embedded ARM7 match, ARM9 startup and format code match, whole images differ')

# Run just the two key checks in RAM. No emulated storage or format
# routine is reachable. The first check starts after hardware setup.
base=0x02000000
cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
cpu.mem_map(base,0x100000)
cpu.mem_map(0x04000000,0x1000)
cpu.mem_write(base,code)
def stop(emu,pc,size,data):
    emu.emu_stop()
for addr in (0x233c,0x24a4,0x24f4,0x1550,0x16fc):
    cpu.hook_add(UC_HOOK_CODE,stop,begin=base+addr,end=base+addr)
def route(start,held):
    cpu.mem_write(0x04000130,struct.pack('<H',1023^held))
    cpu.emu_start(base+start,base+len(code),count=96)
    return cpu.reg_read(UC_ARM_REG_PC)-base

paths=set()
for held in range(1024):
    pc=route(0x22ec,held)
    assert pc in (0x233c,0x24a4,0x24f4)
    paths.add((pc,cpu.reg_read(UC_ARM_REG_R0) if pc==0x24a4 else None))
assert paths=={(0x233c,None),(0x24f4,None),(0x24a4,1),(0x24a4,2),(0x24a4,3)}
for initialized in (0,1):
    for held in (0,4,8,12):
        cpu.reg_write(UC_ARM_REG_R4,base+0x8b87c)
        cpu.reg_write(UC_ARM_REG_R5,base+0x8b880)
        cpu.mem_write(base+0x8b878,struct.pack('<I',initialized))
        assert route(0x1524,held)==(0x1550 if not initialized or held==12 else 0x16fc)
print('PASS 1024 stock input states and 8 format gate cases, stopped before format or SRAM operations')

routing=runpy.run_path(str(root/'tests/boot-routing.py'))
replay=routing['replay']
image=Path('XuluDisk.nds').read_bytes()
sym={f[2]:int(f[0],16) for line in subprocess.check_output(
    ['arm-none-eabi-nm','arm9/xulu-bridge.elf'],text=True).splitlines() if len(f:=line.split())==3}
A,B,SELECT,START,UP,DOWN,R,L,X=1,2,4,8,64,128,256,512,1024
Y=2048
normal=['USB probe','retail init','mount']
# No mount is attempted when the user explicitly chooses emergency rescue.
replay(image,sym,['payload 0'],keys=L|R,fat=False,buttons=[UP,A,Y,X])
replay(image,sym,[],keys=L|R,fat=False,buttons=[UP,A,Y,B])
for held in (START,SELECT,START|SELECT):
    replay(image,sym,[],keys=L|R|held,buttons=[UP,A,A,B])
replay(image,sym,[],keys=L|R,buttons=[UP,A,A|B])
replay(image,sym,normal,fat=False,buttons=[UP,A,Y,B])
replay(image,sym,normal+['payload 0'],keys=L|R,fat=False,buttons=[UP,A,A,X])
replay(image,sym,normal+['stock check','journal','payload 4'],
       keys=L|R,menu=bytes(4096),buttons=[A])
replay(image,sym,[],keys=L|R,menu=bytes(4096),buttons=[A|B])
replay(image,sym,normal+['stock check'],keys=L|R,menu=bytes(4096),
       buttons=[A],fault='journal',reason='Check pending save')
for file in sys.argv[2:]:
    sample=Path(file).read_bytes()
    replay(image,sym,normal+['stock check','journal','payload 4'],
           keys=L|R,menu=sample,buttons=[A],fault='real menu')
    replay(image,sym,normal+['stock check'],keys=L|R,menu=sample,buttons=[A],
           files=('fat:/autorun3.nds',),fault='real menu',reason='Autorun has priority')
    replay(image,sym,normal+['stock check'],keys=L|R,menu=sample,buttons=[A],
           fault='short menu',reason='Menu read error')
    print('PASS stock menu one-press handoff, short read and autorun block',Path(file).name)
replay(image,sym,normal+['save check'],files=('/boot.nds',),saved=False,buttons=[UP,A,A],
       reason='Save writeback locked')
for button,extra in ((B,[]),(X,['payload 0'])):
    replay(image,sym,['USB probe']+normal+extra,keys=L|R,usb=True,fat=False,
           buttons=[DOWN,DOWN,A,A,button])
replay(image,sym,normal,usb=True,fault='journal',buttons=[UP,A],reason='Check pending save')
replay(image,sym,normal+['journal','journal','payload 3'],keys=L|R,buttons=[UP,A,X,Y])
replay(image,sym,normal+['journal'],keys=L|R,buttons=[UP,A,X,A,B])
replay(image,sym,normal+['payload 3'],keys=L|R,fat=False,buttons=[UP,A,X,Y])
replay(image,sym,normal,keys=L|R,fault='journal',buttons=[UP,A,X],reason='Check pending save')
print('PASS guarded stock boot, USB rescue, format warning, cancellation and failed journal locks')

options=[UP,UP,A]
replay(image,sym,normal+['journal','format plan'],keys=L|R,buttons=options+[B],format_keys=True)
replay(image,sym,normal+['format plan'],keys=L|R,fat=False,buttons=options+[B],format_keys=True)
replay(image,sym,normal,keys=L|R,fault='journal',buttons=options,reason='Check pending save')
replay(image,sym,normal+['journal','journal','payload 3'],keys=L|R,buttons=[UP,A,X,A,Y])
checked=normal+['journal','format plan','format plan']
confirm=[0,L|R,L|R|A]
for full in (0,1):
    for index,kib in enumerate((64,16,32)):
        review=options+[DOWN]*full+[16]*index+[A]
        for cancel in ([B],[L|R|A,B],[0,A,B],[0,L|R|A|B]):
            replay(image,sym,checked,keys=L|R,buttons=review+cancel,format_keys=True)
        replay(image,sym,checked+['journal','unmount',('format',full,kib)],
               keys=L|R,buttons=review+confirm,format_keys=True)
        replay(image,sym,normal+['format plan','format plan',('format',full,kib)],
               keys=L|R,fat=False,buttons=review+confirm,format_keys=True)
replay(image,sym,normal+['journal','format plan'],keys=L|R,buttons=options,format_keys=True,fault='bad plan',reason='Check boot maps')
replay(image,sym,checked,keys=L|R,buttons=options+[A],format_keys=True,fault='changed plan',reason='Check boot maps')
replay(image,sym,checked+['journal','unmount',('format',0,32)],keys=L|R,buttons=options+[16,A]+confirm,format_keys=True,fault='large')
print('PASS mounted and unmounted format, release, cancel, journal, 2 GiB limit and changed map')

# Compare each returned boot sector through the final linked UI, using a
# host copy of the same formatter to simulate the sector read from storage.
import ctypes
from tempfile import TemporaryDirectory
with TemporaryDirectory() as tmp:
    so=Path(tmp)/"fat.so"
    subprocess.run(["cc","-shared","-fPIC","-O2",root/"arm9/source/format/runtime.c","-o",so],check=True)
    lib=ctypes.CDLL(str(so))
    sector=ctypes.create_string_buffer(512)
    assert lib.udisk_build_volume_boot_sector(488064,sector)
    stock_sector=sector.raw
    assert lib.udisk_build_aligned_32k_boot_sector(488064,sector,ctypes.byref(ctypes.c_uint()))
    small_sector=sector.raw
    assert lib.udisk_build_aligned_boot_sector(32,488064,sector,ctypes.byref(ctypes.c_uint()))
    layouts={64:stock_sector,16:sector.raw,32:small_sector}
    for full in (0,1):
        for aligned,kib in enumerate(layouts):
            review=options+[DOWN]*full+[16]*aligned+[A]
            for data in (*layouts.values(),b''):
                reason='Cannot reread FAT' if not data else 'FAT readback mismatch'
                if data==layouts[kib]:
                    reason='Verified %d KiB clusters'%kib
                replay(image,sym,checked+['journal','unmount',('format',full,kib),'reopen','read back','closed'],
                       keys=L|R,buttons=review+[0,L|R,L|R|A],format_keys=True,formatted=data,reason=reason)
print('PASS 24 native format readbacks including mismatched and unreadable FAT boot sectors')
