"""Exercise the compiled launcher against a synthetic packed database."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
import xov

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)
    files=work/'third_party/nds-bootstrap/apfix/files'
    (files/'cht').mkdir(parents=True)
    native=work/'arm9/source/native'
    native.mkdir(parents=True)
    (work/'data').mkdir()
    src=root/'arm9/source/native/b7-apfix.inc'
    (native/src.name).write_bytes(src.read_bytes())
    game=work/'demo.nds'
    original=bytearray(40*xov.CHUNK)
    original[12:16]=b'DEMO'
    struct.pack_into('<H',original,350,0x1234)
    struct.pack_into('<I8xII',original,32,0x4000,0x8000,16*xov.CHUNK)
    game.write_bytes(original)
    pack=work/'data/apfix.pck'
    app=work/'test'

    def compile_pack():
        subprocess.run([sys.executable,root/'tools/build-apfix.py'],cwd=work,check=True)
        subprocess.run(['cc','-std=gnu11','-DTEST_AUTO_XOV','-Wall','-Wextra','-Werror',
                        '-O2','-I',native,root/'tests/xov.c','-lz','-o',app],check=True)

    def run():
        return subprocess.check_output([app,game])

    patch=files/'DEMO-1234.ips'
    data=(b'PATCH'+(5*xov.CHUNK-1).to_bytes(3,'big')+b'\0\3ABC'+
          (4*xov.CHUNK-1).to_bytes(3,'big')+b'\0\0\0\4!EOF')
    patch.write_bytes(data)
    (files/'cht/DEMO-1235.bin').write_bytes(b'ignored')
    compile_pack()
    expected=work/'expected.XOV'
    xov.from_pck(game,pack,expected)
    assert run()==expected.read_bytes()
    assert subprocess.run([app,game],env=dict(os.environ,XOV_FAULT='1')).returncode==1
    for ext in ('.NOAP','.XOV'):
        marker=game.with_suffix(ext)
        marker.write_bytes(b'preserve')
        assert not run() and marker.read_bytes()==b'preserve'
        marker.unlink()
    for crc in (0x1235,0x1236):
        changed=bytearray(original)
        struct.pack_into('<H',changed,350,crc)
        game.write_bytes(changed)
        assert not run()
    game.write_bytes(original)
    patch.write_bytes(data[:-3]+b'\x00\x40\x00\0\1XEOF')
    compile_pack()
    assert not run()
    patch.unlink()
    compile_pack()
    assert not run() and game.read_bytes()==original
    print('PASS compiled PCK, PC parity, manual precedence, opt-out, write fault, mixed records and removal')
