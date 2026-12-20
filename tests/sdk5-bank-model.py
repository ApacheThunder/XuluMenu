"""Replay observed save requests against the selector-4 worker in RAM.
This compares storage semantics only. The game does not call the worker here.
"""
from pathlib import Path
import ctypes as ct
import os
import subprocess
import tempfile
import runpy
import sys

import trace_banked as stock
from expected_worker import corrected

sdk=runpy.run_path(str(Path(__file__).with_name('sdk5-save-io.py')))
HALF=stock.HALF


def check_xulu(lib,cart,expected,pages,active):
    # Hand the simulated pending owner, inactive bank and SRAM to XuluMenu's
    # real host save code. A second boot must leave the published save alone.
    with tempfile.TemporaryDirectory() as work:
        prior=Path.cwd()
        try:
            os.chdir(work)
            root=Path("fat:")
            db=root/"dsystem"
            db.mkdir(parents=True)
            record=db/"lastsave.sdb"
            record.write_bytes(cart.fs[stock.LAST])
            (db/"savetype.sdb").write_bytes(cart.fs[stock.TYPES])
            (db/"system.sdb").write_bytes(cart.fs[stock.SDB])
            (root/"test.nds").write_bytes(cart.fs["/test.nds"])
            save=root/"test.SAV"
            save.write_bytes(cart.saved)
            lib.initialize(pages)
            lib.set_half(active,None)
            other=stock.BANKS[1-active]
            inactive=b"".join(cart.nand[other+j] for j in range(0,HALF,cart.block))
            lib.set_half(1-active,inactive)
            assert lib.stage(bytes(cart.sram))
            assert not record.exists() and save.read_bytes()==expected
            backup=root/"test.SAV.xulu-4m-bak"
            assert backup.read_bytes()==cart.saved and not lib.changes()
            assert lib.stage(bytes(cart.sram)) and save.read_bytes()==expected
            assert backup.read_bytes()==cart.saved and not lib.changes()
        finally:
            os.chdir(prior)


def trial(arm,program,pages,active,lib):
    cart=stock.Cart(arm,pages)
    cart.launch()
    cart.fs[stock.SDB]=bytes(corrected(cart.fs[stock.SDB]))
    cart.attach_runtime()
    game=sdk['Replay'](program)
    game.store[:]=cart.saved

    def write(cmd,pos,n):
        data=bytes((i*13+cmd+active)%256 for i in range(n))
        events=game.run(cmd,pos,n,data)
        for op,at,length in events:
            assert op in (2,10)
            cart.io(at,length,data[at-pos:at-pos+length])
        assert game.run(6,pos,n)==[(3,pos,n)]
        got=cart.io(pos,n)
        assert got==data
        game.run(9,pos,n,got)
        game.run(9,pos,n,got[:-1]+bytes([got[-1]^1]),expected=1)

    write(7,HALF-12,514)
    write(8,2*HALF-513,513)
    for cmd,unit in [(11,65536),(15,4096)]:
        pos=HALF-unit
        write(8,pos-1,3)
        write(7,pos+unit*2-1,3)
        for op,at,n in game.run(cmd,pos,unit*2):
            assert op in (0x20,0xd8)
            cart.io(at,n,b'\xff'*n)
        assert cart.io(pos-1,2)==game.store[pos-1:pos+1]
        assert cart.io(pos+unit*2-1,2)==game.store[pos+unit*2-1:pos+unit*2+1]
    write(8,HALF-12,514)
    write(7,active*HALF+255,258)
    assert cart.sram==game.store[active*HALF:(active+1)*HALF]
    check_xulu(lib,cart,game.store,pages,active)
    cart.writeback()
    assert cart.fs['/test.SAV']==game.store
    print('PASS full 512 KiB writeback',pages,'pages/block, final bank',active)


def library(work):
    root=Path(__file__).resolve().parents[1]
    src=root/'arm9/source'
    so=Path(work)/'save.so'
    subprocess.run(['cc','-shared','-fPIC','-O2','-I',src,root/'tests/bank-fixture.c',
                    *[src/'native'/(f+'.c') for f in ('save-files','save-transport',
                        'save-session','save-record','bank-patch')],'-o',so],check=True)
    return ct.CDLL(str(so))


if __name__=='__main__':
    assert __debug__ and len(sys.argv)==3
    arm=stock.arm9(Path(sys.argv[1]),stock.XMENU)
    code,program=sdk['image'](Path(sys.argv[2]))
    with tempfile.TemporaryDirectory() as work:
        lib=library(work)
        for geometry in (64,128):
            for bank in (0,1):
                trial(arm,program,geometry,bank,lib)
