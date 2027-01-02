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
    (native.parent/'cheats.h').write_text('#include "' + str(root/'arm9/source/cheats.h') + '"')
    (work/'nds.h').write_text('int isDSiMode(void);')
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
                        '-O2','-I',native,'-I',work,'-ffunction-sections','-Wl,--gc-sections',
                        root/'tests/xov.c','-DXULU_MENU=1',root/'arm9/source/cheats.c','-lz','-o',app],check=True)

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
    native_mode=dict(os.environ,TEST_NATIVE='1')
    assert subprocess.check_output([app,game],env=native_mode)==expected.read_bytes()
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

    # A 16 KiB FAT chunk can contain both program bytes and ordinary data.
    # Change only the data, then verify that even a correctly checksummed
    # cache changing a single adjacent program byte is refused.
    from zlib import crc32
    first, last = 3*xov.CHUNK+23, 16*xov.CHUNK+51
    struct.pack_into('<I8xII8xI', original, 32, xov.CHUNK, first-xov.CHUNK, last, 1024)
    game.write_bytes(original)
    patch.write_bytes(b'PATCH'+first.to_bytes(3,'big')+b'\0\1Q'+
                      (last-1).to_bytes(3,'big')+b'\0\1ZEOF')
    compile_pack()
    worker=dict(os.environ,TEST_WORKER='1')
    assert not subprocess.check_output([app,game],env=worker)
    assert not subprocess.check_output([app,game],env=native_mode)
    try:
        xov.from_pck(game,pack,native=True)
    except ValueError as exc:
        assert 'requires DS mode' in str(exc)
    else:
        raise AssertionError('Native DSi accepted a shared program chunk')
    payload=run()
    assert len(payload)==3*xov.CHUNK
    cache=game.with_suffix('.XOV')
    assert xov.from_pck(game,pack,cache)==2 and cache.read_bytes()==payload
    assert subprocess.check_output([app,game,cache,'0'])==b'3=1 16=2 '
    assert subprocess.run([app,game,cache,'0'],env=worker).returncode==1
    assert subprocess.run([app,game,cache,'0'],env=native_mode).returncode==1
    for row,col in enumerate((22,51)):
        bad=bytearray(payload)
        start=(row+1)*xov.CHUNK
        bad[start+col]^=1
        struct.pack_into('<I',bad,24+row*12,crc32(bad[start:start+xov.CHUNK]))
        struct.pack_into('<I',bad,xov.CHUNK-4,crc32(bad[:xov.CHUNK-4]))
        cache.write_bytes(bad)
        assert subprocess.run([app,game,cache,'0']).returncode==1
        try:
            xov.verify(game,cache)
        except ValueError as exc:
            assert 'program bytes' in str(exc)
        else:
            raise AssertionError('Program byte changed')
    assert game.read_bytes()==original
    print('PASS shared ARM9/ARM7 boundaries, bank-worker collision and protected byte checks')

    cache.unlink()
    # A runtime match must go through the compiled SDK/AR checks. No cache.
    h=bytearray(original)
    struct.pack_into('<H',h,350,0x1235)
    struct.pack_into('<6I',h,40,0x02000000,256,512,0x02380000,0x02380000,1024)
    struct.pack_into('<6I',h,512+180,0xe59f1034,0xe59f0034,0xe5810000,0xe59f1030,0xe59fe030,0xe12fff11)
    struct.pack_into('<3I',h,512+236,0x02380198,0x0380fffc,0x037f8004)
    struct.pack_into('<3I',h,512+408,0x023803f4,0x02380400,0x02380200)
    struct.pack_into('<2I',h,512+1012,0x037f8000,500)
    game.write_bytes(h)
    record=struct.pack('<6I',0x52001234,42,0x02001238,11,0xd2000000,0)
    (files/'cht/DEMO-1235.bin').write_bytes(record)
    compile_pack()
    assert run()==record
    assert not subprocess.check_output([app,game],env=native_mode)
    assert not subprocess.check_output([app,game],env=worker)
    for ext in ('.NOAP','.XOV'):
        marker=game.with_suffix(ext)
        marker.touch()
        assert not run()
        marker.unlink()
    h[512+180]^=1
    game.write_bytes(h)
    assert not run()
    print('PASS runtime pack selection, SDK, mode, bank collision and manual precedence')

    # Test the production compiler and its fallback checks with the pinned
    # files. The guest body stays synthetic. No helper code is executed here.
    import runpy
    compiler=runpy.run_path(str(root/'tools/build-apfix.py'))
    vendor=root/'third_party/nds-bootstrap'
    raw=compiler['assemble'](vendor)
    h[512+180]^=1
    cases=[]
    for index,crc in compiler['runtime_layouts'](raw):
        code,key,pos,size,kind,_=struct.unpack_from('<4sHIIBB',raw,16+16*index)
        assert size==120 and kind==1 and crc!=0xffff
        blob=raw[pos:pos+size]
        target=files/'cht'/f'{code.decode()}-{key:04X}.bin'
        target.write_bytes(blob)
        cases.append((code,crc,blob,target))
    assert cases
    compile_pack()
    for code,crc,blob,target in cases:
        h[12:16]=code
        struct.pack_into('<H',h,350,crc)
        game.write_bytes(h)
        assert run()==blob[:24],code
        assert not subprocess.check_output([app,game],env=native_mode)
        assert not subprocess.check_output([app,game],env=worker)
        h[350]^=1
        game.write_bytes(h)
        assert not run()
        target.write_bytes(blob[:-1]+bytes([blob[-1]^1]))
    compile_pack()
    for code,crc,_,_ in cases:
        h[12:16]=code
        struct.pack_into('<H',h,350,crc)
        game.write_bytes(h)
        assert not run()
    print('PASS',len(cases),'reviewed helpers, exact CRC, altered payload refusal')

    # Exercise all runtime records through the compiled selector. A database
    # update must account for each new record, including unsupported ones.
    guarded={'YKWE','YKWJ','YKWK','YKWP'}
    missing={'BEBF','BEBI','BEBS','BEED','BEEF','BEEI','BEES','YEED','YEEF','YEEI','YEES'}
    other={'BKIP','CLJE','CLJJ','CLJK','CLJP'}
    layouts=dict(compiler['runtime_layouts'](raw))
    runtime={}
    for i in range(compiler['validate'](raw)):
        code,key,pos,size,kind,_=struct.unpack_from('<4sHIIBB',raw,16+16*i)
        if kind!=1:
            continue
        name=code.decode()
        assert name not in runtime
        payload=raw[pos:pos+size]
        (files/'cht'/f'{name}-{key:04X}.bin').write_bytes(payload)
        if i in layouts:
            crc,expected=layouts[i],payload[:24]
        elif name in guarded:
            crc,expected=key,payload
        else:
            assert name in missing|other,name
            assert (name in missing)==(key==0xffff)
            crc,expected=(0x1234 if key==0xffff else key),b''
        runtime[name]=(crc,expected)
    compile_pack()
    assert len(runtime)==34 and len(layouts)==14
    for name,(crc,expected) in runtime.items():
        h[12:16]=name.encode()
        struct.pack_into('<H',h,350,crc)
        game.write_bytes(h)
        assert run()==expected,name
        for env in (native_mode,worker):
            assert not subprocess.check_output([app,game],env=env),name
        h[350]^=1
        game.write_bytes(h)
        assert not run(),name
    print('PASS 34 runtime records, 18 supported, 11 unbound revisions, 5 other layouts')

    # The local compatibility report must agree with the compiled selector.
    audit=runpy.run_path(str(root/'tools/runtime-audit.py'))['audit']
    local=[dict(code=code,header_crc=f'{crc:04X}',linked='pass')
           for code,(crc,_) in runtime.items()]
    rows=list(audit(raw,local))
    assert len(rows)==len(runtime)
    for code,key,_,route,required,headers,match in rows:
        assert (route in ('conditional candidate','reviewed helper'))==bool(runtime[code][1])
        assert match==('review header' if code in missing else 'exact header')
    rows={r[0]:r for r in audit(raw,[dict(code='BKIP',header_crc='B6A3',linked='pass'),
                                    dict(code='BEBD',header_crc='2128',linked='')])}
    assert rows['BKIP'][-1]=='other revision' and rows['BEBD'][-1]=='absent'
    print('PASS local runtime report distinguishes matching, unbound, absent and mismatched headers')
