"""Offline audit of save selection. Optional inputs are three ROMs and captured databases."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'tools'))
from nand_save_audit import inspect, MIB

def fixture(code, unit, block):
    data = bytearray(0x160)
    data[12:16] = code
    data[18] = unit
    data[20] = {b'UORJ':8, b'AXBJ':9}.get(code,10)
    data[0x96:0x98] = block.to_bytes(2,'little')
    return bytes(data)

for code, unit, block, mib in [(b'UORP',0,848,16), (b'UXBP',0,912,8), (b'USKV',3,116,64), (b'UORE',0,848,16), (b'UORJ',0,80,16), (b'AXBJ',0,400,8)]:
    assert inspect(fixture(code,unit,block))[0] == mib*MIB
    for invalid in (0,1,block+1,65535):
        assert inspect(fixture(code,unit,invalid))[0] is None
assert inspect(fixture(b'ZZZZ',0,848))[0] is None
assert inspect(fixture(b'AZWP',0,0))[0] is None
try:
    inspect(bytes(0x96))
except ValueError:
    pass
else:
    raise AssertionError('short input accepted')
print('PASS region bounds, unknown codes, short input and DS/DSi units')

if len(sys.argv)>1:
    paths = [Path(name).resolve() for name in sys.argv[1:]]
    assert len(paths)>=4
    for path, code, size in zip(paths[:3], (b'UORP',b'UXBP',b'AZWP'), (16*MIB,8*MIB,None)):
        with path.open('rb') as f:
            data=f.read(0x160)
        assert data[12:16]==code and inspect(data)[0]==size
    with tempfile.TemporaryDirectory() as tmp:
        lib=Path(tmp)/'selector.so'
        subprocess.run(['cc','-shared','-fPIC','-O2',str(root/'arm9/source/native/save-type.c'),'-o',lib],check=True)
        selector=ctypes.CDLL(str(lib)).xulu_launch_selector
        selector.argtypes=[ctypes.c_char_p,ctypes.c_char_p]
        selector.restype=ctypes.c_uint
        old=Path.cwd()
        os.chdir(tmp)
        try:
            db=Path('fat:/dsystem/savetype.sdb')
            db.parent.mkdir(parents=True)
            for source in [None,*paths[3:]]:
                if source:
                    db.write_bytes(source.read_bytes())
                for code in (b'UORP',b'UXBP'):
                    assert selector(b'test.nds',code)==2
                    Path('test.4MB').touch()
                    assert selector(b'test.nds',code)==4
                    Path('test.4MB').unlink()
            print('PASS local headers and current selector behavior with defaults and',len(paths)-3,'cart captures')
        finally:
            os.chdir(old)
