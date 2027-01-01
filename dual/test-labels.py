"""Use a local supported image to test the host and launcher checks without changing it."""
from pathlib import Path
import struct, subprocess, sys, tempfile
from profile_check import checksum

here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'test.nds'
    check=path.with_suffix('.check')
    subprocess.run(['cc','-Wall','-Wextra','-Werror',here/'validate.c','-lz','-o',check],check=True)
    for name in sys.argv[1:]:
        source=Path(name)
        with source.open('rb') as src,path.open('wb') as out:
            header=bytearray(src.read(512))
            out.write(header)
            out.truncate(source.stat().st_size)
            for off in (32,48):
                pos,_,_,size=struct.unpack_from('<4I',header,off)
                src.seek(pos);out.seek(pos);out.write(src.read(size))
        def expect(ok):
            result=subprocess.run([check,path],capture_output=True)
            assert result.returncode==int(not ok),result.stdout
            text=subprocess.check_output([sys.executable,here/'profile_check.py',path],text=True)
            assert ('layout matched' in text)==ok,text
        expect(True)
        with path.open('r+b',buffering=0) as out:
            header[:12]=b'Renamed test'
            out.write(header)
            expect(False)
            def save():
                header[350:352]=checksum(header).to_bytes(2,'little')
                out.seek(0);out.write(header)
            save()
            expect(True)
            for at in (12,30,40,0x1c0):
                header[at]^=1;save();expect(False);header[at]^=1
            save()
            for off in (32,48):
                pos=struct.unpack_from('<I',header,off)[0]+0x100
                out.seek(pos);b=out.read(1)
                out.seek(pos);out.write(bytes([b[0]^1]));expect(False)
                out.seek(pos);out.write(b)
        print('PASS label, CRC, revision, layout and CPU checks',header[12:16])
