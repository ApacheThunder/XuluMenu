#include "../arm9/source/ui-console.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <initializer_list>

int main() {
    assert(ui::measure("iii")<ui::measure("WWW"));
    assert(ui::measure("2026-12-18 23:59:59")<=166);
    assert(ui::measure("XuluMenu")<=74);
    assert(ui::measure("Size  1023.9 MiB")<=118);
    assert(ui::measure("Free  1023.9 MiB")<=118);
    assert(ui::measure("Writing previous save...")<=244);
    const char *s="é™…";
    assert(ui::next(s)==233 && ui::next(s)==0x2122 && ui::next(s)==0x2026 && !*s);
    for (unsigned i=0;i<196;++i) {
        auto g=ui::atlas+ui::offsets[i];
        assert(g[0]>0 && g[1]<=g[2] && g[2]<=16);
        unsigned end=ui::offsets[i]+3+(g[0]*(g[2]-g[1])+1)/2;
        assert(end==(i<195?ui::offsets[i+1]:sizeof(ui::atlas)));
    }
    uint16_t canvas[256*16]={};
    ui::label(canvas,227,0,29,"Pokémon™ and an intentionally long name",0xffff);
    for (int i=0;i<256*16;++i) if (i%256<227) assert(canvas[i]==0);
    uint16_t tiles[768*16], map[768];
    ui::Console c{};
    c.tiles=tiles; c.map=map; c.clear();
    auto feed=[&](const char *p){while (*p) c.put(uint8_t(*p++));};
    feed("Pokémon™");
    assert(c.x==6+ui::measure("Pokémon™"));
    feed("\x1b[2J");
    for (uint16_t word:tiles) assert(!word);
    assert(c.x==6 && c.y==ui::statusInset);
    for (const char *msg:{"Loading...", "Reading game header...", "Checking save files...",
                          "Mapping ROM...", "B7 check 16384/16384", "Starting game..."}) {
        c.clear();
        feed(msg);
        assert(c.y==ui::statusInset);
        int first=192,last=-1;
        for (int y=0;y<192;++y) for (int x=0;x<256;++x) {
            unsigned i=(y/8*32+x/8)*16+y%8*2+(x%8)/4;
            if ((tiles[i]>>(4*(x%4)))&15) {
                if (first>y) first=y;
                last=y;
            }
        }
        assert(last>=first && first>=4 && last<ui::statusHeight-4);
    }
    c.clear();
    feed("Starting game...\n");
    assert(c.y==ui::statusHeight);
    uint16_t pinned[ui::Console::bodyStart];
    memcpy(pinned,tiles,sizeof(pinned));
    for(int i=0;i<40;++i) feed("A long error message wrapping onto another line.\n");
    assert(c.y==168 && !memcmp(pinned,tiles,sizeof(pinned)));
    assert(tiles[ui::Console::bodyEnd]==0);
    feed("\x1b[2JReading game header...\n");
    assert(c.y==ui::statusHeight && c.x==6);
    for (int i=0;i<768;++i) assert(map[i]==i+128);
    puts("PASS proportional text, UTF-8, all glyph bounds, clipping, console clear/wrap/scroll");
}
