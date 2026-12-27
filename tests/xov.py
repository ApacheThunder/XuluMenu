"""Test both sides of the XOV format without any retail data."""
import sys
from pathlib import Path
import tempfile
import subprocess
from unittest.mock import patch
import struct
import zlib
import importlib.util

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('builder',root/'tools/xov.py')
x = importlib.util.module_from_spec(spec)
spec.loader.exec_module(x)
C=x.CHUNK


def rejects(fn,*args):
    try:
        fn(*args)
    except (ValueError,OSError):
        return
    raise AssertionError('unexpected success')


with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    exe=d/'replay'
    subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-O2',root/'tests/xov.c','-lz','-o',exe],check=True)
    rom,edited,cache=(d/s for s in ('game.nds','changed.nds','game.XOV'))
    def replay(ok, cut=0):
        run=subprocess.run([exe,rom,cache,str(cut)],capture_output=True)
        assert run.returncode==(0 if ok else 1),run
        return run.stdout
    for f in rom,edited:
        with f.open('wb') as out:
            h=bytearray(512)
            h[18]=2
            for at,idx in [(32,2),(48,50),(448,90),(464,100)]:
                struct.pack_into('<I8xI',h,at,idx*C,C)
            out.write(h)
            out.truncate(512*1024*1024)
    assert not replay(True)
    def change(f,i,b):
        with f.open('r+b') as out:
            out.seek(i*C)
            out.write(bytes([b]))
    for idx in (1,2,50,64,90,100,32765,32767):
        change(edited,idx,1)
        rejects(x.build,rom,edited,cache)
        change(edited,idx,0)
    for idx in (3,16383,16384,16385,32764):
        change(edited,idx,11)
    with patch.object(x.os,'fsync',side_effect=OSError('power cut')):
        rejects(x.build,rom,edited,cache)
    assert not cache.exists() and not list(d.glob('*.part'))
    assert x.build(rom,edited,cache)==5
    assert replay(True)==b'3=1 16383=2 16384=3 16385=4 32764=5 '
    rejects(x.build,rom,edited,cache)
    for n in (1,32,33,64,65,128,351,352):
        replay(False,n)
    change(rom,16384,9)
    rejects(x.verify,rom,cache)
    replay(False)
    change(rom,16384,0)
    original=cache.read_bytes()
    for n in (0,1,C-1,C,C+1,5*C,len(original)-1):
        cache.write_bytes(original[:n])
        rejects(x.verify,rom,cache)
        replay(False)
    for n in (0,12,C-4,C,2*C+123,len(original)-1):
        bad=bytearray(original)
        bad[n]^=1
        cache.write_bytes(bad)
        rejects(x.verify,rom,cache)
        replay(False)
    for idx in (0,2,3,50,64,90,100,32766,0xffffffff):
        bad=bytearray(original)
        struct.pack_into('<I',bad,28,idx)
        struct.pack_into('<I',bad,C-4,zlib.crc32(bad[:C-4]))
        cache.write_bytes(bad)
        rejects(x.verify,rom,cache)
        replay(False)
    cache.write_bytes(original)
    assert x.verify(rom,cache)==5 and replay(True)
    print('PASS XOV builder and launcher, two banks, protected ranges, torn transfers, corruption, read faults and recovery')

    # A synthetic PCK with exact and near matches, literal, run-length and
    # overlapping writes. Compare with the original two-image workflow.
    cache.unlink()
    h = bytearray(512)
    h[12:16] = b'TEST'
    struct.pack_into('<H',h,350,0xabcd)
    struct.pack_into('<I8xII',h,32,0x4000,0x8000,16*C)
    image = h + bytes(40*C-512)
    rom.write_bytes(image)
    pack = d/'apfix.pck'
    def archive(rows):
        index = bytearray(struct.pack('<4sI8x',b'.PCK',len(rows)))
        data = bytearray()
        for tid,crc,kind,payload in rows:
            index.extend(struct.pack('<4sHIIBx',tid,crc,16+16*len(rows)+len(data),len(payload),kind))
            data.extend(payload)
        return index+data

    def entry(payload, flag=0):
        return (b'TEST',0xabcd,flag,payload)

    def literal(at, value):
        return at.to_bytes(3,'big') + len(value).to_bytes(2,'big') + value

    ips = (b'PATCH' + literal(5*C-1,b'XYZ') + (7*C-2).to_bytes(3,'big') +
           b'\x00\x00\x00\x05!' + literal(5*C,b'A') + b'EOF')
    valid = archive([(b'TEST',0xabce,1,b'other'), entry(ips), (b'TESU',0xabcd,0,b'other')])
    pack.write_bytes(valid)
    assert x.from_pck(rom,pack)==4 and not cache.exists()
    assert x.from_pck(rom,pack,cache)==4 and replay(True)==b'4=1 5=2 6=3 7=4 '
    expected = bytearray(image)
    expected[5*C-1:5*C+2] = b'XAZ'
    expected[7*C-2:7*C+3] = b'!!!!!'
    edited.write_bytes(expected)
    other = d/'compare.XOV'
    x.build(rom,edited,other)
    assert other.read_bytes()==cache.read_bytes()
    rejects(x.from_pck,rom,pack,cache)
    assert other.read_bytes()==cache.read_bytes()
    cache.unlink()
    for rows in ([(b'TEST',0xabce,0,ips)], [(b'TESU',0xabcd,0,ips)],
                 [entry(ips),entry(ips)], [entry(ips,1)], [entry(ips,2)]):
        pack.write_bytes(archive(rows))
        rejects(x.from_pck,rom,pack,cache)
    for bad in (valid[:12],valid[:21],valid[:-1],valid+b'x',b'JUNK'+valid[4:],
                valid[:22]+bytes(4)+valid[26:]):
        pack.write_bytes(bad)
        rejects(x.from_pck,rom,pack,cache)
    for bad in (ips+b'\xa9',ips+b'abc',ips[:-1],b'PATCH'+bytes(8)+b'EOF',
                b'PATCH'+literal(16*C-1,b'AB')+b'EOF',
                ips[:-3]+literal(C,b'X')+b'EOF',b'PATCHEOF',b'PATCH\0\0\0\0\0\0'):
        pack.write_bytes(archive([entry(bad)]))
        rejects(x.from_pck,rom,pack,cache)
        assert not cache.exists()
    assert rom.read_bytes()==image and not list(d.glob('*.part'))
    print('PASS PCK exact match, IPS runs and overlaps, launcher replay, wrong revision, malformed and mixed entries')
