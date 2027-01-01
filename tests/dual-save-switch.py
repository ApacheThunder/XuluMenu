"""Use local Black 2/White 2 headers and synthetic save data. No game execution."""
import ctypes as C
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
stock, rom = (Path(arg).resolve() for arg in sys.argv[1:])
with rom.open('rb') as f:
    header = f.read(4096)
    code = header[12:16]
    assert code[:3] in (b'IRE', b'IRD') and header[18] == 2
    off, _, _, length = struct.unpack_from('<4I', header, 48)
    f.seek(off)
    arm = f.read(length)
    assert len(arm) == length == 0x28f84

half = 262144
with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    src = root/'arm9/source'
    subprocess.run(['cc','-shared','-fPIC','-O2','-DXULU_IRAI_PREVIEW','-DXULU_IRAI_WRITE','-I',src,
                    root/'tests/bank-fixture.c',*[src/'native'/(a+'.c') for a in
                    ('save-files','save-transport','save-session','save-record','bank-patch')],'-o','fixture.so'],check=True)
    lib = C.CDLL('./fixture.so')
    os.symlink('.', 'fat:')
    os.symlink(stock, 'xmenu.dat')
    Path('dsystem').mkdir()
    Path('dsystem/savetype.sdb').write_bytes(struct.pack('<4I',0xfeefab01,0x480000,0xfeefab02,0x500000))
    with open('test.nds','wb') as f:
        f.write(header)
        f.seek(off)
        f.write(arm)
        f.truncate(rom.stat().st_size)
    os.symlink('test.nds','test.NDS')
    ds = Path('test.SAV')
    twl = Path('test.dsi.SAV')
    journal = Path('dsystem/lastsave.sdb')
    def start_native():
        image = C.create_string_buffer(half)
        active = C.c_int()
        assert lib.irai_preview_storage(b'test.nds',None,image,C.byref(active))
        assert lib.irai_restore_banks(image,b'test.nds')
        assert lib.irai_trial_begin(b'fat:/',b'test.nds',code)
        assert b'test.dsi.SAV' in journal.read_bytes()
    def loaded():
        scratch = C.create_string_buffer(2*half)
        lib.fetch(scratch)
        return scratch.raw
    for pages in (64,128):
        for active in (0,1):
            lib.initialize(pages)
            old = b'C'*half+b'D'*half
            new = b'E'*half+b'F'*half
            ds.write_bytes(old)
            journal.write_bytes(bytes(active*512))
            assert lib.stage(b'Z'*half) and journal.read_bytes()==bytes(active*512)
            start_native()
            assert loaded() == old
            lib.set_half(active,None)
            lib.set_half(1-active,new[(1-active)*half:][:half])
            assert lib.stage(new[active*half:][:half]) and not journal.exists()
            assert twl.read_bytes() == new and ds.read_bytes() == old
            assert Path('test.dsi.SAV.xulu-4m-bak').read_bytes() == old
            assert lib.stage(None) and loaded() == old
            assert b'test.SAV' in journal.read_bytes()
            assert lib.stage(b'Z'*half) and not journal.exists()
            assert twl.read_bytes() == new and ds.read_bytes() == old
            start_native()
            assert loaded() == new
            assert lib.stage(b'Z'*half) and not journal.exists()
            assert twl.read_bytes() == new and ds.read_bytes() == old
            twl.unlink()
            Path('dsystem/system.sdb').unlink()
            Path('test.dsi.SAV.xulu-4m-bak').unlink()
            print('PASS',code.decode(),pages,'pages, active half',active,'DSi new -> DS old -> DSi new',flush=True)
    # Shared native journals must still validate the native overlay after a
    # cold start, when the menu preference may have changed.
    for pages in (64,128):
        for active in (0,1):
            lib.initialize(pages)
            ds.unlink(missing_ok=True)
            lib.xulu_set_shared_save(True)
            first = b'a'*half + b'b'*half
            second = b'c'*half + b'd'*half
            third = b'e'*half + b'f'*half
            ds.write_bytes(first)
            assert lib.stage(None) and loaded() == first
            assert lib.stage(b'Z'*half) and not journal.exists()
            start_native_shared = C.create_string_buffer(half)
            def shared_native(expected):
                owner = C.c_int()
                lib.xulu_set_shared_save(True)
                assert lib.irai_preview_storage(b'test.nds',None,start_native_shared,C.byref(owner))
                assert lib.irai_restore_banks(start_native_shared,b'test.nds')
                assert loaded() == expected and not twl.exists()
                assert lib.irai_trial_begin(b'fat:/',b'test.nds',code)
                assert b'test.SAV' in journal.read_bytes() and journal.read_bytes().endswith(b'TWL'+code)
            shared_native(first)
            lib.set_half(active,None)
            lib.set_half(1-active,second[(1-active)*half:][:half])
            lib.xulu_set_shared_save(False)
            owned=journal.read_bytes()
            for bad in (owned[:-1],owned[:-7]+b'BAD'+code,
                        owned[:-4]+b'OTHR',owned+b'X'):
                journal.write_bytes(bad)
                assert not lib.stage(second[active*half:][:half])
                assert journal.read_bytes()==bad and ds.read_bytes()==first
            journal.write_bytes(owned)
            saved_header=header[:32]
            with open('test.nds','r+b') as f:
                f.seek(12)
                f.write(b'OTHR')
            assert not lib.stage(second[active*half:][:half])
            assert journal.exists() and ds.read_bytes()==first
            with open('test.nds','r+b') as f:
                f.write(saved_header)
            assert lib.stage(second[active*half:][:half]) and not journal.exists()
            assert ds.read_bytes()==second and Path('test.SAV.xulu-4m-bak').read_bytes()==first
            assert lib.stage(None) and loaded()==second
            lib.set_half(1-active,None)
            lib.set_half(active,third[active*half:][:half])
            assert lib.stage(third[(1-active)*half:][:half]) and not journal.exists()
            assert ds.read_bytes()==third and Path('test.SAV.xulu-4m-bak').read_bytes()==second
            shared_native(third)
            assert lib.stage(b'Z'*half) and not journal.exists()
            assert not twl.exists() and ds.read_bytes()==third
            Path('dsystem/system.sdb').unlink()
            Path('test.SAV.xulu-4m-bak').unlink()
            print('PASS',code.decode(),pages,'pages, active half',active,'shared DS -> DSi -> DS -> DSi',flush=True)
