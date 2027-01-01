"""Replay three successive local Black or White saves on disposable banks.

Run with GAME.nds BEFORE.sav AFTER_DSI.sav AFTER_DS.sav from one trainer.
All inputs are read-only. No ROM launch or cartridge access is required.
"""
import ctypes as C
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile

if not __debug__ or len(sys.argv)!=5:
    raise SystemExit(__doc__)
root=Path(__file__).resolve().parents[1]
game=Path(sys.argv[1]).resolve()
first,second,third=(Path(p).read_bytes() for p in sys.argv[2:])
half=262144
assert all(len(x)==2*half for x in (first,second,third))
with game.open('rb') as rom:
    header=rom.read(16384)
    code=header[12:16]
    assert code in (b'IRBO',b'IRAO',b'IRAI',b'IRAF')
    offset=int.from_bytes(header[48:52],'little') & ~16383
    rom.seek(offset)
    arm=rom.read(15*16384)
    assert len(arm)==15*16384

with tempfile.TemporaryDirectory() as work:
    os.chdir(work)
    Path('fixture.c').write_text('''#include "bank-fixture.c"
#include "native/irai-preview.h"
int preview_live(unsigned char *image, int *owner) {
    struct xulu_sram_bus bus={NULL,transfer,NULL};
    return irai_preview_storage("test.nds",&bus,image,owner);
}
void separated(void) { address[0]=0x4c0000; address[1]=0x540000; }
''')
    src=root/'arm9/source'
    subprocess.run(['cc','-Werror=implicit-function-declaration','-shared','-fPIC','-O2','-DXULU_IRAI_PREVIEW','-DXULU_IRAI_WRITE',
                    '-I',src,'-I',root/'tests','fixture.c',*[src/'native'/(a+'.c') for a in
                    ('save-files','save-transport','save-session','save-record','bank-patch')],
                    '-o','fixture.so'],check=True)
    lib=C.CDLL('./fixture.so')
    lib.separated()
    os.symlink('.','fat:')
    with open('test.nds','wb') as f:
        f.write(header)
        f.seek(offset)
        f.write(arm)
        f.truncate(game.stat().st_size)
    os.symlink('test.nds','test.NDS')
    Path('dsystem').mkdir()
    Path('dsystem/savetype.sdb').write_bytes(struct.pack('<4I',0xfeefab01,0x4c0000,0xfeefab02,0x540000))
    journal=Path('dsystem/lastsave.sdb')
    disk=Path('test.SAV')
    previous=Path('test.SAV.xulu-4m-bak')
    image=C.create_string_buffer(half)
    def native():
        lib.xulu_set_shared_save(True)
        owner=C.c_int()
        assert lib.preview_live(image,C.byref(owner))
        if owner.value < -1:
            assert lib.irai_restore_banks(image,b'test.nds')
        assert lib.irai_trial_begin(b'fat:/',b'test.nds',code)
        assert journal.read_bytes().endswith(b'TWL'+code)
    def finish(data,active):
        lib.set_half(active,None)
        lib.set_half(1-active,data[(1-active)*half:][:half])
        lib.xulu_set_shared_save(False)
        return lib.stage(data[active*half:][:half])
    for pages in (64,128):
        for active in (0,1):
            lib.initialize(pages)
            disk.write_bytes(first)
            native()
            owner=journal.read_bytes()
            for bad in (owner[:-4]+b'XXXX',owner[:-1],owner+b'X'):
                journal.write_bytes(bad)
                assert not finish(second,active)
                assert journal.read_bytes()==bad and disk.read_bytes()==first and not previous.exists()
            journal.write_bytes(owner)
            assert finish(second,active) and not journal.exists()
            assert disk.read_bytes()==second and previous.read_bytes()==first
            assert lib.stage(None)
            assert finish(third,1-active) and not journal.exists()
            assert disk.read_bytes()==third and previous.read_bytes()==second
            native()
            assert not finish(second,active)
            assert disk.read_bytes()==third and previous.read_bytes()==second and journal.exists()
            assert finish(third,active) and not journal.exists()
            assert not Path('test.dsi.SAV').exists()
            previous.unlink()
            Path('dsystem/system.sdb').unlink()
            print('PASS',code.decode(),pages,active,'shared save, owner mismatch, rollback and retry',flush=True)
