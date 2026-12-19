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
    for (auto line:{"4 Mbit ARM7 patch unavailable.", "This game may launch, but",
                    "saving may not work.", "A  Launch anyway", "B  Return to browser"})
        assert(ui::measure(line)<=244);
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
    uint16_t tiles[768*16], map[768],panel[768]={};
    ui::Console c{};
    c.tiles=tiles; c.map=map; c.panel=panel; c.clear();
    auto feed=[&](const char *p){while (*p) c.put(uint8_t(*p++));};
    feed("Pokémon™");
    assert(c.x==6+ui::measure("Pokémon™"));
    feed("\x1b[2J");
    for (uint16_t word:tiles) assert(!word);
    assert(c.x==6 && c.y==ui::statusInset);
    for (const char *msg:{"Loading...", "Unsupported save layout", "Reading game header...", "Checking save files...",
                          "Mapping ROM...", "B7 check 16384/16384", "B7 manual 16384/16384", "Starting game..."}) {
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
    uint16_t palette[256]={};
    for (uint16_t ink:{0xffff,0x8000}) {
        ui::Console::launchInk(palette,ink,ink,ink);
        uint16_t base=ui::blend(ink,palette[17],ui::Console::opacity);
        assert(palette[15]==ink && base!=ink && base!=palette[17]);
        for(int i=1;i<=15;++i) assert(palette[i]==ui::blend(base,ink,i));
        assert(!palette[0] && !palette[14*16+1]);
    }
    assert(c.panelEnd==ui::statusHeight*4);
    map[20*32+28]=0xe060;
    feed("4 Mbit patch needs DS mode.\nCould not prepare game save.\n\nA or B Back");
    assert(c.panelEnd==96*4 && map[20*32+28]==0xe060);
    for (int i=0;i<768;++i)
        assert(panel[i]==(i<c.panelEnd?ui::Console::panelTile:0));
    puts("PASS continuous translucent panel, blank rows, opaque ink and spinner isolation");
    uint16_t pinned[ui::Console::bodyStart];
    memcpy(pinned,tiles,sizeof(pinned));
    for(int i=0;i<40;++i) feed("A long error message wrapping onto another line.\n");
    assert(c.y==168 && !memcmp(pinned,tiles,sizeof(pinned)));
    assert(c.panelEnd==768 && map[20*32+28]==128+20*32+28);
    for (int i=0;i<32;++i) for (int j=0;j<8;++j)
        assert(tiles[ui::Console::bodyStart+16*i+j]==0);
    feed("\x1b[2JReading game header...\n");
    assert(c.y==ui::statusHeight && c.x==6);
    for (int i=0;i<768;++i) assert(map[i]==i+128 && panel[i]==(i<c.panelEnd?ui::Console::panelTile:0));
    c.clear();
    for (auto entry:panel) assert(!entry);
    puts("PASS proportional text, UTF-8, all glyph bounds, clipping, console clear/wrap/scroll");
}
