// Exercise the launcher's relocation guard.
#include "native/sdk5-layout.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void boundaries(void)
{
    uint8_t meta[0x600]={0};
    uint32_t table[]={0,0,0x03000000,4,0,0x3fffc,0x02f88000,4,0,0x73ffc};
    struct xulu_twl_segment seg={.target=0x02e80000,.length=sizeof table};
    uint32_t bounds[]={seg.target+8,seg.target+40,seg.target};
    memcpy(meta+0x5bc,bounds,sizeof bounds);
#define VALID() sdk5_relocation_space(meta,&seg,(const uint8_t *)table,0x02ffc000)
    assert(VALID());
    for(unsigned i=2;i<10;i++) {
        if(i==4 || i==8) continue;
        table[i]++;
        assert(!VALID());
        table[i]--;
    }
    seg.length--;
    assert(!VALID());
    seg.length++;
    meta[0x5c4]++;
    assert(!VALID());
    // Unrelated binaries remain outside this SDK-specific check.
    assert(sdk5_startup_safe(meta,sizeof meta,&seg,NULL));
#undef VALID
}

int main(void)
{
    boundaries();
    static uint8_t tiled[8193];
    tiled[0]=tiled[4096]=tiled[8192]=1;
    assert(sdk5_repeated_pages(tiled,sizeof tiled));
    assert(!sdk5_repeated_pages(tiled,8191));
    tiled[8192]=2;
    assert(!sdk5_repeated_pages(tiled,sizeof tiled));
    puts("PASS SDK5 exact bounds, overflow, short table and invalid source");
}
