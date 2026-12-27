"""Exercise the regular DS-mode overlay on a local matching SDK5 ROM, in RAM."""
from pathlib import Path
from struct import pack
import ctypes as ct
import os, runpy, subprocess, sys, tempfile
from unicorn import UC_HOOK_MEM_READ
import trace_banked as stock

root = Path(__file__).resolve().parents[1]
sdk5 = runpy.run_path(str(root/'tests/sdk5-direct.py'))
sdk = sdk5['sdk']
menu, path, build = [Path(p).resolve() for p in sys.argv[1:4]]
traces = Path(sys.argv[4]).resolve() if len(sys.argv)>4 else None
stock_arm = stock.arm9(menu, stock.XMENU)
assert __debug__
with path.open('rb') as f:
    header = f.read(16384)
    offset=int.from_bytes(header[48:52],'little')
    start_arm=16384+offset%16384
    wram=start_arm+0x644
    f.seek(offset & ~16383)
    image = header + f.read(245760)


def runtime(cart,overlay):
    u = cart.u
    u.mem_map(0x037f8000,0x18000)
    u.mem_map(0x04100000,0x1000)
    u.mem_write(0x02380000,overlay[start_arm:start_arm+0x28f84])
    u.mem_map(0x02fe0000,0x20000)
    u.reg_write(stock.UC_ARM_REG_SP,0x0380f000)
    u.emu_start(0x02380278,0x023802e4,count=2000000)
    assert u.reg_read(stock.UC_ARM_REG_PC)==0x023802e4
    assert u.mem_read(sdk['WRAM'],0x11414)==overlay[wram:wram+0x11414]
    stock.word(u,0x0380b7c0,sdk['DESC'])
    game=sdk5['Direct'].__new__(sdk5['Direct'])
    game.cpu=u
    game.run.__globals__['FLAG']=0x027ffe7c
    game.run.__globals__['HEAP']=0x027fce00-32
    game.heap_header=bytes(u.mem_read(stock.RUNTIME-32,32))
    game.store=bytearray(cart.saved)
    game.transaction=game.enabled=False
    game.attach_services()
    game.initialize()
    cart.hook_runtime()
    reads=[]
    def fifo(cpu,access,addr,size,value,ctx):
        if addr==0x040001a4:
            stock.word(cpu,addr,0 if reads and len(reads)%128==0 and pending[0] else 0x80800000)
            pending[0]=False
        else:
            assert cpu.mem_read(0x040001a8,1)==b'\xb7'
            at=int.from_bytes(cpu.mem_read(0x040001a9,4),'big')+4*(len(reads)%128)
            reads.append(at)
            cpu.mem_write(addr,overlay[at:at+4])
            pending[0]=True
    pending=[False]
    hooks=[u.hook_add(UC_HOOK_MEM_READ,fifo,begin=a,end=a) for a in (0x040001a4,0x04100010)]
    assert stock.run(u,sdk5['BASE']+0x6d)==stock.RUNTIME
    assert reads==list(range(512,8704,4))
    assert u.mem_read(stock.RUNTIME,8192)==overlay[512:8704]
    assert stock.word(u,0x027ffe7c)==0x55aa9988
    for hook in hooks:u.hook_del(hook)
    stock.word(u,0x04100010,0x80808080)
    return game


with tempfile.TemporaryDirectory() as td:
    work=Path(td)
    os.chdir(work)
    Path('fat:/DSYSTEM').mkdir(parents=True)
    Path('fat:/DSYSTEM/XMENU.BAK').symlink_to(menu)
    subprocess.run(['cc','-O2','-shared','-fPIC','-DXULU_MENU',root/'arm9/source/native/bank-patch.c','-o','patch.so'],check=True)
    lib=ct.CDLL('./patch.so')
    adapter,_=sdk5['assemble'](work)
    linked=runpy.run_path(str(root/'tests/bank-arm9.py'))['run']
    for pages in (64,128):
        pair=pack('<III',*stock.BANKS,pages)
        for at in (18,start_arm+0x5d4,wram+0xf4dc,start_arm+0x28f83):
            bad=ct.create_string_buffer(image)
            # Unit 3 is supported by the shared adapter. Clear the
            # enhanced bit to exercise the legacy path for this image.
            bad[at]=bytes([0 if at==18 else image[at]^1])
            assert lib.bank_try_patch(bad,pair)!=2,hex(at)
        variant=bytearray(image)
        variant[12:16]=b"TEST"
        variant[30]=7
        assert lib.bank_try_patch(ct.create_string_buffer(bytes(variant)),pair)==2
        buf=ct.create_string_buffer(image)
        assert lib.bank_try_patch(buf,pair)==2
        overlay=buf.raw[:-1]
        start=wram+0xee40
        assert overlay[start+0x1f4:start+0x320]==adapter
        assert overlay[start+0x320:start+0x434]==image[start+0x320:start+0x434]
        reference=bytearray(overlay)
        reference[0xbf0:0xbf2]=bytes.fromhex('231c')
        reference[0xc3e:0xc40]=bytes.fromhex('00d8')
        linked((build/'xulumenu.dsi').read_bytes(),build/'arm9/xulumenu-twl.elf',menu.read_bytes(),image,pages,bytes(reference))
        cart=stock.Cart(stock_arm,pages)
        cart.launch()
        cart.fs[stock.SDB]=overlay
        game=runtime(cart,overlay)
        for pos,n in [(0,1),(stock.HALF-12,514),(stock.HALF,256),(2*stock.HALF-513,513)]:
            b=bytes((i+11)%256 for i in range(n))
            game.run(7,pos,n,b)
            game.store[pos:pos+n]=b
            game.run(6,pos,n)
            game.run(9,pos,n,b)
            game.run(9,pos,n,b[:-1]+bytes([b[-1]^1]),1)
        cart.writeback()
        assert cart.fs['/test.SAV']==game.store
        if traces:
            from zlib import crc32
            prior=bytes([255])*524288
            for trace,save,count in [('newgame','newgame',1266),('repeat','repeat',58),('final64','repeat',0)]:
                final=(traces/(save+'.bin.sav')).read_bytes()
                setup=(traces/'isolated.bin.sav').read_bytes()
                cart=stock.Cart(stock_arm,pages)
                cart.saved=cart.fs['/test.SAV']=prior
                cart.launch()
                cart.fs[stock.SDB]=overlay
                game=runtime(cart,overlay)
                writes=0
                for row in (traces/(trace+'.trace')).read_text().splitlines():
                    if not row.startswith('IO '):continue
                    cmd,pos,n,digest=[int(x,16) for x in row.split()[1:]]
                    assert cmd in (6,7,9)
                    goal=setup if trace=='newgame' and writes<1156 else final
                    b=bytes((goal if cmd==7 else game.store)[pos:pos+n])
                    assert crc32(b)==digest
                    game.run(cmd,pos,n,None if cmd==6 else b)
                    if cmd==7:
                        game.store[pos:pos+n]=b
                        writes+=1
                assert writes==count and game.store==final
                cart.writeback()
                prior=cart.fs['/test.SAV']
                assert prior==final
                print('PASS trace',trace,pages,writes,flush=True)
        print(header[12:16], 'PASS SDK5 DS overlay, dispatch, bank switch and writeback',pages)
