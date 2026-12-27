"""Verify DS and DSi staging, mode isolation and homebrew exclusion."""
from pathlib import Path
from unicorn import Uc,UC_MODE_ARM,UC_ARCH_ARM
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_PC,UC_ARM_REG_SP,UC_ARM_REG_LR
import struct,subprocess
sym={w[2]:int(w[0],16) for line in subprocess.check_output(
    ["arm-none-eabi-nm","arm9/xulumenu-twl.elf"],text=True).splitlines() if len(w:=line.split())==3}
for image in ("xmenu.dat","xulumenu.dsi"):
    data=Path(image).read_bytes()
    off,_,base,n=struct.unpack_from("<4I",data,32)
    for native in (False,True):
        for mode,slot,count in [(0,0x300000,0),(0,0x300000,1),(1,0x300000,1),(2,0x300000,1),(2,1,1)]:
            u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
            vram=0x06860000
            for at,length in ((0x02000000,0x1000000),(0x04000000,0x1000),(vram,0x20000)): u.mem_map(at,length)
            u.mem_write(base,data[off:off+n])
            packet=struct.pack("<5I",0x037f8100,244,count,0x02002000,1)
            u.mem_write(sym['ar_selected'],packet)
            u.mem_write(sym["ar_native"],struct.pack("<I",int(native)))
            for i,arg in enumerate((slot,0x400000,123,mode)): u.reg_write(UC_ARM_REG_R0+i,arg)
            stop=0x023f0000
            u.reg_write(UC_ARM_REG_SP,stop-64)
            u.reg_write(UC_ARM_REG_LR,stop|1)
            u.emu_start(sym["stage_native_loader"]|1,stop,count=600000)
            assert u.reg_read(UC_ARM_REG_PC)==stop
            active=count and slot!=1 and (mode==1)==native
            prefix="twlar" if native else "ar"
            expected=bytearray(Path("data/arload.bin" if active and not native else "data/load.bin").read_bytes())
            struct.pack_into("<4I",expected,32,mode,slot,0x400000,123)
            assert u.mem_read(vram,len(expected))==expected
            payload=vram+(0x18000 if native else 0x1a000)
            assert u.mem_read(payload+0x800,len(packet))==(packet if active else bytes(len(packet)))
            if active:
                runtime=Path(f"data/{prefix}engine.bin").read_bytes()
                assert u.mem_read(payload,len(runtime))==runtime
                if native:
                    words=u.mem_read(vram+0x18000,0xc0c)
                    checksum=2166136261
                    for (value,) in struct.iter_unpack('<I',words):
                        checksum=((checksum^value)*16777619)&0xffffffff
                    assert struct.unpack('<I',u.mem_read(vram+0x18c0c,4))[0]==checksum
    print("PASS",image,"AR handoff, no-code fallback, mode isolation and homebrew exclusions")

# Exercise the real combined VRAM staging path for NTR and native launch routes.
for image in ("xmenu.dat","xulumenu.dsi"):
    data=Path(image).read_bytes()
    off,_,base,n=struct.unpack_from("<4I",data,32)
    mapper=Path("data/dual.bin").read_bytes()
    ar=Path("data/arengine.bin").read_bytes()
    assert len(mapper)<=0xf00 and len(ar)<=0x800
    for mode in (0,1,2):
        for count in (0,1,128):
            u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
            vram=0x06860000
            for at,length in ((0x02000000,0x1000000),(0x04000000,0x1000),(vram,0x20000)):
                u.mem_map(at,length)
            u.mem_write(base,data[off:off+n])
            packet=struct.pack("<III",0x037fbcec,0x178,count)+struct.pack("<II",0x02010000,123)*count
            u.mem_write(sym['ar_selected'],packet)
            u.mem_write(sym['ar_native'],struct.pack("<I",mode==1))
            u.mem_write(sym['dual_upper_slot'],struct.pack("<I",0x320000))
            for i,arg in enumerate((0x300000,0x20000000,123,mode)):
                u.reg_write(UC_ARM_REG_R0+i,arg)
            stop=0x023f0000
            u.reg_write(UC_ARM_REG_SP,stop-64)
            u.reg_write(UC_ARM_REG_LR,stop|1)
            u.emu_start(sym["stage_native_loader"]|1,stop,count=600000)
            assert u.reg_read(UC_ARM_REG_PC)==stop
            assert u.mem_read(vram+0x1a000,len(mapper))==mapper
            if mode==1:
                assert u.mem_read(vram+0x18800,len(packet))==(packet if count else bytes(len(packet)))
                assert not any(u.mem_read(vram+0x1b000,0x1000))
                count=0
            assert struct.unpack("<II",u.mem_read(vram+0x1af00,8))==(0x320000,count)
            assert u.mem_read(vram+0x1b000,len(ar))==(ar if count else bytes(len(ar)))
            assert u.mem_read(vram+0x1b800,len(packet))==(packet if count else bytes(len(packet)))
    print("PASS",image,"dual-map staging with zero, one and 128 code lines")
