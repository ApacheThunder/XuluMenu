"""Collect complete XMenu files from the local Fire Card archive for host replay."""
from pathlib import Path
from subprocess import check_output, CalledProcessError, PIPE
from shutil import which
from sys import argv
import struct
import zlib

root, output = map(Path,argv[1:])
output.mkdir()
seen=set()
short=0
for folder in sorted(root.glob('**/Firmware')):
    for pack in sorted(folder.iterdir()):
        if pack.suffix.lower() not in ('.zip','.rar','.7z') or pack.stat().st_size>10000000:
            continue
        for name in check_output(['bsdtar','-tf',pack]).decode(errors='replace').splitlines():
            if Path(name).name.lower()!='xmenu.dat':
                continue
            try:
                data=check_output(['bsdtar','-xOf',pack,name],stderr=PIPE)
            except CalledProcessError:
                if pack.suffix.lower()!='.rar':
                    raise
                data=check_output([which('unrar') or 'unrar-nonfree','p','-inul','-p-',pack,name])
            if len(data)<512:
                raise ValueError(pack)
            def field(at):
                return struct.unpack_from('<I',data,at)[0]
            crc=zlib.crc32(data)
            if crc in seen:
                continue
            seen.add(crc)
            valid=field(0x80)<=len(data) and all(0<field(i+12)<=len(data)-field(i)
                                                for i in (0x20,0x30))
            short+=int(not valid)
            (output/f'{"ok" if valid else "short"}-{crc:08X}.dat').write_bytes(data)
assert len(seen)==23 and short==0,(len(seen),short)
