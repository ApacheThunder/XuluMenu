"""Verify initial banked DSi launch with paired local copies in a temporary FAT tree."""
import ctypes as C
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
stock,rom,ds,dsi = (Path(p).resolve() for p in sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    src=root/'arm9/source'
    subprocess.run(['cc','-shared','-fPIC','-O2','-DXULU_IRAI_PREVIEW','-DXULU_IRAI_WRITE','-I',src,
                    root/'tests/bank-fixture.c',*[src/'native'/(a+'.c') for a in
                    ('save-files','save-transport','save-session','save-record','bank-patch')],'-o','fixture.so'],check=True)
    lib=C.CDLL('./fixture.so')
    for pages in (64,128):
        path=Path(tmp)/str(pages)
        path.mkdir()
        os.chdir(path)
        Path('fat:').symlink_to('.')
        Path('dsystem').mkdir()
        Path('xmenu.dat').symlink_to(stock)
        Path('Local.nds').symlink_to(rom)
        Path('dsystem/savetype.sdb').write_bytes(struct.pack('<4I',0xfeefab01,0x480000,0xfeefab02,0x500000))
        overlay=Path('dsystem/system.sdb')
        image=C.create_string_buffer(262144)
        active=C.c_int()
        lib.initialize(pages)
        def prepare():
            return lib.irai_preview_storage(b'Local.nds',None,image,C.byref(active))
        def restore():
            return lib.irai_restore_banks(image,b'Local.nds')
        assert not prepare()
        Path('Local.SAV').write_bytes(ds.read_bytes())
        Path('Local.dsi.SAV').write_bytes(dsi.read_bytes())
        assert prepare() and active.value==-2
        lib.set_half(1,b'A'*262144)
        assert not restore() and not prepare()
        lib.initialize(pages)
        lib.set_half(0,None)
        assert not prepare()
        lib.initialize(pages)
        lib.corrupt()
        assert not prepare()
        lib.initialize(pages)
        assert prepare()
        Path('Local.SAV').write_bytes(b'bad')
        assert not restore()
        assert not lib.changes() and not overlay.exists()
        Path('Local.SAV').write_bytes(ds.read_bytes())
        assert prepare() and restore() and overlay.read_bytes()==image.raw
        out=C.create_string_buffer(524288)
        lib.fetch(out)
        assert out.raw==dsi.read_bytes()
        assert Path('Local.SAV').read_bytes()==ds.read_bytes()
        print('PASS fresh native, missing save, nonblank, SRAM owner, bad ECC, bad DS file and restore',pages)
    os.chdir(tmp)
