"""Read-only layout check on local game backups. Requires ndspy."""
import argparse
import re
import struct
import zlib
from pathlib import Path
from ndspy import codeCompression

def checksum(header):
    crc=65535
    for value in header[:350]:
        crc ^= value
        for _ in range(8):
            crc=(crc>>1) ^ (0xa001 if crc&1 else 0)
    return crc


def inspect(path, profiles, revisions):
    with path.open('rb') as f:
        header=f.read(512)
        if len(header)!=512:
            return 'short header'
        tag=header[12:16].decode('ascii',errors='replace')
        key=struct.unpack_from('<I',header,12)[0]
        if key not in profiles:
            return f'{tag} no profile'
        hcrc,crc,hook,call=profiles[key]
        if (header[18],header[20],header[30])!=(2,12,0):
            return f'{tag} different unit, capacity or revision'
        if struct.unpack_from('<III',header,52)!=(0x2380000,0x2380000,0x28f84):
            return f'{tag} unexpected ARM7 layout'
        f.seek(struct.unpack_from('<I',header,48)[0])
        if zlib.crc32(f.read(0x28f84))!=0x6960d3cb:
            return f'{tag} different ARM7'
        offset,entry,base,n=struct.unpack_from('<4I',header,32)
        if (offset,entry,base)!=(0x4000,0x02004800,0x02004000) or n>=0x80000:
            return f'{tag} unexpected layout'
        f.seek(offset)
        image=f.read(n)
        pair=(zlib.crc32(header),zlib.crc32(image))
        if len(image)!=n:
            return f'{tag} incomplete ARM9'
        if pair!=(hcrc,crc) and (key,*pair) not in revisions:
            if checksum(header)!=int.from_bytes(header[350:352],"little"):
                return f'{tag} bad header checksum'
            normalized=bytearray(header)
            normalized[:12]=b"POKEMON B2\0\0" if tag[2]=="E" else b"POKEMON W2\0\0"
            normalized[350:352]=checksum(normalized).to_bytes(2,"little")
            pair=(zlib.crc32(normalized),pair[1])
            if pair!=(hcrc,crc) and (key,*pair) not in revisions:
                return f'{tag} different ARM9 or layout'
        # Repacked images can retain bytes beyond compressedStaticEnd.
        # The SDK starts decompression at the end recorded in module params.
        magic=struct.pack('<II',0xdec00621,0x2106c0de)
        params=image.find(magic,28,0x4000)
        if params<28:
            return f'{tag} missing SDK module parameters'
        end=struct.unpack_from('<I',image,params-8)[0]-base
        if not params+8<=end<=len(image):
            return f'{tag} invalid compressed ARM9 end'
        code=codeCompression.decompress(image[:end])
        signature=struct.pack('<II',0x0a0ab4f0,0x1c160600)
        if (code[0x980:0x984]!=struct.pack('<I',call) or
            code[hook-base:hook-base+8]!=signature or code.count(signature)!=1):
            return f'{tag} inspect command sites'
        used=struct.unpack_from('<I',header,128)[0]
        size=f.seek(0,2)
        if not 0x10000000<size<=0x20000000 or not 0x8000<=used<=size:
            return f'{tag} incomplete or wrong size'
        if size>0x1fff4000:
            f.seek(0x1fff4000)
            data=f.read(0xc000)
            if len(data)!=0xc000 or data[:0x8000]!=data[0x4000:]:
                return f'{tag} no spare tail entries'
        return f'{tag} layout matched'

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('files',type=Path,nargs='+')
    args=parser.parse_args()
    profiles={}
    for line in Path(__file__).with_name('profiles.h').read_text().splitlines():
        fields=re.findall(r'0x[0-9a-f]+',line)
        if len(fields)==5:
            key,*values=map(lambda s:int(s,16),fields)
            profiles[key]=values
    revisions=set()
    for line in Path(__file__).with_name("revisions.inc").read_text().splitlines():
        if line.startswith("{"):
            revisions.add(tuple(int(v,16) for v in re.findall(r'0x[0-9a-f]+',line)))
    for path in args.files:
        print(inspect(path,profiles,revisions))
