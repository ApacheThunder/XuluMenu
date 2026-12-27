"""Run the DS VDEE dispatcher and N-Card worker in disposable virtual banks."""
import ctypes as ct
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from struct import pack,unpack_from
import trace_banked as stock
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR

root=Path(__file__).resolve().parents[1]
thumb=runpy.run_path(str(root/'tests/sdk5-thumb-io.py'))
WRAM,DESC,BUF=(thumb[k] for k in ('WRAM','DESC','BUF'))
model=runpy.run_path(str(root/'tests/sdk5-bank-model.py'))
half=stock.HALF


def service(u,pc,size,ctx):
    u.reg_write(UC_ARM_REG_R0,0)
    u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))


def reject(*args):
    raise AssertionError('Unexpected direct SPI data access')


def trial(arm,overlay,w,lib,pages,active):
    cart=stock.Cart(arm,pages)
    cart.launch()
    fixture=bytearray(cart.fs[stock.SDB])
    fixture[0x200:0x2200]=overlay[0x200:0x2200]
    fixture[0x5900:0x5af4]=w[0xbd48:0xbd48+0x1f4]
    cart.fs[stock.SDB]=bytes(fixture)
    cart.attach_runtime()
    u=cart.u
    u.mem_write(WRAM,w)
    u.ctl_flush_tb()
    expected=commands(cart,w,active)
    model['check_xulu'](lib,cart,expected,pages,active)
    cart.writeback()
    assert cart.fs['/test.SAV']==expected
    print('PASS VDEE DS writeback',pages,'pages, final bank',active,flush=True)


def commands(cart,w,active):
    u=cart.u
    ptr=unpack_from('<I',w,0xc254)[0]
    u.mem_write(ptr,pack('<I',DESC))
    for at in (0xc260,0xc26c,0x4464,0x4478):
        u.hook_add(UC_HOOK_CODE,service,begin=WRAM+at,end=WRAM+at)
    u.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,reject,begin=thumb['DATA'],end=thumb['DATA'])
    expected=bytearray(2*half)
    def run(cmd,pos,n,data=None,status=0):
        src,dst=(pos,BUF) if cmd==6 else (BUF,pos)
        desc=bytearray(96)
        for at,v in [(12,src),(16,dst),(20,n),(24,2*half),(28,65536),
                     (32,4096),(36,256),(40,3),(88,1<<cmd)]:
            desc[at:at+4]=pack('<I',v)
        u.mem_write(DESC,bytes(desc))
        u.mem_write(ptr+0x4e8,pack('<I',cmd))
        raw=data if data is not None else bytes(n) if cmd==6 else b''
        u.mem_write(BUF-4,b'left'+raw+b'next')
        stock.run(u,WRAM+0xc159)
        assert stock.word(u,DESC)==status,(cmd,pos,n,stock.word(u,DESC))
        if cmd==6: raw=expected[pos:pos+n]
        assert u.mem_read(BUF-4,len(raw)+8)==b'left'+raw+b'next',(cmd,pos,n)
    run(12,0,0)
    expected[:]=b'\xff'*(2*half)
    for cmd,n in ((11,65536),(15,4096)):
        run(cmd,half+1,n,status=2)
        run(cmd,half,n-1,status=2)
        run(cmd,half-n,n*2)
    for cmd,pos,n in [(7,0,1),(8,half-1,21),(7,half-12,514),(8,2*half-513,513),
                      (8,active*half+255,258)]:
        data=bytes((i*47+cmd)%256 for i in range(n))
        run(cmd,pos,n,data)
        expected[pos:pos+n]=data
        run(6,pos,n)
        run(9,pos,n,data)
        for k in {0,n//2,n-1}:
            bad=bytearray(data)
            bad[k]^=1
            run(9,pos,n,bytes(bad),1)
    # Corrupt the just-written bytes before each readback. A permanent
    # mismatch must set the command error after exactly three attempts.
    verify=WRAM+0xbd48+0x248
    pos=active*half+0x3580
    for failures in (1,2,3,0):
        seen=[]
        def corrupt(cpu,addr,size,ctx):
            if len(seen)<failures:
                cart.sram[0x3580]^=1
            seen.append(addr)
        hook=u.hook_add(UC_HOOK_CODE,corrupt,begin=verify,end=verify)
        data=bytes(range(41))
        run(8,pos,len(data),data,int(failures==3))
        u.hook_del(hook)
        assert len(seen)==min(3,failures+1)
        assert (cart.sram[0x3580]==data[0])==(failures<3)
    expected[pos:pos+len(data)]=data
    assert u.mem_read(WRAM+0xbfe8,0x170)==w[0xbfe8:0xc158]
    assert cart.sram==expected[active*half:(active+1)*half]
    return expected


if __name__=='__main__':
    assert __debug__
    menu,game=map(lambda p:Path(p).resolve(),sys.argv[1:])
    arm=stock.arm9(menu,stock.XMENU)
    linked=runpy.run_path(str(root/'tests/bank-arm9.py'))['run']
    with game.open('rb') as f:
        h=f.read(16384)
        assert h[12:16]==b'VDEE'
        off=unpack_from('<I',h,48)[0]
        f.seek(off&~16383)
        image=h+f.read(245760)
    pos=16384+(off&16383)+0x644
    with tempfile.TemporaryDirectory() as tmp:
        lib=model['library'](tmp)
        os.chdir(tmp)
        Path('fat:').mkdir()
        os.symlink(menu,'fat:/xmenu.dat')
        for pages in (64,128):
            pair=pack('<III',*stock.BANKS,pages)
            buf=ct.create_string_buffer(image)
            assert lib.bank_try_patch(buf,pair)==2
            overlay=buf.raw[:-1]
            for name in ('xmenu.dat','xulumenu.dsi'):
                linked((root/name).read_bytes(),root/'arm9/xulumenu-twl.elf',menu.read_bytes(),
                       image,pages,overlay,precorrected=True)
            w=overlay[pos:pos+0xd9d4]
            for where in (18,30,150,350,pos+0xc1d4,pos+0xbd48):
                bad=bytearray(image)
                bad[where]^=1
                assert lib.bank_try_patch(ct.create_string_buffer(bytes(bad)),pair)==0
            for active in (0,1): trial(arm,overlay,w,lib,pages,active)
