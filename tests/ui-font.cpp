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
    for (const char *footer:{"A Open  B Back  X Info  R Saves  Y *",
            "A DS  X Info  R Saves  B Back","A DSi  X Info  R Saves  B Back",
            "A Save   B Cancel   Start Reset","Up/Down  Pick   A Choose   B Back",
            "A Preview    Start Save    B Cancel","Select Text   Start Save   B Back",
            "<> Tab   A Locate   Y Remove   B Back"})
        assert(ui::measure(footer)<=248);
    for (const char *detail:{"Current save will be backed up","DS and DSi saves are separate.",
            "Settings apply to this file only."}) assert(ui::measure(detail)<=235);
    for (const char *profile:{"Flash 4 Mbit","EEP 64/512K"}) assert(ui::measure(profile)<=92);
    for(const char *label:{"Montréal   España   München","Łódź   Český   İstanbul",
                          "Ελληνικά   Αθήνα","Русский   Київ","日本語   ひらがな   カタカナ",
                          "É  E\u0301    ガ  カ\u3099    ★  ™  €"}) {
        assert(ui::measure(label)<=236);
        while (*label) assert(ui::glyph(ui::next(label))!=ui::glyph(0x25a1));
    }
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
    constexpr unsigned count=sizeof(ui::extraPoints)/sizeof(*ui::extraPoints);
    static_assert(count==8005);
    for (unsigned i=0;i<count;++i) {
        auto g=ui::glyph(ui::extraPoints[i]);
        assert(g==ui::extraAtlas+ui::extraOffsets[i]);
        unsigned first=g[1]&127;
        assert(g[0] && (g[1]&128) && g[2]>=first && g[2]<=16);
        unsigned bytes=3+((g[2]-first)*g[0]*3+7)/8;
        assert(ui::extraOffsets[i]+bytes==(i+1<count?ui::extraOffsets[i+1]:sizeof(ui::extraAtlas)));
        ui::drawGlyph(g,0,0,[&](int x,int y,unsigned a){
            assert(x>=0 && x<g[0] && y>=0 && y<16 && a && a<=15);
        });
    }
    for (const char *text:{"Pokémon","Łódź","Ελληνικά","Русский","ポケットモンスター","日本語"}) {
        while (*text) assert(ui::glyph(ui::next(text))!=ui::glyph(0x25a1));
    }
    for (const char *text:{"\xed\xa0\x80","\xf4\x90\x80\x80","\xe0\x80\x80","\xe2\x80","😀"}) {
        assert(ui::glyph(ui::next(text))==ui::glyph(0x25a1) && !*text);
    }
    const char *combined="e\u0301カ\u3099";
    assert(ui::next(combined)==0xe9 && ui::next(combined)==0x30ac && !*combined);
    puts("PASS 8201 glyphs, 3-bit coverage, missing glyphs and UTF-8 composition");
    uint16_t sample[256*16];
    for (int offset=0;offset<240;offset+=3) {
        memset(sample,0,sizeof sample);
        ui::marquee(sample,10,0,236,"日本語 / Łódź / Ελληνικά / Москва / ガ / E\u0301.nds",offset,0xffff);
        for (int i=0;i<256*16;i++)
            if (i%256<10 || i%256>=246) assert(!sample[i]);
    }
    puts("PASS multilingual marquee clipping on both edges");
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
    for (const char *text:{"\x1b[2JLoading...\n","\x1b[2JMapping ROM...\n"})
        while (*text) c.put(*text++,true);
    assert(c.y==ui::statusHeight+ui::lineHeight && c.x==6);
    feed("\x1b[2JCompact again\n");
    assert(c.y==ui::statusHeight);
    puts("PASS verbose retains previous launch stages, compact clears them");
    puts("PASS proportional text, UTF-8, all glyph bounds, clipping, console clear/wrap/scroll");
}
