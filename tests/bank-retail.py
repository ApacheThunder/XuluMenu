"""Replay local DS games and exercise their generated save veneers."""
import ctypes as ct
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile
import trace_banked as stock
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R9
from expected_worker import corrected

root = Path.cwd()
menu = Path(sys.argv[1]).resolve()
games = [Path(arg).resolve() for arg in sys.argv[2:]]
arm = stock.arm9(menu, stock.XMENU)
linked = runpy.run_path("tests/bank-arm9.py")["run"]
assert __debug__ and games
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(["cc","-O2","-shared","-fPIC","arm9/source/native/bank-patch.c",
                    "-o",tmp+"/patch.so"],check=True)
    lib = ct.CDLL(tmp+"/patch.so")
    os.chdir(tmp)
    Path("fat:").mkdir()
    os.symlink(menu,"fat:/xmenu.dat")
    for game in games:
        rom = bytearray(game.read_bytes())
        code = rom[12:16].decode()
        base = struct.unpack_from("<I",rom,48)[0] & ~16383
        image = bytes(rom[:16384]+rom[base:base+245760])
        def supply(h,w):
            h[:] = image[:16384]
            w[:] = image[16384:]
        for pages in (64,128):
            original = stock.new
            stock.new = lambda a: original(a,pages)
            try:
                _, result, _, writes = stock.overlay(arm,supply)
            finally:
                stock.new = original
            bank = struct.pack("<III", *stock.BANKS,pages)
            buf = ct.create_string_buffer(image)
            assert lib.bank_try_patch(buf,bank)==2
            overlay = buf.raw[:-1]
            if code in ("ADAE","APAE"):
                assert result==0
                ref=bytearray(corrected(b"".join(writes)))
                pos = struct.unpack_from("<I",rom,48)[0]+0x28c-base+16384
                start = 0x80d0
                sites = [0x8c4c,0x8c64,0x8c7c,0x8c94,0x8ca8,0x8cb0]
                entries = [0,1,1,2,4,5]
                for addr,length in [(start+0x1f4,16),(start+0x234,236),
                                    (0x8c64,4),(0x8c7c,4),(0x8c94,4)]:
                    ref[pos+addr:pos+addr+length]=overlay[pos+addr:pos+addr+length]
                assert ref==overlay
            else:
                assert result==0xffffffff and not writes
                shift, start, extra = {
                    'YC2P':(0x1e8,0xaaac,0),'CDGE':(0x1e8,0xaaac,0),
                    'CPUE':(0x2a4,0x7ba8,0),'IPKE':(0x26c,0x7b98,4),
                    'IPGE':(0x26c,0x7b98,4)
                }[code]
                pos = struct.unpack_from('<I',rom,48)[0]-base+16384+shift
                sites = [start+extra+x for x in (0x934,0x948,0x95c,0x970,0x980,0x990,0x998)]
                entries = [0,1,1,2,3,3,5]
            for site,entry in zip(sites,entries):
                op,=struct.unpack_from("<I",overlay,pos+site)
                target = start+0x234 if start!=0x80d0 and entry==2 else start+8*entry
                if start!=0x80d0 and entry==1: target=start+0x2c4
                if start==0x80d0 and entry in (1,2):
                    target=start+(0x1fc if entry==1 else 0x1f4)
                assert op>>24==0xeb and site+8+4*((op&0xffffff)-0x1000000)==target
            bad=ct.create_string_buffer(image)
            bad[pos+sites[0]] = b'\0'
            assert lib.bank_try_patch(bad,bank)!=2
            for suffix,elf in [('nds','xulumenu.elf'),('dsi','xulumenu-twl.elf')]:
                linked((root/('xulumenu.'+suffix)).read_bytes(),str(root/'arm9'/elf),
                       menu.read_bytes(),image,pages,overlay,diagnostic=True)
            cart=stock.Cart(arm,pages)
            cart.launch()
            fixture=bytearray(cart.fs[stock.SDB])
            fixture[0x200:0x2200]=overlay[0x200:0x2200]
            fixture[0x5900:0x5af4]=overlay[pos+start:pos+start+0x1f4]
            cart.fs[stock.SDB]=bytes(fixture)
            cart.attach_runtime()
            half=stock.HALF
            cart.io(half-4,8,b"BANKTEST")
            assert cart.io(half-4,8)==b"BANKTEST"
            if code in ("ADAE","APAE","YC2P","CDGE","CPUE","IPKE","IPGE"):
                # Run the same compiled command-9 body with the source,
                # descriptor and guard bytes in isolated synthetic memory.
                routine = cart.entry + 0x234
                cart.u.mem_write(routine,overlay[pos+start+0x234:pos+start+0x320])
                desc,src = 0x02180000,0x02190000
                verify_at,write_at=routine,cart.entry+0x2c4
                if start==0x80d0:
                    cart.u.mem_write(cart.entry+0x1f4,overlay[pos+start+0x1f4:pos+start+0x204])
                    cart.u.reg_write(UC_ARM_REG_R9,desc+64)
                    cart.u.mem_write(desc+64,struct.pack("<I",desc))
                    verify_at,write_at=cart.entry+0x1f4,cart.entry+0x1fc
                for off,count in [(0,17),(0x3480,256),(0x357f,1),(half-12,256),
                                  (half+0x200,514),(0x6c6f4,116)]:
                    sample = bytes((i*47+9)%256 for i in range(count))
                    cart.io(off,count,sample)
                    for index in (None,0,count-1):
                        original = bytearray(sample)
                        if index is not None: original[index] ^= 1
                        cart.u.mem_write(src,bytes(original))
                        cart.u.mem_write(desc,bytes(4)+b"test")
                        cart.u.mem_write(cart.entry+0x420,b"abcd")
                        stock.run(cart.u,verify_at,off,src,count,0 if start==0x80d0 else desc)
                        assert cart.u.mem_read(desc,8)==struct.pack("<I",int(index is not None))+b"test"
                        assert cart.u.mem_read(cart.entry+0x420,4)==b"abcd"
                        assert cart.io(off,count)==sample
                # Inject errors immediately after each write, before readback.
                # A permanent failure must leave the SDK error word set.
                for failures in (0,1,2,3):
                    seen=[]
                    def flip(cpu,addr,size,unused):
                        if len(seen)<failures: cart.sram[0x3580] ^= 1
                        seen.append(addr)
                    hook=cart.u.hook_add(UC_HOOK_CODE,flip,begin=routine,end=routine)
                    cart.u.mem_write(src,bytes(range(256)))
                    cart.u.mem_write(desc,bytes(4)+b"test")
                    stock.run(cart.u,write_at,0x3580,src,256,0 if start==0x80d0 else desc)
                    cart.u.hook_del(hook)
                    assert len(seen)==min(3,1+failures)
                    assert cart.u.mem_read(desc,8)==struct.pack("<I",int(failures==3))+b"test"
                    assert (cart.io(0x3580,256)==bytes(range(256)))==(failures<3)
                print(code,"verify mismatch and 1/2/3 attempts passed")
                for count in (() if start==0x80d0 else (4096,65536)):
                    at=half
                    cart.io(at-1,2,b"AB")
                    cart.io(at+count-1,2,b"CD")
                    stock.run(cart.u,cart.entry+24,at,count)
                    assert cart.io(at-1,2)==b"A\xff" and cart.io(at+count-1,2)==b"\xffD"
            print(code,pages,"pages, both linked patchers, calls and save veneers passed",flush=True)
        rom[:16384]=overlay[:16384]
        rom[base:base+245760]=overlay[16384:]
        test=Path(tmp)/"mapped.nds"
        test.write_bytes(rom)
        subprocess.run([sys.executable,"tests/native-retail-boot.py","bootloader/load.elf",
                        "data/load.bin",str(test)],cwd=root,check=True)
