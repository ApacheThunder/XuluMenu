#include <assert.h>
#include <stdio.h>
#include "../common/twl-native-boot.h"

static void put(uint8_t *p, uint32_t value)
{
    for (unsigned i=0; i<4; ++i) p[i]=value>>(8*i);
}

int main(void)
{
    struct xulu_twl_staging stage={0};
    struct xulu_twl_segment images[4];
    uint8_t *h=stage.header;
    stage.size=0x6400;
    put(h+0x84,0x4000);
    put(h+0x20,0x4000);
    put(h+0x24,0x02004800);
    put(h+0x28,0x02004000);
    put(h+0x2c,0x2000);
    put(h+0x30,0x6000);
    put(h+0x34,0x02380000);
    put(h+0x38,0x02380000);
    put(h+0x3c,0x400);

    for (unsigned unit=0;unit<256;++unit) {
        h[0x12]=unit;
        assert(xulu_ds_homebrew_layout(&stage,images)==(unit==0 || unit==2));
        assert(xulu_twl_layout(&stage,images,false)==(unit==0 || unit==2));
        assert(!xulu_twl_homebrew_layout(&stage,images));
        assert(!xulu_twl_layout(&stage,images,true)); // No ARM9i/ARM7i here.
    }
    // Use valid ARM9i and ARM7i ranges so a missing segment cannot
    // accidentally make the DSi-exclusive rejection pass.
    struct xulu_twl_staging full=stage;
    full.size=0xa000;
    put(full.header+0x1c0,0x8000);
    put(full.header+0x1c8,0x02008000);
    put(full.header+0x1cc,0x1000);
    put(full.header+0x1d0,0x9000);
    put(full.header+0x1d8,0x02390000);
    put(full.header+0x1dc,0x1000);
    assert(xulu_layout_segments(&full,images,true));
    for (unsigned unit=0;unit<256;++unit) {
        full.header[0x12]=unit;
        assert(xulu_twl_homebrew_layout(&full,images)==(unit==2));
        assert(xulu_twl_layout(&full,images,true)==(unit==2));
        assert(xulu_twl_layout(&full,images,false)==(unit==0 || unit==2));
    }
    full.header[18]=2;
    const unsigned invalid_i[][2] = {
        {0x1c0,0x4000}, {0x1d0,0x8000}, {0x1cc,0}, {0x1dc,0x101},
        {0x1d0,0xfffffff0}, {0x1c8,XULU_TWL_STAGE_BASE}, {0x1d8,0x02380000}
    };
    for (unsigned i=0; i<sizeof(invalid_i)/sizeof(*invalid_i); ++i) {
        struct xulu_twl_staging bad=full;
        put(bad.header+invalid_i[i][0],invalid_i[i][1]);
        assert(!xulu_twl_homebrew_layout(&bad,images));
        assert(xulu_ds_homebrew_layout(&bad,images));
    }
    full.header[18]=3;
    put(full.header+12,0x58545354);
    put(full.header+0x230,0x54535458);
    put(full.header+0x234,0x00030000);
    assert(xulu_twl_layout(&full,images,true));
    assert(!xulu_twl_layout(&full,images,false) && !xulu_ds_homebrew_layout(&full,images));
    full.header[0x96]=1;
    assert(!xulu_twl_layout(&full,images,true));
    full.header[0x96]=0;
    put(full.header+0x234,0x00030004);
    assert(!xulu_twl_layout(&full,images,true));
    puts("PASS unit codes, DSi-only retail layout, wrong medium, NAND and DS-mode exclusion");
    h[0x12]=2;
    assert(xulu_ds_homebrew_layout(&stage,images));
    assert(images[1].staging==XULU_TWL_STAGE_DATA+0x2000);
    const uint32_t invalid[][2]={
        {0x84,0}, {0x84,0x5000}, {0x20,0x200}, {0x30,0x200},
        {0x20,0xfffffff0}, {0x24,0x02006000}, {0x34,0},
        {0x2c,0x1fff}, {0x3c,0x401}, {0x3c,0}, {0x38,0x023f4000},
    };
    for (unsigned i=0;i<sizeof(invalid)/sizeof(*invalid);++i) {
        struct xulu_twl_staging bad=stage;
        put(bad.header+invalid[i][0],invalid[i][1]);
        assert(!xulu_ds_homebrew_layout(&bad,images));
    }
    put(h+0x34,0x02005000);
    put(h+0x38,0x02005000);
    assert(!xulu_ds_homebrew_layout(&stage,images));
    puts("PASS DS and extended homebrew, header bounds, entry points and retail isolation");
}
