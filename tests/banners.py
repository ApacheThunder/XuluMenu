"""Validate the banners actually in the launchers, including titles and tile layout."""
from pathlib import Path
from struct import unpack_from
import ast
import sys

def check(filename, name):
    rom = Path(filename).read_bytes()
    offset = unpack_from("<I", rom, 0x68)[0]
    data = rom[offset:offset+0x840]
    assert len(data)==0x840 and data[:2]==b"\1\0"
    crc = 0xffff
    for byte in data[32:]:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
    assert unpack_from("<H", data, 2)[0] == crc
    for pos in range(0x240,0x840,256):
        assert data[pos:pos+256].decode("utf-16le").rstrip("\0")==name
    src = Path("arm9/source") / (name.lower()+"-icon.inc")
    rows = [ast.literal_eval(line) for line in src.read_text().splitlines()]
    palette = unpack_from("<16H", data, 0x220)
    symbols = (".EKDBMGWLSH" if name=="XuluDisk" else ".EKDBMPWLOAH")
    assert palette[0]==0 and palette[7]==0x7fff
    assert palette[3]==(2+2*32+3*1024 if name=="XuluDisk" else 2+5*32+12*1024)
    for i in range(1024):
        tile, pixel = divmod(i,64)
        x = tile%4*8 + pixel%8
        y = tile//4*8 + pixel//8
        value = data[32+i//2] >> (4*(i%2)) & 15
        assert symbols[value] == rows[y][x]
    print("PASS",filename,name,"icon, CRC and six titles")
    return data

menu = check("xmenu.dat","XuluMenu")
assert check("xulumenu.dsi","XuluMenu") == menu
if "--split" in sys.argv:
    assert check("XuluDisk.nds","XuluDisk")[32:544] != menu[32:544]
