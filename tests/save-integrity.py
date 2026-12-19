"""Exercise real banked writeback with synthetic records and disposable host files.
Optional arguments: original XMenu, ADAE ROM, SNAP002 folder and prior Diamond export.
"""
from binascii import crc_hqx
import ctypes as ct
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / 'arm9/source'
args = [Path(v).resolve() for v in sys.argv[1:]]
assert __debug__ and len(args) in (0, 4)
half = 0x40000
empty = b'\xff' * half
blank = empty * 2


def block(kind, seq, trainer=1, tag=1, generation=1):
    size = (0xc100, 0x121e0)[kind]
    data = bytearray(size)
    data[0x74] = trainer
    data[0x89] = 15  # Saves can occur at the same displayed play time.
    data[0x100] = tag
    struct.pack_into('<IIIIHH', data, size-20, generation, seq, size, 0x20060623, kind,
                     crc_hqx(data[:-20], 0xffff))
    return bytes(data)


def part(seq, boxes=0, **kw):
    return (block(0, seq, **kw) + (block(1, boxes) if boxes else b'')).ljust(half, b'\xff')


def flip(data, pos):
    out = bytearray(data)
    out[pos] ^= 1
    return bytes(out)


def city(tag, mask):
    data = bytearray(half*2)
    data[:8] = b'SimCity\0'
    data[16] = mask
    for start, end in [(8, 0x3480), (0x3480, 0x37df4), (0x37df4, 0x6c768)]:
        data[start+18] = tag
        struct.pack_into('<Q', data, start, sum(data[start+8:end]))
    return bytes(data)


with tempfile.TemporaryDirectory() as work:
    os.chdir(work)
    Path('route.c').write_text('''
#include "native/save-files.h"
unsigned route(const char *path) {
    struct xulu_sram_bus bus={0};
    unsigned mask=0;
    return xulu_stage_launch_save(path,&bus,4,false,&mask)==XULU_STAGE_READY && mask;
}
''')
    subprocess.run(['cc','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror','-I',src,
                    root/'tests/bank-fixture.c','route.c',
                    *[src/'native'/(name+'.c') for name in ('save-files','save-transport',
                      'save-session','save-record','bank-patch')],'-o','guard.so'],check=True)
    lib = ct.CDLL('./guard.so')
    lib.xulu_bank_record.restype = ct.c_size_t
    lib.set_half.argtypes = [ct.c_uint, ct.c_char_p]
    lib.stage.argtypes = [ct.c_char_p]
    folder = Path('fat:/dsystem')
    folder.mkdir(parents=True)
    (folder/'savetype.sdb').write_bytes(struct.pack('<4I',0xfeefab01,0x480000,0xfeefab02,0x500000))
    journal = folder/'lastsave.sdb'
    overlay = folder/'system.sdb'
    save = Path('fat:/Games/Renamed.SAV')
    save.parent.mkdir()
    rom = save.with_suffix('.NDS')
    backup = Path(str(save)+'.xulu-4m-bak')
    buf = ct.create_string_buffer(780)
    length = lib.xulu_bank_record(b'/Games/Renamed.SAV',buf)
    pending = buf.raw[:length]
    assert length == 12 + 3 * len(b'/Games/Renamed.SAV\0')

    def check(code, disk, candidate, allowed, prior=blank):
        rom.write_bytes(bytes(12)+code)
        journal.write_bytes(pending)
        save.write_bytes(disk)
        backup.write_bytes(prior)
        lib.set_half(0,candidate[:half])
        lib.set_half(1,candidate[half:])
        assert bool(lib.stage(empty)) == allowed
        assert save.read_bytes() == (candidate if allowed else disk)
        assert backup.read_bytes() == (disk if allowed and candidate!=disk else prior)
        if allowed:
            assert not journal.exists()
        else:
            assert journal.read_bytes() == pending
            assert not list(save.parent.glob('*.xulu-new'))

    for pages in (64,128):
        lib.initialize(pages)
        dp = b'ADAE'
        old = empty+part(1,1)
        new = part(2)+part(1,1)
        latest = part(2)+part(3,2)
        check(dp,blank,blank,True)
        check(dp,blank,old,True)
        check(dp,old,new,True)
        check(dp,new,latest,True)
        check(dp,latest,latest,True)
        check(dp,latest,blank,False)
        check(dp,latest,new,False)
        check(dp,latest,part(4)+part(3,1),False) # older boxes
        check(dp,latest,part(4,2,trainer=2)+part(3,2),False)
        check(dp,latest,part(2)+part(3,2,tag=8),False)
        check(dp,new,part(2)+part(3),False)
        check(dp,old,part(2,generation=2)+part(1,1),False)
        for offset in (0,0xc100-2,half+0x44,half+0xc100+8,half+0x1e2e0-2):
            check(dp,old,flip(new,offset),False)
        check(dp,flip(new,10),latest,False,old)
        sc = b'YC2P'
        a,b = city(1,3),city(2,7)
        check(sc,blank,blank,True)
        check(sc,blank,a,True)
        check(sc,a,b,True)
        check(sc,b,a,False,a)
        check(sc,b,blank,False)
        for offset in (0,8,0x3480,0x3580,0x37df4,half,0x6c767):
            check(sc,a,flip(b,offset),False)
        check(sc,blank,flip(a,half),True) # inactive second slot
        check(b'ZZZZ',a,flip(b,8),True)
        print('PASS title-specific writeback and rollback guards, pages',pages,flush=True)
    if args:
        stock, game, snap, early = args
        Path('fat:/xmenu.dat').symlink_to(stock)
        rom.unlink()
        rom.symlink_to(game)
        first = early.read_bytes()
        before = (snap/'SAVE00.BIN').read_bytes()
        after = (snap/'EXPORT.SAV').read_bytes()
        for pages in (64,128):
            for active in (0,1):
                lib.initialize(pages)
                overlay.unlink(missing_ok=True)
                journal.unlink(missing_ok=True)
                save.write_bytes(flip(before,0x74))
                assert not lib.route(bytes(rom)) and not lib.changes() and not journal.exists()
                save.write_bytes(before)
                backup.write_bytes(first)
                assert lib.route(bytes(rom))
                def finish(data):
                    lib.set_half(0,None if active==0 else data[:half])
                    lib.set_half(1,None if active==1 else data[half:])
                    return lib.stage(data[active*half:(active+1)*half])
                for bad in (first,flip(after,half+0x100),flip(after,half+0xc100)):
                    assert not finish(bad)
                    assert journal.read_bytes()==pending and save.read_bytes()==before
                    assert backup.read_bytes()==first
                assert finish(after) and save.read_bytes()==after
                assert backup.read_bytes()==before and not journal.exists()
                assert lib.route(bytes(rom))
                out=ct.create_string_buffer(half*2)
                lib.fetch(out)
                assert out.raw==after
                print('PASS Diamond restore, failed writeback, retry, reload',pages,active,flush=True)
