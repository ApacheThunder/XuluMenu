"""Run in-memory writeback against a local YC2P image and two save snapshots."""
from pathlib import Path
import ctypes as ct
import sys, tempfile, struct, subprocess, os
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
from pair_audit import city, owner
menu, game, old_file, new_file = map(lambda f:Path(f).resolve(),sys.argv[1:])
before,after=old_file.read_bytes(),new_file.read_bytes()
half=262144
assert __debug__ and len(before)==len(after)==2*half and before!=after
for snapshot in (before,after):
    assert city(snapshot)['profile']=='match'
assert city(after)['freeplay1']=='match'
src=root/'arm9/source'
with tempfile.TemporaryDirectory() as t:
    os.chdir(t)
    subprocess.run(['cc','-shared','-fPIC','-O2','-I',src,root/'tests/bank-fixture.c',
        *[src/'native'/(s+'.c') for s in ('save-files','save-transport','save-session','save-record','bank-patch')],
        '-o','./test.so'],check=True)
    lib=ct.CDLL('./test.so')
    folder=Path('fat:/dsystem')
    folder.mkdir(parents=True)
    (folder/'savetype.sdb').write_bytes(struct.pack('<4I',0xfeefab01,0x480000,0xfeefab02,0x500000))
    Path('fat:/xmenu.dat').symlink_to(menu)
    sav=Path('fat:/BANKTEST/BYC2P.SAV')
    sav.parent.mkdir()
    sav.with_suffix('.NDS').symlink_to(game)
    journal=folder/'lastsave.sdb'
    backup=Path(str(sav)+'.xulu-4m-bak')
    for pages in (64,128):
        for active in (0,1):
            if after[active*half:(active+1)*half]==bytes([255])*half:continue
            lib.initialize(pages)
            (folder/'system.sdb').unlink(missing_ok=True)
            backup.unlink(missing_ok=True)
            sav.write_bytes(before)
            assert lib.stage_city()
            pending=journal.read_bytes()
            assert owner(pending)=='BYC2P.SAV'
            def commit(data):
                for i in (0,1):
                    lib.set_half(i,None if i==active else data[i*half:(i+1)*half])
                return lib.stage(data[active*half:(active+1)*half])
            for off in [8,0x3580]+([0x40000] if after[16]&4 else []):
                bad=bytearray(after)
                bad[off]^=1
                assert not commit(bytes(bad))
                assert sav.read_bytes()==before and journal.read_bytes()==pending and not backup.exists()
            assert commit(after)
            assert sav.read_bytes()==after and backup.read_bytes()==before and not journal.exists()
            sav.write_bytes(bytes(bad))
            writes=lib.changes()
            assert not lib.stage_city() and lib.changes()==writes and not journal.exists()
            sav.write_bytes(after)
            assert lib.stage_city()
            out=ct.create_string_buffer(2*half)
            lib.fetch(out)
            assert out.raw==after and lib.stage(bytes(half))
            print('PASS preservation, publish, restore',pages,active)
