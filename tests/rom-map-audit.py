import runpy
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

audit = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/rom-map-audit.py'))['audit']
with TemporaryDirectory() as tmp:
    path = Path(tmp)/'demo.nds'
    for size, used, over in [(1<<28,1<<28,0), (1<<29,1<<28,0),
                             (1<<29,(1<<28)+1,1), (1<<29,1<<29,16384)]:
        h=bytearray(0x220)
        h[12:16]=b'TEST'
        h[18]=2
        h[20]=12
        struct.pack_into('<I',h,0x80,0x4000)
        struct.pack_into('<I',h,0x210,used)
        with path.open('wb') as f:
            f.write(h)
            f.truncate(size)
        result=audit(path)
        assert result['excess_entries']==over and not result['missing_bytes']
    path.write_bytes(h)
    assert audit(path)['missing_bytes']==(1<<29)-len(h)
    h[20]=11
    path.write_bytes(h)
    try:
        audit(path)
    except ValueError:
        pass
    else:
        raise AssertionError('inconsistent capacity')
print('PASS B7 capacity boundary, over-limit image and truncated declared data')
fit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/rom-map-audit.py'))['fit_copy']
with TemporaryDirectory() as tmp:
    source=Path(tmp)/'game.nds'
    out=Path(tmp)/'fit.nds'
    h=bytearray(0x4000)
    h[20]=12
    struct.pack_into('<I',h,0x80,len(h))
    data=h+b'asset'+b'\xff'*(65536-5)
    source.write_bytes(data)
    assert fit(source,out)==32768 and out.read_bytes()==data[:32768]
    assert source.read_bytes()==data
    try: fit(source,out)
    except FileExistsError: pass
    else: raise AssertionError('overwrote existing file')
    for field,x in [(0x80,(1<<28)+1),(0x96,848),(18,2)]:
        bad=h.copy()
        struct.pack_into('<I',bad,field,x)
        source.write_bytes(bad+bytes(32768))
        try: fit(source,Path(tmp)/'rejected')
        except ValueError: pass
        else: raise AssertionError('unsafe fit')
        assert not (Path(tmp)/'rejected').exists()
print('PASS verified fit, preservation of extra data, collision and unsafe input refusal')

usage=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/rom-map-audit.py'))['allocation_usage']
with TemporaryDirectory() as tmp:
    source=Path(tmp)/'ranges.nds'
    header=bytearray(0x220)
    limit=1<<28
    for ranges,expected in [
        ([(limit,limit+5),(0x4000,0x8000),(0x5000,0x8100),(0,0)],(0x4105,1)),
        ([(0x4000,limit),(limit,limit+0x4001)],(limit+1,1)),
        ([(0x4000,limit+1),(0x4000,limit+1)],(limit+1-0x4000,2)),
        ([(0x4001,0x4000)],None), ([(0x4000,limit+0x8001)],None)]:
        struct.pack_into('<II',header,0x48,len(header),8*len(ranges))
        with source.open('wb') as f:
            f.write(header)
            for pair in ranges: f.write(struct.pack('<II',*pair))
            f.truncate(limit+0x8000)
        try: actual=usage(source)
        except ValueError: assert expected is None
        else: assert actual==expected
print('PASS NitroFS overlap, duplicate, boundary and invalid extents')
