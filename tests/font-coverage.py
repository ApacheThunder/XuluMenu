"""Compare the menu renderer with the offline master at the UI's actual scale."""
import ctypes
from pathlib import Path
import subprocess
import tempfile
import unicodedata
from fontTools.ttLib import TTFont
from PIL import Image, ImageFont

root = Path(__file__).resolve().parents[1]
font = root/'assets/fonts/MPLUSRounded1c-Medium.ttf'
points = sorted(TTFont(font).getBestCmap())
face = ImageFont.truetype(font,52)
core = set(range(32,127)) | set(range(160,256)) | {0x2026,0x2122,0x2019,0x2013,0x2014}
wrapper = r"""
#include "ui-font.h"
extern "C" unsigned render(const char *p, unsigned char *dst) {
    auto g=ui::glyph(ui::next(p));
    if (*p || g[0]>48) return 0;
    ui::drawGlyph(g,0,0,[&](int x,int y,unsigned alpha){dst[y*g[0]+x]=alpha;});
    return g[0];
}
"""

def reference(cp):
    char=chr(cp)
    mask,(x,y)=face.getmask2(char,mode='L',anchor='ls')
    box=mask.getbbox()
    width=max(2,round(face.getlength(char)/4))
    if not box:
        return bytes(width*16)
    l,t,r,b=box
    left=min(0,x+l)
    top=max(y+b-64,min(y+t,-48))
    width=max(width,(x+r-left+3)//4)
    assert y+t>=top and y+b<=top+64, hex(cp)
    full=Image.new('L',(width*4,64))
    full.paste(Image.frombytes('L',mask.size,bytes(mask)),(x-left,y-top))
    pixels=full.resize((width,16),Image.Resampling.LANCZOS)
    levels=[round(15*(v/255)**0.86) for v in pixels.get_flattened_data()]
    if cp not in core:
        levels=[round(round(a*7/15)*15/7) for a in levels]
    return bytes(levels)

with tempfile.TemporaryDirectory() as tmp:
    so=Path(tmp)/'font.so'
    subprocess.run(['g++','-std=c++17','-I',root/'arm9/source','-O2','-shared','-fPIC',
                    '-x','c++','-','-o',so],input=wrapper,text=True,check=True)
    render=ctypes.CDLL(str(so)).render
    render.argtypes=[ctypes.c_char_p,ctypes.c_void_p]
    render.restype=ctypes.c_uint
    def raster(char):
        out=ctypes.create_string_buffer(48*16)
        width=render(char.encode(),out)
        return out.raw[:width*16]
    bad,broken=[],[]
    composed=0
    for cp in points:
        char=chr(cp)
        image=raster(char)
        if image!=reference(cp):
            bad.append(hex(cp))
        nfd=unicodedata.normalize('NFD',char)
        if len(nfd)>1 and unicodedata.normalize('NFC',nfd)==char:
            composed+=1
            if raster(nfd)!=image:
                broken.append(hex(cp))
    print('Glyph mismatches',len(bad),bad[:12])
    print('Composition mismatches',len(broken),broken[:12])
    assert not bad and not broken
    print('PASS',len(points),'font code points and',composed,'decomposed sequences')
