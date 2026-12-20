#include "../arm9/source/browser-view.h"
#include <cassert>
#include <vector>
#include <unistd.h>
using namespace browser;

static FILE *fixture(const void *data,size_t n) {
    FILE *f=tmpfile();
    assert(f && fwrite(data,1,n,f)==n);
    rewind(f);
    return f;
}
static void put(uint8_t *p,unsigned n) { p[0]=n; p[1]=n>>8; }
static View v;
static Pixel upper[pixels],lower[pixels];
int main(int argc,char **argv) {
    struct Sample { uint64_t bytes; const char *label; };
    const Sample samples[]={
        {0,"0 B"},{1,"1 B"},{1023,"1023 B"},{1024,"1 KiB"},{1536,"1.5 KiB"},
        {524288,"512 KiB"},{1048575,"1023.9 KiB"},{1048576,"1 MiB"},
        {71958528,"68.62 MiB"},{4294967296ULL,"4 GiB"},{unknownSpace,"--"}
    };
    for (auto sample:samples) {
        char label[16]; formatBytes(label,sample.bytes);
        assert(!strcmp(label,sample.label) && strlen(label)<=10);
    }
    for (unsigned bytes=1;bytes<1048576;++bytes) {
        char label[16]; formatBytes(label,bytes);
        assert(*label!='0' && strlen(label)<=10);
    }
    assert(availableBytes(524288,393216,16384)==6442450944ULL);
    assert(availableBytes(524288,0,16384)==0);
    assert(availableBytes(524288,UINT32_MAX,16384)==unknownSpace);
    assert(availableBytes(10,10,0)==unknownSpace);
    char stamp[20]; formatClock(stamp,1709251199);
    assert(!strcmp(stamp,"2024-02-29 23:59:59"));
    formatClock(stamp,1709251200); assert(!strcmp(stamp,"2024-03-01 00:00:00"));
    formatClock(stamp,1709251200,true); assert(!strcmp(stamp,"2024-03-01 12:00 AM"));
    formatClock(stamp,1709294400,true); assert(!strcmp(stamp,"2024-03-01 12:00 PM"));
    formatClock(stamp,1709298000,true); assert(!strcmp(stamp,"2024-03-01 01:00 PM"));
    formatClock(stamp,-1); assert(!strcmp(stamp,"---- -- -- --:--:--"));
    puts("PASS sizes below 1 MiB, capacity, unavailable space, leap-day rollover");
    const char ini[]="[MSGCOLOR]\r\nR=0\r\nG=8\nB=31\n[Other]\nR=6\n[boxcolor]\nR = 20\nG=32\n[waitico]\nR1=30\nG9 = 10\nB9=16\nR0=1\nB2=40\nR10=9\n";
    FILE *f=fixture(ini,sizeof(ini));
    v.skin.readColors(f);
    fclose(f);
    assert(v.skin.wait[0]==0x7c1e && v.skin.wait[1]==0x7c63);
    assert(v.skin.wait[8]==(16<<10 | 10<<5 | 6));
    assert(v.skin.colors[Message]==rgb(0,8,31));
    assert(v.skin.colors[Box]==rgb(20,16,16));
    v.skin.legacy=false;
    for (int bits:{8,16,24,32}) for (int h:{192,-192}) {
        int offset=bits==8?1078:54;
        std::vector<uint8_t> bmp(offset+pixels*bits/8);
        auto p=bmp.data();
        p[0]='B';p[1]='M';put(p+10,offset);put(p+14,40);put(p+18,width);
        put(p+22,h);if (h<0) put(p+24,65535);
        p[26]=1;p[28]=bits;
        if (bits==8) { p[60]=255;p[offset]=1; }
        else if (bits==16) put(p+offset,0x7c00);
        else p[offset+2]=255;
        f=fixture(p,bmp.size());
        assert(bitmap(f,upper) && upper[h>0?191*256:0]==rgb(31,0,0));
        fclose(f);
        f=fixture(p,bmp.size()-1);assert(!bitmap(f,upper));fclose(f);
        p[30]=1; f=fixture(p,bmp.size());assert(!bitmap(f,upper));fclose(f);
    }
    Banner &b=v.entries[0];
    uint8_t rom[0x200+0x23c0]={};
    put(rom+0x68,0x200);
    auto p=rom+0x200;
    put(p,0x103); put(p+0x220,0x7c1f); put(p+0x222,0);
    p[32]=0x10; p[0x340]='A'; p[0x342]='\n'; p[0x344]='B';
    p[0x1240]=1; put(p+0x2242,31);
    p[0x1240+512+511]=0x20; put(p+0x2240+32+4,31<<5);
    put(p+0x2340,2);put(p+0x2342,0xc901);
    put(p+2,bannerCRC(p+32,0x820));
    put(p+8,bannerCRC(p+0x1240,0x1180));
    assert(bannerCRC((const uint8_t*)"123456789",9)==0x4b37);
    for (size_t n:{size_t(0),size_t(0x640),size_t(0xa40),sizeof(rom)}) {
        b.reset(false); f=fixture(rom,n); b.load(f); fclose(f);
        assert(b.valid==(n>=0xa40));
        if (!b.valid) { assert(b.damaged && b.pixel(13,20)==gold); continue; }
        assert(b.title[0][0]=='A' && b.title[1][0]=='B');
        if (n<sizeof(rom)) {
            assert(b.pixel(0,0)==transparent && b.pixel(1,0)==0x8000 && !b.tick());
            continue;
        }
        assert(b.pixel(0,0)==rgb(31,0,0) && !b.tick());
        assert(b.tick() && b.pixel(0,0)==rgb(0,31,0));
        assert(b.tick() && b.pixel(0,0)==rgb(31,0,0));
        for(int i=0;i<64;++i) put(b.anim+0x1100+i*2,0xffff);
        for(int i=0;i<17000;++i) {b.tick(); assert(b.index<64);}
    }
    for (unsigned unit:{0,2,3,17}) {
        rom[0x12]=unit;
        f=fixture(rom,sizeof(rom)); b.load(f); fclose(f);
        if (unit==17) assert(!b.platform());
        else assert(!strcmp(b.platform(),unit==0?"NDS":unit==2?"DSi-E":"DSI"));
    }
    b.reset(true); assert(!b.platform());
    rom[0x12]=2;
    puts("PASS DS family labels from header, unknown unit, folder and cache reset");
    // Reuse the same slot to catch stale titles or animation frames.
    auto reload=[&](){FILE *file=fixture(rom,sizeof(rom)); b.load(file); fclose(file);};
    uint8_t titles[6*256];
    memcpy(titles,p+0x240,sizeof titles);
    memset(p+0x240,0,sizeof titles);
    put(p+0x340,' ');
    put(p+0x240,0x65e5); put(p+0x242,0x672c); put(p+0x244,0x8a9e);
    put(p+2,bannerCRC(p+32,0x820)); reload();
    assert(!strcmp(b.title[0],"日本語"));
    put(p+0x340,0xd83d);put(p+0x342,0xde00);put(p+0x344,0xdc00);
    put(p+0x346,'X');put(p+0x348,0xd800);
    put(p+2,bannerCRC(p+32,0x820)); reload();
    assert(!strcmp(b.title[0],"😀\ufffdX\ufffd"));
    for(int i=0;i<128;i++) put(p+0x340+i*2,i==127?0xd800:0x65e5);
    put(p+2,bannerCRC(p+32,0x820)); reload();
    assert(strlen(b.title[0])==384 && !strcmp(b.title[0]+381,"\ufffd"));
    memcpy(p+0x240,titles,sizeof titles);
    put(p+2,bannerCRC(p+32,0x820)); reload();
    puts("PASS alternate title language, full UTF-16 title length and surrogate handling");
    p[0x1240]^=1; reload();
    assert(b.valid && !b.frame && !b.tick() && b.pixel(1,0)==0x8000);
    p[0x1240]^=1; reload(); assert(b.valid && b.frame);
    p[32]^=1; reload();
    assert(!b.valid && b.damaged && !b.frame && !b.title[0][0] && !strcmp(b.platform(),"DSi-E"));
    assert(b.pixel(13,20)==gold && b.pixel(16,14)==navy);
    p[32]^=1; put(p,99); reload(); assert(b.damaged && !b.valid);
    put(rom+0x68,0); reload(); assert(!b.valid && !b.damaged);
    puts("PASS bad icon CRC, short and missing banners, animation fallback, reused slots");
    v.top=upper;v.bottom=lower;
    for (int i=0;i<pixels;++i) {
        upper[i]=v.skin.top[i]=0x8000|(i&0x7fff);
        lower[i]=v.skin.bottom[i]=0x8000|((i*3)&0x7fff);
    }
    // Only the launch screen grows. The browser still uses 16-pixel bars.
    for (bool themed:{false,true}) {
        v.skin.legacy=themed;
        memcpy(lower,v.skin.bottom,sizeof(lower));
        v.bar(lower,0,0,Head,ui::statusHeight);
        for (int i=0;i<pixels;++i) {
            Pixel expected=v.skin.bottom[i];
            if (i<width*24)
                expected=themed?shade(expected,v.skin.colors[Head],v.skin.colors[HeadText]):v.skin.colors[Head];
            assert(lower[i]==expected);
        }
    }
    v.skin.legacy=false;
    const int at=30*width+96, cell=(rowTop+3)*width+11;
    char dir[]="/tmp/xulu-icons-XXXXXX";
    assert(mkdtemp(dir));
    auto writeIcon=[&](const char *name,unsigned bytes) {
        char path[128];
        snprintf(path,sizeof(path),"%s/%s",dir,name);
        if (!bytes) { assert(!remove(path)); return; }
        FILE *out=fopen(path,"wb");
        assert(out && fwrite(p,1,bytes,out)==bytes && !fclose(out));
    };
    put(p,0x103);
    writeIcon("FOLDER.BIN",0x23c0);
    put(p,1);
    writeIcon("PLACEHOLDER.BIN",0x840);
    writeIcon("INVALID.BIN",0x840);
    v.count=4;
    for (int i=0;i<4;++i) v.entries[i].reset(i<2);
    v.entries[3].damaged=true;
    v.entries[3].unit=2;
    assert(loadTheme(v.skin,dir,v.icons)==Icons);
    assert(v.overrideFor(2)==1 && v.overrideFor(3)==2);
    assert(!v.entries[3].title[0][0] && !strcmp(v.entries[3].platform(),"DSi-E"));
    assert(!v.animate() && v.animate()==3);
    assert(upper[at]==rgb(0,31,0) && lower[cell]==upper[at] && lower[cell+rowStep*width]==upper[at]);
    v.entries[2].valid=true;
    assert(v.overrideFor(2)==-1);
    p[32]^=1;
    writeIcon("INVALID.BIN",0x840);
    writeIcon("FOLDER.BIN",12);
    assert(loadTheme(v.skin,dir,v.icons)==Icons);
    assert(v.overrideFor(0)==-1 && v.overrideFor(3)==1 && !v.animate());
    for (auto name:{"FOLDER.BIN","PLACEHOLDER.BIN","INVALID.BIN"}) writeIcon(name,0);
    assert(!loadTheme(v.skin,dir,v.icons) && v.overrideFor(3)==-1);
    assert(!rmdir(dir));
    p[32]^=1;
    puts("PASS shared theme animation, metadata, placeholder, corrupt files and reset");
    v.count=1;
    b.reset(true);
    assert(b.pixel(0,0)==transparent && b.pixel(10,10)==white);
    b.reset(false);
    assert(b.pixel(0,0)==transparent);
    b.damaged=true;
    assert(b.pixel(0,0)==transparent && b.pixel(13,20)==gold);
    // Frame one covers the first texel. Frame two clears it and draws
    // opaque white and black in adjacent positions, even with magenta at zero.
    b.reset(false); b.valid=true; b.frame=1; b.left=1;
    memset(b.anim,0,sizeof(b.anim));
    put(b.anim+0x1100,1); put(b.anim+0x1102,0x0101);
    b.anim[0]=1; b.anim[512]=0x10; b.anim[513]=2;
    put(b.anim+0x1000,0x7c1f); put(b.anim+0x1002,0x7fff);
    v.previewIcon(); v.rowIcon(0);
    assert(upper[at]==white && lower[cell]==white);
    v.animate();
    for (int offset:{0,1,width,width+1}) {
        assert(upper[at+offset]==v.skin.top[at+offset]);
        assert(upper[at+offset+2]==white && upper[at+offset+4]==0x8000);
    }
    assert(lower[cell]==View::tinted(v.skin.bottom[cell],v.skin.colors[Box]));
    assert(lower[cell+1]==white && lower[cell+2]==0x8000);
    v.active=1; v.rowIcon(0);
    assert(lower[cell]==View::tinted(v.skin.bottom[cell],navy));
    v.active=0; v.animate();
    assert(upper[at]==white && upper[at+2]==v.skin.top[at+2]);
    assert(lower[cell+1]==View::tinted(v.skin.bottom[cell+1],v.skin.colors[Box]));
    assert(upper[28*width+93]==v.skin.top[28*width+93]);
    puts("PASS transparent frames, restored skin, selection tint, opaque white and black");
    const char *names[]={"one","two","three","four"};
    for (int n=0;n<=4;++n) {
        v.count=n; v.active=n?n-1:0;
        v.detail(names[v.active]);
        v.list("fat:/BANKTEST",names,0,n==4?32000:n);
        v.animate();
    }
    if (argc>1) {
        b.reset(false);
        FILE *game=fopen(argv[1],"rb");
        assert(game); b.load(game); fclose(game);
        assert(b.valid && b.frame);
        v.count=1; v.active=0;
        unsigned changes=0;
        for (int tick=0;tick<600;++tick) {
            unsigned old=b.frame;
            v.animate();
            if ((old>>8)==(b.frame>>8)) continue;
            ++changes;
            for (int y=0;y<32;++y) for (int x=0;x<32;++x) {
                Pixel px=lower[(rowTop+3+y)*width+11+x];
                Pixel src=b.pixel(x,y);
                assert(px==(src==transparent?View::tinted(v.skin.bottom[cell+y*width+x],v.skin.colors[Box]):src));
                for (int sy=0;sy<2;++sy) for (int sx=0;sx<2;++sx) {
                    int dst=at+(2*y+sy)*width+2*x+sx;
                    assert(upper[dst]==(src==transparent?v.skin.top[dst]:src));
                }
            }
        }
        assert(changes);
        printf("PASS %u frame changes over 600 ticks at 1x and 2x\n",changes);
    }
    puts("PASS skin fields, 8/16/24/32-bit BMP, truncated inputs, palette zero, animation timing/flips, lists");
}
